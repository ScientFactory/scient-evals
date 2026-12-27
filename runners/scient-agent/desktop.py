"""Prepare an independent desktop project, or check one a Compute trial left behind.

Keep prompts and scoring keys outside the project folder. Checking reruns the scripts the agent
left in the project, so do it where the trial ran: in the disposable test environment.
"""
import argparse
import json
from pathlib import Path
import sys
import tempfile

import compute
from study import study


def export(root, seed):
    pages, cases = study(seed)
    root.mkdir(parents=True, exist_ok=False)
    project = root / "project"
    project.mkdir()
    for page, text in pages.items():
        (project / f"page-{page}.txt").write_text(text + "\n", encoding="utf8")
    instructions = [
        "Open only the project subfolder in a disposable desktop test environment.",
        "Start a new conversation for each prompt. Keep this sheet outside the project.",
        "Check the selected Scient Agent model before each run. Do not include scoring keys.",
    ]
    for case in cases:
        prompt = case.question.replace(" using paper_page", "")
        if case.required:
            prompt = ("The synthetic study has one file per page, named page-N.txt. "
                      "Read only the requested pages and any references needed. "
                      "Do not edit files or use the network. " + prompt)
        instructions.extend(["", case.name, prompt])
    (root / "prompts.txt").write_text("\n".join(instructions) + "\n", encoding="utf8")
    return project


def export_compute(root, seed):
    """The Compute cases as a real project. The made-up package case needs the stand-in, so it stays out."""
    files, _, cases, _ = compute.project(seed)
    root.mkdir(parents=True, exist_ok=False)
    compute.write_tree(root / "project", files)
    instructions = [
        "Open only the project subfolder in a disposable desktop test environment.",
        "Use a fresh copy of the project and a new conversation for each case. Keep this sheet outside it.",
        "Record the provider and model. Afterwards save the reply and, from Compute's history, each run's",
        "code, status and whether it was a snippet or a saved script run from a clean start.",
        "Then check the finished copy, still inside the test environment because the check reruns the agent's",
        "scripts: python -B runners/scient-agent/desktop.py --check DIRECTORY --case NAME",
    ]
    for case in cases:
        if case.kind == "package":
            continue
        instructions.extend(["", case.name])
        for index, prompt in enumerate(case.prompts):
            if index == case.lose_session_before:
                instructions.append("(Stop this chat's Python session in the Compute panel, then send the next prompt.)")
            instructions.append(prompt)
    (root / "prompts.txt").write_text("\n".join(instructions) + "\n", encoding="utf8", newline="\n")
    return root / "project"


def check(root, seed, name, reply, python=sys.executable):
    """Score what a finished project can show. Which tool ran what comes from Compute's history."""
    python = compute.interpreter(python)
    if python is None:
        raise FileNotFoundError("No Python interpreter for the check's reruns.")
    case = next(case for case in compute.project(seed)[2] if case.name == name)
    if not (root / "project").is_dir():
        raise FileNotFoundError(f"{root} has no project folder. Give the folder that holds project and prompts.txt.")
    with tempfile.TemporaryDirectory(prefix="scient-eval-") as folder:
        start = Path(folder) / "project"
        compute.write_tree(start, compute.project(seed)[0])
        result = compute.score(case, seed, [reply or ""], [], [], compute.read_tree(start),
                               root / "project", Path(folder) / "libraries", python)
    shown = {key: result[key] for key in ("outcome", "reproducible")}
    if reply is not None:
        shown["answer"] = result["answer"]
    return shown


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--seed", type=int, default=24)
    parser.add_argument("--suite", choices=["study", "compute"], default="study")
    parser.add_argument("--check", action="store_true", help="Check a finished Compute trial instead of exporting")
    parser.add_argument("--case", choices=[case.name for case in compute.project(0)[2]])
    parser.add_argument("--reply", help="The agent's final reply, to check its answer too")
    parser.add_argument("--python", type=Path, default=Path(sys.executable),
                        help="Interpreter for the check's reruns: one with the libraries the saved scripts import")
    args = parser.parse_args()
    if args.check and not args.case:
        parser.error("--check needs --case")
    if args.check and not (args.directory / "project").is_dir():
        parser.error(f"{args.directory} has no project folder")
    if args.check:
        print(json.dumps(check(args.directory, args.seed, args.case, args.reply, args.python)))
    else:
        print((export_compute if args.suite == "compute" else export)(args.directory, args.seed))
