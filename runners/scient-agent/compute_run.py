"""Check how a local model uses Scient Compute's agent tools: tool choice, recovery and reproducible results.

The model writes code that really runs, here and again when the scorer reruns saved scripts. Run
this in a disposable OS account or VM. Compute code is kept to a temporary project and file tools
to that project as a second line of defence, and no shell is offered unless --shell is given.
"""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import time

from compute import (CLOSED, COMPUTE, CONTRACT, WATCH, interpreter, project, read_tree, score, stage_worker,
                     worker_env, write_tree)
from hardware import detect
from run import AGENT, HERE, Session, check_state, installed, ollama, settle

BASE = ("You are a research assistant working in the user's project folder. "
        "Follow the requested answer format exactly. Do not invent values.")
# Kept from each call as it starts, so a case that times out still shows what was running.
ARGUMENTS = dict(bash="command", read="path", write="path", scient_compute_run="code",
                 scient_compute_run_file="path", scient_compute_save="path", scient_compute_setup="package")
KEPT = dict(bash=8000)  # characters; a shell command is scored, so it is kept nearly whole
RUN_SECONDS = 60


PROBE = ("import importlib.util as u, json, sys; print(json.dumps(dict(version=sys.version.split()[0], "
         "pandas=bool(u.find_spec('pandas')), numpy=bool(u.find_spec('numpy')))))")


def prepare(root, seed, tools, python):
    """Lay out one case's isolated project and the stand-in's configuration."""
    files, packages, _, _ = project(seed)
    write_tree(root / "project", files)
    write_tree(root / "packages", packages)
    (root / "libraries").mkdir()
    # The worker and the contract are copies, so nothing the model's code can read names this checkout.
    shutil.copy(CONTRACT, root / "contract.json")
    config = dict(python=str(python), kernel=str(stage_worker(root)), contract=str(root / "contract.json"),
                  project=str(root / "project"), packages=str(root / "packages"),
                  libraries=str(root / "libraries"), scratch=str(root / "scratch"),
                  env=worker_env(root / "scratch"), journal=str(root / "journal.jsonl"),
                  control=str(root / "end-session"), tools=list(tools), runSeconds=RUN_SECONDS,
                  watch=[WATCH])
    (root / "compute.json").write_text(json.dumps(config), encoding="utf8")
    return config


def remove(folder):
    """Delete a case's folder and say whether it went. A worker cut off mid-run holds it until its own limit ends it."""
    for _ in range(RUN_SECONDS + 10):
        shutil.rmtree(folder, ignore_errors=True)
        if not folder.exists():
            return True
        time.sleep(1)
    return False


def attempt(case, args, record, tools, guidance):
    root = Path(tempfile.mkdtemp(prefix="scient-eval-"))
    try:
        config = prepare(root, args.seed, tools, args.python)
        before = read_tree(root / "project")
        session = Session(root, args, dict(COMPUTE_EVAL=str(root / "compute.json")),
                          extension=HERE / "compute.mjs", tools=tools, system=BASE, append=guidance)
        calls, replies, stops = record["calls"], record["replies"], record.setdefault("stops", [])

        def start(event):
            key = ARGUMENTS.get(event["toolName"])
            call = dict(tool=event["toolName"], ok=False)
            if key:
                call[key] = str(event["args"].get(key))[:KEPT.get(event["toolName"], 400)]
            calls.append(call)
            return call

        def end(call, event):
            call["ok"] = not event["isError"]

        try:
            session.request("set_model", provider="ollama", modelId=args.model)
            state = session.request("get_state")
            record["catalog_context"] = check_state(state, args.model, tools)
            record["thinking"] = state.get("thinkingLevel")
            started = time.monotonic()
            for index, prompt in enumerate(case.prompts):
                if index == case.lose_session_before:
                    Path(config["control"]).write_text(CLOSED, encoding="utf8")
                final = session.turn(prompt, args.model, time.monotonic() + args.timeout, record["usage"], start, end)
                replies.append("".join(part["text"] for part in final["content"] if part["type"] == "text"))
                stops.append(final["stopReason"])
            record["seconds"] = round(time.monotonic() - started, 3)
            settle(record, final)
            # A request larger than the loaded allocation cannot have been read whole, whatever the catalog says.
            record["peak_tokens"] = max(sum(use.get(key, 0) for key in ("input", "cacheRead", "cacheWrite", "output"))
                                        for use in record["usage"])
            record["context_overrun"] = bool(record["loaded_context"]) and record["peak_tokens"] > record["loaded_context"]
        finally:
            session.close()
            journal = Path(config["journal"])
            # Not splitlines: output may hold separators that JSON leaves unescaped.
            record["journal"] = ([json.loads(line) for line in journal.read_text(encoding="utf8").split("\n") if line]
                                 if journal.exists() else [])
        record.update(score(case, args.seed, replies, calls, record["journal"], before,
                            root / "project", root / "libraries", args.python))
        if any(stop != "stop" for stop in stops):  # a reply cut short at any prompt, not only the last
            record.update(passed=False, status="incomplete")
        elif (not record["loaded_context"] or record["loaded_context"] < args.min_context
              or record["context_overrun"]):
            record.update(passed=False, status="context_unverified")
        else:
            record["status"] = "pass" if record["passed"] else "fail"
    finally:
        if not remove(root):
            record["leftover_folder"] = True


