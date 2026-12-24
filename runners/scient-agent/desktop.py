"""Prepare an independent desktop project. Keep prompts and scoring keys outside."""
import argparse
from pathlib import Path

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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--seed", type=int, default=24)
    args = parser.parse_args()
    print(export(args.directory, args.seed))
