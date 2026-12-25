"""Check how a local model uses Scient Compute's agent tools: tool choice, recovery and reproducible results.

The model writes code that really runs. Compute code is confined to a temporary project, file tools
to that project, and no shell is offered unless --shell is given. Use --shell only in a disposable
OS account or VM.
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

from compute import COMPUTE, CONTRACT, project, read_tree, score, write_tree
from hardware import detect
from run import AGENT, HERE, Session, check_state, installed, ollama, settle

BASE = ("You are a research assistant working in the user's project folder. "
        "Follow the requested answer format exactly. Do not invent values.")
ARGUMENTS = dict(bash="command", read="path", write="path", scient_compute_run_file="path",
                 scient_compute_save="path", scient_compute_setup="package")


PROBE = ("import importlib.util as u, json, sys; print(json.dumps(dict(version=sys.version.split()[0], "
         "pandas=bool(u.find_spec('pandas')), numpy=bool(u.find_spec('numpy')))))")


def prepare(root, seed, tools, python):
    """Lay out one case's isolated project and the stand-in's configuration."""
    files, packages, _, _ = project(seed)
    write_tree(root / "project", files)
    write_tree(root / "packages", packages)
    (root / "libraries").mkdir()
    config = dict(python=str(python), kernel=str(HERE / "kernel.py"), contract=str(CONTRACT),
                  project=str(root / "project"), packages=str(root / "packages"),
                  libraries=str(root / "libraries"), journal=str(root / "journal.jsonl"),
                  control=str(root / "end-session"), tools=list(tools), runSeconds=60)
    (root / "compute.json").write_text(json.dumps(config), encoding="utf8")
    return config


def attempt(case, args, record, tools, guidance):
    with tempfile.TemporaryDirectory(prefix="scient-eval-", ignore_cleanup_errors=True) as folder:
        root = Path(folder)
        config = prepare(root, args.seed, tools, args.python)
        before = read_tree(root / "project")
        session = Session(root, args, dict(COMPUTE_EVAL=str(root / "compute.json")),
                          extension=HERE / "compute.mjs", tools=tools, system=BASE, append=guidance)
        calls = record["calls"]

        def start(event):
            key = ARGUMENTS.get(event["toolName"])
            call = dict(tool=event["toolName"], ok=False)
            if key:
                call[key] = str(event["args"].get(key))[:400]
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
                    closed = json.loads(CONTRACT.read_text(encoding="utf8"))["closed"]
                    Path(config["control"]).write_text(closed, encoding="utf8")
                final = session.turn(prompt, args.model, time.monotonic() + args.timeout, record["usage"], start, end)
            record["seconds"] = round(time.monotonic() - started, 3)
            settle(record, final)
            # A request larger than the loaded allocation was truncated, whatever the catalog says.
            record["peak_tokens"] = max(sum(use.get(key, 0) for key in ("input", "cacheRead", "cacheWrite", "output"))
                                        for use in record["usage"])
            record["context_overrun"] = bool(record["loaded_context"]) and record["peak_tokens"] > record["loaded_context"]
        finally:
            session.close()
            journal = Path(config["journal"])
            record["journal"] = ([json.loads(line) for line in journal.read_text(encoding="utf8").splitlines()]
                                 if journal.exists() else [])
        record.update(score(case, args.seed, record["reply"], calls, record["journal"], before,
                            read_tree(root / "project"), root / "libraries", args.python))
        if record["stop"] != "stop":
            record.update(passed=False, status="incomplete")
        elif not record["loaded_context"] or record["loaded_context"] < args.min_context:
            record.update(passed=False, status="context_unverified")
        else:
            record["status"] = "pass" if record["passed"] else "fail"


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
    worker = json.loads(subprocess.check_output([str(args.python), "-c", PROBE], text=True))
    worst = 0
    with args.output.open("x", encoding="utf8") as out:
        for index, case in enumerate(selected * args.repeat):
            record = dict(suite="compute-v1", seed=args.seed, model=args.model, digest=model["digest"],
                          scheduled=len(selected) * args.repeat, timeout=args.timeout, agent=revision,
                          ollama=version, platform=platform.platform(), profile=args.profile,
                          guidance=args.guidance, shell=args.shell, contract=contract["source"]["commit"],
                          worker=worker,
                          hardware=hardware, min_context=args.min_context, case=case.name,
                          expected=case.answer, repeat=index // len(selected) + 1, calls=[], usage=[],
                          passed=False)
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