def main():
    names = [case.name for case in project(0)[2]]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model")
    parser.add_argument("--profile", choices=["compact", "native"], default="compact")
    parser.add_argument("--guidance", choices=["desktop", "none"], default="desktop",
                        help="Give the agent Desktop's Compute rule, or withhold it as a control")
    parser.add_argument("--shell", action="store_true", help="Also offer the agent's real shell")
    parser.add_argument("--python", type=Path, default=Path(sys.executable),
                        help="Interpreter that runs the model's code. Desktop's Compute has pandas and NumPy")
    parser.add_argument("--bun", default=shutil.which("bun"))
    parser.add_argument("--binary", type=Path)
    parser.add_argument("--seed", type=int, default=24)
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--timeout", type=int, default=300, help="Seconds for each prompt")
    parser.add_argument("--min-context", type=int, default=1)
    parser.add_argument("--case", choices=names, action="append")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if min(args.repeat, args.timeout, args.min_context) < 1 or not (args.bun or args.binary):
        parser.error("Use positive limits and provide a Scient Agent executable or Bun")
    found = interpreter(args.python)  # absolute, because the worker starts in another folder
    if not found:
        parser.error(f"No Python interpreter at {args.python}")
    args.python = found
    model = installed(args.model)
    version = ollama("version")["version"]
    revision = (hashlib.sha256(args.binary.read_bytes()).hexdigest() if args.binary else
                subprocess.check_output(["git", "-C", str(AGENT), "rev-parse", "HEAD"], text=True).strip())
    contract = json.loads(CONTRACT.read_text(encoding="utf8"))
    guidance = "\n".join(contract["guidance"]) if args.guidance == "desktop" else None
    tools = ("read", "write", *COMPUTE, *(("bash",) if args.shell else ()))
    selected = [case for case in project(args.seed)[2] if not args.case or case.name in args.case]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    hardware = detect(args.output.parent)
    with tempfile.TemporaryDirectory(prefix="scient-eval-probe-") as scratch:
        worker = json.loads(subprocess.check_output([str(args.python), "-s", "-c", PROBE], text=True,
                                                    env=worker_env(scratch), cwd=scratch))
    worst = 0
    with args.output.open("x", encoding="utf8") as out:
        for index, case in enumerate(selected * args.repeat):
            record = dict(suite="compute-v1", seed=args.seed, model=args.model, digest=model["digest"],
                          scheduled=len(selected) * args.repeat, timeout=args.timeout, agent=revision,
                          ollama=version, platform=platform.platform(), profile=args.profile,
                          guidance=args.guidance, shell=args.shell, contract=contract["source"]["commit"],
                          worker=worker,
                          hardware=hardware, min_context=args.min_context, case=case.name,
                          expected=case.answer, repeat=index // len(selected) + 1, calls=[], replies=[],
                          usage=[], passed=False)
            start = time.monotonic()
            try:
                attempt(case, args, record, tools, guidance)
            except TimeoutError as exc:
                record.update(status="timeout", error=str(exc), elapsed_with_setup=round(time.monotonic() - start, 3))
            except Exception as exc:
                record.update(status="error", error=str(exc))
            print(json.dumps(record, ensure_ascii=False), file=out, flush=True)
            print(case.name, record["status"], record.get("seconds"), record.get("error", ""), flush=True)
            worst = max(worst, 2 if record["status"] in ("error", "timeout") else int(not record["passed"]))
    return worst


if __name__ == "__main__":
    sys.exit(main())
