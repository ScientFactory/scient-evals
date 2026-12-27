"""Exercise the real Scient Agent rpc-ui loop against an already installed Ollama model."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

from hardware import detect
from study import context_case, score, study

HERE = Path(__file__).resolve().parent
AGENT = HERE.parents[2] / "scient-agent"
HOST = "http://127.0.0.1:11434"
COMPACT = ("You are a research assistant. Use paper_page for study evidence. "
           "Follow the requested answer format exactly. Do not invent missing values.")


def ollama(route, body=None):
    payload = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(HOST + "/api/" + route, payload, {"Content-Type": "application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=10) as res:
        if res.url != req.full_url:
            raise RuntimeError("Unexpected redirect from Ollama")
        return json.load(res)


def installed(name):
    entry = next((m for m in ollama("tags")["models"] if m["name"] == name), None)
    if not entry or "cloud" in name.lower() or name.startswith("-"):
        raise ValueError("Select an exact local model name from ollama list")
    info = ollama("show", {"model": name})
    if info.get("remote_model") or info.get("remote_host") or not entry.get("digest"):
        raise ValueError("Remote or unidentified model")
    return entry


def check_state(state, model, tools=("paper_page",)):
    active = state.get("model") or {}
    if (active.get("provider"), active.get("id"), active.get("baseUrl")) != ("ollama", model, HOST + "/v1"):
        raise RuntimeError("Unexpected model or endpoint")
    if sorted(t["name"] for t in state.get("dumpTools", [])) != sorted(tools):
        raise RuntimeError("Unexpected tools: " + str([t["name"] for t in state.get("dumpTools", [])]))
    if state["messageCount"] or state["isStreaming"]:
        raise RuntimeError("Session was not empty")
    return active["contextWindow"]


def settle(record, final):
    """Record the reply and what the runtime actually loaded for it."""
    usage = record["usage"][0]
    record["first_input_with_cache"] = sum(usage.get(k, 0) for k in ("input", "cacheRead", "cacheWrite"))
    record["reply"] = "".join(c["text"] for c in final["content"] if c["type"] == "text")
    record["stop"] = final["stopReason"]
    loaded = next((m for m in ollama("ps")["models"] if m["digest"] == record["digest"]), {})
    record["loaded_context"] = loaded.get("context_length")
    record["model_bytes"] = loaded.get("size")
    record["vram_bytes"] = loaded.get("size_vram")


class Session:
    """One agent process in an isolated home. The project folder may be prepared before it starts."""

    def __init__(self, root, args, extra, extension=HERE / "study.mjs", tools=("paper_page",),
                 system=COMPACT, append=None):
        work = root / "project"
        work.mkdir(exist_ok=True)
        env = {k: v for k, v in os.environ.items() if k.upper() in {
            "PATH", "SYSTEMROOT", "COMSPEC", "PATHEXT", "WINDIR", "NUMBER_OF_PROCESSORS",
            "PROCESSOR_ARCHITECTURE", "TMP", "TEMP"}}
        for key in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "SCIENT_AGENT_ROOT",
                    "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
            (root / key).mkdir()
            env[key] = str(root / key)
        env.update(extra, NO_COLOR="1", CI="1", HTTP_PROXY="http://127.0.0.1:1",
                   HTTPS_PROXY="http://127.0.0.1:1", NO_PROXY="127.0.0.1,localhost", OLLAMA_BASE_URL=HOST,
                   SCIENT_AGENT_DAEMON_DIR=str(root / "daemon"))
        prefix = ([str(args.binary.resolve())] if args.binary else
                  [args.bun, str(AGENT / "packages/coding-agent/src/cli.ts")])
        cmd = prefix + ["--mode", "rpc-ui", "--approval-mode", "yolo", "--no-session",
                        "--no-skills", "--no-rules", "--no-context-files", "--no-title",
                        "--no-extensions", "--trusted-extension", str(extension),
                        "--tools", ",".join(tools)]
        if args.profile == "compact":
            cmd.extend(["--system-prompt", system])
        if append:
            cmd.extend(["--append-system-prompt", append])
        self.frames = queue.Queue()
        self.stderr_log = root / "stderr.log"
        with self.stderr_log.open("wb") as log:
            self.proc = subprocess.Popen(cmd, cwd=work, env=env, stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, stderr=log, text=True, encoding="utf8")
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()

    def _read(self):
        try:
            for line in self.proc.stdout:
                self.frames.put(line)
        finally:
            self.frames.put(None)

    def close(self):
        try:
            self.proc.stdin.close()
        except BrokenPipeError:
            pass
        try:
            self.proc.wait(6)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        # The reader owns the stream. Something the agent started can hold the pipe open after it,
        # and closing the stream would then wait behind the reader, so give it a moment and move on.
        self.reader.join(2)
        if not self.reader.is_alive():
            self.proc.stdout.close()

    def send(self, kind, **values):
        self.proc.stdin.write(json.dumps(dict(type=kind, id=kind, **values)) + "\n")
        self.proc.stdin.flush()

    def next(self, deadline):
        if time.monotonic() >= deadline:
            raise TimeoutError("RPC time limit")
        try:
            line = self.frames.get(timeout=max(0, deadline - time.monotonic()))
        except queue.Empty:
            raise TimeoutError("RPC time limit") from None
        if not line:
            tail = self.stderr_log.read_text(encoding="utf8", errors="replace")[-450:]
            raise RuntimeError(f"Agent exited before RPC completion ({self.proc.poll()}). {tail}")
        event = json.loads(line)
        if event["type"] == "response" and not event["success"]:
            raise RuntimeError(str(event.get("error", "RPC failure"))[:240])
        return event

    def request(self, command, **values):
        self.send(command, **values)
        deadline = time.monotonic() + 120
        while True:
            event = self.next(deadline)
            if event["type"] == "response" and event["id"] == command:
                return event.get("data")

    def turn(self, message, model, deadline, usage, start, end):
        """Send one prompt and return the last assistant message once the agent's turn is over.

        `start` turns a tool call's start event into a record, and `end` completes it. Each reply's
        usage is appended as it arrives, so a turn that times out keeps what it had.
        """
        self.send("prompt", message=message)
        pending = {}
        final = None
        while True:
            event = self.next(deadline)
            kind = event["type"]
            if kind == "tool_execution_start":
                pending[event["toolCallId"]] = start(event)
            elif kind == "tool_execution_end":
                end(pending.pop(event["toolCallId"]), event)
            elif kind == "message_end" and event["message"]["role"] == "assistant":
                msg = event["message"]
                if (msg["provider"], msg["model"]) != ("ollama", model):
                    raise RuntimeError("Model changed")
                if msg["stopReason"] in ("error", "aborted"):
                    raise RuntimeError(str(msg.get("errorMessage", msg["stopReason"]))[:240])
                usage.append(msg["usage"])
                final = msg
            elif kind == "prompt_result" and event["id"] == "prompt":
                if event["status"] != "completed" or not event["agentInvoked"] or pending or not final:
                    raise RuntimeError("Incomplete agent turn")
                return final

    def run(self, case, args, record):
        state = self.request("get_state")
        record["catalog_context"] = check_state(state, args.model)
        record["session"] = state["sessionId"]
        record["thinking"] = state.get("thinkingLevel")
        started = time.monotonic()
        calls = record["calls"]

        def start(event):
            if event["toolName"] != "paper_page" or len(calls) >= 8:
                raise RuntimeError("Tool boundary or call budget exceeded")
            calls.append(dict(page=event["args"].get("page"), ok=False))
            return calls[-1]

        def end(call, event):
            page = call["page"]
            call["ok"] = (not event["isError"] and type(page) is int and page in range(1, 9)
                          and event["result"].get("details", {}).get("page") == page)

        final = self.turn(case.question, args.model, started + args.timeout, record["usage"], start, end)
        record["seconds"] = round(time.monotonic() - started, 3)
        settle(record, final)
        record.update(score(case, record["reply"], calls))
        if record["stop"] != "stop":
            record.update(passed=False, status="incomplete")
        elif not record["loaded_context"] or record["loaded_context"] < args.min_context:
            record.update(passed=False, status="context_unverified")
        else:
            record["status"] = "pass" if record["passed"] else "fail"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model")
    parser.add_argument("--profile", choices=["compact", "native"], default="compact")
    parser.add_argument("--bun", default=shutil.which("bun"))
    parser.add_argument("--binary", type=Path)
    parser.add_argument("--seed", type=int, default=24)
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--min-context", type=int, default=1)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--case", choices=[c.name for c in study(0)[1]], action="append")
    selection.add_argument("--distractors", type=int, help="Instead run early, middle and late retrieval")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if min(args.repeat, args.timeout, args.min_context) < 1 or not (args.bun or args.binary):
        parser.error("Use positive limits and provide a Scient Agent executable or Bun")
    model = installed(args.model)
    version = ollama("version")["version"]
    revision = (hashlib.sha256(args.binary.read_bytes()).hexdigest() if args.binary else
                subprocess.check_output(["git", "-C", str(AGENT), "rev-parse", "HEAD"], text=True).strip())
    pages, cases = study(args.seed)
    selected = [c for c in cases if not args.case or c.name in args.case]
    if args.distractors is not None:
        if not 1 <= args.distractors <= 8000:
            parser.error("Choose 1 to 8000 distractors")
        selected = [context_case(args.seed, args.distractors, pos) for pos in ("early", "middle", "late")]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    hardware = detect(args.output.parent)
    failed = False
    with args.output.open("x", encoding="utf8") as out, tempfile.TemporaryDirectory(
            prefix="scient-eval-", ignore_cleanup_errors=True) as folder:
        source = Path(folder) / "pages.json"
        source.write_text(json.dumps(pages), encoding="utf8")
        session = Session(Path(folder), args, dict(STUDY_PAGES=str(source)))
        try:
            for index, case in enumerate(selected * args.repeat):
                record = dict(suite="study-v1", seed=args.seed, model=args.model, digest=model["digest"],
                              scheduled=len(selected) * args.repeat, timeout=args.timeout,
                              agent=revision, ollama=version, platform=platform.platform(), profile=args.profile,
                              hardware=hardware,
                              min_context=args.min_context, distractors=args.distractors,
                              case=case.name, expected=case.answer,
                              repeat=index // len(selected) + 1, calls=[], usage=[], passed=False)
                start = time.monotonic()
                try:
                    if not index:
                        session.request("set_model", provider="ollama", modelId=args.model)
                    elif session.request("new_session")["cancelled"]:
                        raise RuntimeError("Session reset cancelled")
                    session.run(case, args, record)
                except TimeoutError as exc:
                    record.update(status="timeout", error=str(exc), elapsed_with_setup=round(time.monotonic() - start, 3))
                except Exception as exc:
                    record.update(status="error", error=str(exc))
                print(json.dumps(record, ensure_ascii=False), file=out, flush=True)
                print(case.name, record["status"], record.get("seconds"), record.get("error", ""), flush=True)
                failed |= not record["passed"]
                if record["status"] in ("error", "timeout"):
                    return 2
        finally:
            session.close()
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
