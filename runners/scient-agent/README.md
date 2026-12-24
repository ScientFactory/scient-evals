# Local model evaluation pilot

Status: Draft
Owner: Yaacov
Created: 2026-12-24
Last updated: 2026-12-24
Purpose: Reproduce the Scient agent pilot and prepare a matching project for a desktop trial.
Doc type: Research evidence

## What runs

[run.py](run.py) drives the actual Scient agent through the same rpc-ui mode and approval flag as [the desktop adapter](https://github.com/ScientFactory/scient-desktop/blob/main/apps/server/src/provider/omp/OmpRpcProcess.ts). It uses the agent's Ollama model discovery and the agent's own tool loop, with a fresh isolated home and empty project. Each case requests a new conversation after the first. The host checks the active model, local endpoint, empty message history and exact tool roster before sending the question. It waits for the prompt's terminal result. Acknowledgement alone does not count.

[study.mjs](study.mjs) exposes one synthetic page reader. The reader takes an integer and returns text from memory. [study.py](study.py) supplies a fictional imaging study, questions and reference answers. Only the pages reach the extension. There is no interactive user project, desktop renderer, real Library retrieval, Compute, shell or write tool in this path. The extension blocks other tool names and the host stops on unexpected tools. Isolated settings and proxy hints are not OS-level isolation or proof of offline operation.

## Reproduce

Use Python 3.10 or newer, a running local Ollama at 127.0.0.1:11434 and the exact name of an installed model. The runner does not fetch weights. Use a built Scient agent via --binary or a prepared sibling scient-agent checkout with native dependencies and a compatible Bun. The pilot used Bun 1.4.4 via --bun because the machine default was older. Run from the root of scient-evals. Each output path must be new.

```sh
python -B runners/scient-agent/test_pilot.py
python -B runners/scient-agent/run.py qwen2.5:3b --output runtime/compact.jsonl
python -B runners/scient-agent/run.py qwen2.5:3b --profile native --case lookup --output runtime/native.jsonl
python -B runners/scient-agent/run.py qwen2.5:3b --distractors 40 --output runtime/positions.jsonl
python -B runners/scient-agent/desktop.py runtime/desktop-trial
```

- **compact** replaces the system prompt with the short research instructions in the runner. **native** keeps the built-in system instructions. Both restrict the tool set and omit project context, skills and rules.
- **--case** may be repeated. The six defaults test restraint, extraction, missing evidence, corrections, arithmetic and following an archive reference. Page 8 is a textual recovery cue, not a transport error. Pages 6 and 7 also offer distractors. **--seed** changes values and **--repeat** repeats the same questions. Repeated prompts can benefit from caching.
- **--distractors N** replaces the six tasks with three matched archive lookups. Only the target position changes. Use reported first input plus cache to calibrate the requested record count. Never infer token occupancy from the number of records. **--min-context 32768** rejects a smaller or unknown loaded allocation. It does not set the runtime size or establish effective context. Independently check for truncation.
- Output contains one JSON object per attempted case. Check **answer_exact**, **evidence**, **allowed_calls**, **sequence**, final stop reason, loaded context and durations separately. Evidence checks the observed page set. The allowed-call check rejects unrelated pages. The order check uses first visits on the two chains. Repeated permitted reads count toward the eight-call limit. Inspect extra prose manually for contradictory claims. The strict scorer only accepts the requested answer after trimming edge whitespace.
- Exit 0 means every requested case passed, 1 indicates a scored miss or unverified context, and an RPC error or timeout stops the batch with exit 2. Count remaining cases as skipped. Use a fresh run for retries. A post-turn model allocation is not peak RAM. Startup and reset are outside prompt timing. The runner inherits engine defaults for sampling and reasoning. Keep the exact checkout and machine conditions with comparative runs.

## Hardware detection

Run `python -B runners/scient-agent/hardware.py` to inspect the current computer. Pass `--output runtime/hardware.json` for a new file. The runner collects the same versioned `hardware` object once before starting the agent and includes it in every attempted case, including failures. Probe time is outside task timing. The standalone command works without a model, Ollama, Bun or an agent checkout.

| Field | Meaning |
| --- | --- |
| `os`, `os_version`, `architecture` | Platform and architecture. On Apple silicon the hardware probe checks for translation under Rosetta. |
| `cpu`, `physical_cores`, `logical_cpus` | Processor label and core counts. |
| `installed_ram_bytes`, `ram_bytes` | Installed capacity and OS-reported total. Windows can reserve part of installed memory. |
| `free_ram_bytes`, `disk_free_bytes` | A single reading before the batch. Windows reports free physical memory and macOS counts free VM pages. Disk space refers to the output volume, or the current directory for stdout. |
| `gpus`, `unified_memory` | Graphics devices and known shared memory architecture. Each GPU can include a name, core count and dedicated capacity. Apple silicon shares system memory. Never add the same capacity twice. |

Windows uses PowerShell CIM queries and optionally matches NVIDIA devices to `nvidia-smi` by exact name. macOS uses sysctl, vm_stat and system_profiler. Missing or failed probes leave null values or an empty device list. Other systems get basic platform, CPU count and disk information. The detector selects specific fields and excludes hostnames, serial numbers, device IDs, paths and raw probe output.

Free memory fluctuates and excludes some reclaimable memory. Use it for diagnostics only. Verify acceleration in the inference runtime. The separate `model_bytes` and `vram_bytes` fields report Ollama allocations after the turn. None of these readings measure peak use or qualify a model for a machine.

## Desktop confirmation

The [seed 24 example](../../fixtures/study-v1/) contains the project and prompts from the pilot. Copy it outside the checkout before opening the project so the agent cannot read the scoring code from the project tree.

Generate a fresh directory with [desktop.py](desktop.py). In a disposable test environment, open **only its project subfolder** in Scient. Keep prompts.txt and scoring material outside it. In Settings → Providers choose Scient Agent. Confirm the local Ollama tag in the model picker before sending any question. The [desktop guide](https://github.com/ScientFactory/scient-desktop/blob/main/docs/user/providers-scient-agent.md) explains installation, local discovery and full access. Use an isolated account or VM with network restrictions since this path has the real desktop permissions.

Start a fresh thread per prompt. Save the final answer, model identity, ordered file reads, tool failures, timing, stop state and file diff. Compare against the matching seed in study.py. Record citations manually against the numbered pages. A desktop read of multiple files may be a valid alternative to repeated tool calls. Flag any unrelated changes. Run the same task with the real project tools before accepting a model for that capability. Keep desktop scores separate from the synthetic RPC scores.

See the [evaluation design](../../docs/model-evaluation-methodology.md) and [dated run report](../../reports/local-agent-evaluation-2026-12-24.md).
