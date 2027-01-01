# Scient evaluations

Reproducible evaluations of Scient. This repository owns the evaluation code, test material, candidate inventories and dated results. It has two parts:

- **Local models through Scient Agent**, described below.
- **[LaTeX Visual](latex-visual/README.md)**: how much of 1,000 real papers the Visual editor can draw and edit, for any Scient Desktop version.

[Scient](https://github.com/ScientFactory/Scient) owns product decisions and the broader scientific validation strategy.

## First run on Windows or macOS

Clone the repository and run the checks with Python 3.10 or later. The tests use the standard library, run offline and require no model downloads. Two Compute tests also need Node and are skipped without it; set `COMPUTE_TEST_RUNTIME=bun` to run them under Bun, which the agent embeds. Use `python3` on systems where that is the Python 3 command.

```sh
git clone https://github.com/ScientFactory/scient-evals.git
cd scient-evals
python -B -m unittest discover -s runners/scient-agent -v
python -B runners/scient-agent/hardware.py
```

The last command prints a hardware snapshot without starting Ollama or Scient. Add `--output runtime/hardware.json` to save it. Each evaluation automatically records a fresh snapshot once before the batch. See the [field definitions and limitations](runners/scient-agent/README.md#hardware-detection).

For a live test, start Ollama locally and choose an already installed model from `ollama list`. Supply the path to a compatible Scient Agent executable, or use the [source checkout instructions](runners/scient-agent/README.md). The runner uses a temporary project and a single synthetic page reader with automatic approvals. Use a disposable environment for trials.

```sh
python -B runners/scient-agent/run.py qwen2.5:3b --binary /path/to/scient-agent --case lookup --output runtime/lookup.jsonl
```

Choose a new output path for each run. A correct fact with extra wording can fail the strict answer check. Inspect the answer and tool evidence separately.

## What to use

| Question | Material |
| --- | --- |
| Which builds are worth testing? | [Initial screen](models/local-model-screen-2026-12-24.md) and [168 records](models/local-model-screen-2026-12-24.csv) |
| What do we know about their capabilities? | [Context and strengths](models/local-agent-capabilities-2026-12-24.md) and [172 records including 45 profiles](models/local-agent-capabilities-2026-12-24.csv) |
| What would qualify a model for a task? | [Proposed evaluation method](docs/model-evaluation-methodology.md) |
| How do I run the agent and desktop trials? | [Runner](runners/scient-agent/README.md), [sample project](fixtures/study-v1/project/) and [separate prompts](fixtures/study-v1/prompts.txt) |
| What actually happened? | [Windows pilot](reports/local-agent-evaluation-2026-12-24.md) and [sanitized attempts](results/windows-pilot-2026-12-24.jsonl) |
| How well does LaTeX Visual handle real papers? | [LaTeX Visual suite](latex-visual/README.md) and its [results](latex-visual/results/) |
| Does an agent use Compute the way Desktop asks? | [Compute behavior cases](runners/scient-agent/README.md#compute-behavior-cases) and [sample project](fixtures/compute-v1/) |
| How did the same Qwen3 4B build perform on two machines? | [Windows and Mac comparison](reports/qwen3-4b-2026-12-24.md) and [18 attempts](results/qwen3-4b-2026-12-24.jsonl) |
| Which local builds merit another trial? | [Five-model Windows and Mac screen](reports/five-models-2026-12-28.md) and [sanitized records](results/five-models-2026-12-28.jsonl) |

## Comparing machines

Use the same evaluation commit, Scient Agent revision, model digest, quantization, runtime version, prompt profile, seed, reasoning settings, time limit and verified context allocation. Start with the six short cases. Check loaded context before running length trials. Repeat with machine-specific optimizations as a separate experiment. Keep native desktop trials separate from the automated page reader.

Check the recorded CPU, GPU, memory, OS and observed context. Record actual acceleration, cold or warm state and any unverified settings alongside results. Retain failures, timeouts and skipped counts. The Windows pilot predates hardware detection. Re-run it with the same harness on both machines before comparing performance.

## Data handling

Keep raw runs under `runtime/`, weights under `weights/` and large input data under `datasets/`. These directories are ignored. This repository is public. Commit only reviewed, shareable fixtures and sanitized results. Exclude credentials, local paths, session identifiers, personal data and raw logs. Add third-party material only if its licence allows redistribution.

## License

[MIT](LICENSE). The arXiv papers that the LaTeX Visual suite downloads are not part of this repository and keep their own licences. See their [notice](latex-visual/collections/papers-1000/NOTICE.md).
