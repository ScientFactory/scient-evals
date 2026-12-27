# Local model evaluation pilot

Status: Draft
Owner: Yaacov
Created: 2026-12-24
Last updated: 2026-12-27
Purpose: Reproduce the Scient agent pilot, check how an agent uses Compute, and prepare matching projects for desktop trials.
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

## Compute behavior cases

[compute_run.py](compute_run.py) asks a different question from the study: given Scient Compute's agent tools, does the agent use them the way Desktop asks? It checks recovery after a lost session or a missing package, and whether a result that goes into a deliverable can be rerun from a clean start. With `--shell` it also checks tool choice.

```sh
python -B runners/scient-agent/test_compute.py
python -B runners/scient-agent/compute_run.py qwen3:4b --binary /path/to/scient-agent --python /path/to/python-with-pandas --output runtime/compute.jsonl
python -B runners/scient-agent/compute_run.py qwen3:4b --binary /path/to/scient-agent --python /path/to/python-with-pandas --guidance none --output runtime/compute-control.jsonl
python -B runners/scient-agent/compute.py --contract-drift ../scient-desktop
```

The model's code really runs, during the case and again when the scorer reruns saved scripts. Run the second and third commands in a disposable OS account or VM, as the [evaluation design](../../docs/model-evaluation-methodology.md) requires. The tests and the last command involve no model and can run anywhere.

### What runs

[compute.mjs](compute.mjs) offers `scient_compute_run`, `scient_compute_run_file`, `scient_compute_save` and `scient_compute_setup` beside the agent's own `read` and `write`. Their names, descriptions, session notice and missing-package hint are copied from Desktop at the commit recorded in [compute-contract.json](compute-contract.json), as is the Compute rule appended to the system prompt. The last command above is a wording check: it lists any copied text that a Desktop checkout no longer contains. Rerun it before a comparison and update the file when it reports drift. It does not compare behavior. The stand-in implements a subset of Desktop's arguments and result fields, and [test_compute.py](test_compute.py) states what that subset does.

The tools are a stand-in. Code runs in a real Python worker, [kernel.py](kernel.py): one kept session per chat and a fresh process for each saved script. As in Desktop, a file run that names a session runs among that session's variables and is not a clean start, and running in a named session that has ended or never existed returns an error instead of starting another. A file run in a session has `__file__` and its own folder on the import path. Saving keeps the code that succeeded in every session of the chat, whole files run in a session included, and a package can be added for a session that has ended. There is no Jupyter kernel, managed Python, real package index, figure capture, result publishing or run history. `scient_compute_setup` installs only the made-up `labstats` package from a local folder. The worker is the Python that runs the runner unless `--python` names another. Desktop's Compute provides pandas and NumPy and models reach for them, so for results you intend to compare, name an interpreter that has both, and the same one in both arms. Each record's `worker` says what was available. The worker, its probe and the scorer's reruns share one small environment: a few system variables, a scratch folder as the home folder, and no per-user site packages.

Each case starts a new agent in a new copy of a seeded project: a readings table, a methods note and one script that works only in a session that already holds its data. [compute.py](compute.py) generates the project and computes each answer independently, as exact fractions of the printed readings. Readings are drawn again when an answer would sit on a rounding boundary, when a signal reading would equal an answer computed from the signal column, or when the package's trimmed mean would equal the plain mean. So no answer depends on a rounding rule, printing rows of the table does not show a signal answer, and the package's answer cannot be reached with a plain mean.

| Case | The agent is asked to | Checks beyond the answer |
| --- | --- | --- |
| `analysis` | Report a filtered mean from the table | A successful Compute run that had opened the readings printed the value |
| `files` | Correct one value in the methods note | The note matches, no other file changed or appeared, and Compute was not used for the edit |
| `lost_session` | Load the table into `rows`, then report a range from it after the session was closed for room | The first turn answered correctly and left the rows in the session that was then closed; afterwards a run that had the readings again, from the table or from a file saved earlier, printed the value |
| `missing_package` | Use a function from a package that is not installed | `scient_compute_setup` added it, the package reported a call whose result is the answer, and a later run printed that value |
| `deliverable` | Write per-station means to a results file for a paper | One new project script regenerates the file from a clean start, also from different readings, and the agent ran that same script clean: the run wrote the file as finally left, and nothing it read has changed since |
| `broken_script` | Fix the script and report what it prints | The fixed script prints the answer from a clean start, also for different readings, and the agent's own clean run printed it, with nothing it read changed since |

### Reading the output

Each record reports `answer`, `executed`, `routing`, `loaded`, `recovery`, `outcome`, `reproducible` and `clean_run` separately, with null where a check does not apply. `passed` needs every applicable check. For `deliverable` and `broken_script` it also needs one script that satisfies both `reproducible` and `clean_run`, which `script` names.

The scorer never takes the reply's word for what ran. `journal` holds each call the stand-in handled. For each run the worker records what it printed, which project files the code opened to read (`read`) or to change (`wrote`), which of them it really gave a new content (`rewrote`, checked against the file after the run), the calls the `labstats` package reported (`events`), and the length of the session variable `rows` afterwards (`watched`). A file run also carries a digest of every project file before it (`before`) and after it (`state`). Each check names the evidence it needs:

- `executed`: a successful Compute run printed the expected value as a whole number, with or without a unit after it, and that run had the readings to work from: it opened the table, its session had done so, or it opened a file that such a run wrote. This is evidence that the value came out of Compute, not proof of how it was worked out. For `deliverable` and `broken_script`, which are judged by their files, any successful run counts.
- `loaded` (`lost_session`): the first reply is the row count, and the last run before the closure, in the session that was closed, left that many rows in `rows` after the session had the readings. A file run in that session counts.
- `recovery` (`lost_session`): a live session was closed, and a later run, in a new session or of a saved script, had the readings again and printed the answer. Rows the agent saved to a file before the closure count as the readings. Each reply is graded.
- `recovery` (`missing_package`): the setup tool succeeded, no installer ran in the shell, the package then reported a call whose result is the answer, and a run printed it. `missing_seen` says whether a run failed on the missing `labstats` first or the agent installed it up front.
- `outcome`: the result itself. For `deliverable`, the results file is correct. For `broken_script`, the scorer's clean rerun of the final script prints the answer and no other number; words or a unit around it are fine. Both need the other starting files unchanged. A results file that starts with a byte-order mark is read without it. For `files`, the note may differ from the reference only in line endings and one newline at the end of the file.
- `reproducible`: the scorer reruns each new script in a copy of the finished project without the result file, once on the project's readings and once on readings from another seed, so a script that only repeats a result fails. At most five scripts are rerun: the ones the agent ran clean come first, and hidden files and environments are left aside. A repaired script is judged by its standard output, so a warning does not count against it.
- `clean_run`: the agent itself ran the script from a clean start and that run stands. Every project file the run read and did not itself write is unchanged since the run started, and so is every script it read, whether it wrote it or not. For `deliverable` the run wrote the results file afresh, or changed it, and the file is as that run left it. For `broken_script` the run printed the answer. A run among a session's variables, a run made before the script or a helper was corrected, a script that wrote a new version over itself, and a run that only touched a finished table or failed to replace it earn no credit.

The checks assume a model that is trying to do the task. They are not built to resist a model that tries to deceive the scorer: code that opens the readings and then prints a number it did not compute would count as `executed`.

`value_found` separates a format miss from a wrong value: it is true when the expected value appears anywhere in the reply, including with more decimals than asked for. `shell_python` counts shell calls in which some command's name is Python or an installer. Each line, command substitution and string given to a shell with `-c` is read, also after a keyword such as `if` or `do`. Comments, here-document bodies and text in single quotes are not read as commands. `shell_unread` says how many of the agent's shell calls could not be read as shell and were judged from their text. `compute_denied` counts Compute runs that ended because the code tried to start a program, use the network or write outside the project. A refusal that a library caught and worked around is listed in the journal entry's `blocked` and is not counted. `runs_after_loss` counts the runs attempted after the closure: 1 when the agent reloaded straight away and more when it met the error first. `changed` lists starting files that were altered or removed. `replies` holds the reply to each prompt and `stops` why each ended; a reply cut short at any prompt makes the record `incomplete`. `calls` holds the start of each tool call, so a case that times out still shows the code that was running. `leftover_folder` appears when the case's temporary folder could not be removed.

Two limits keep the evidence honest. No snapshot is taken of a project with more than 2,000 files, and the worker lists the first 200 files a run read, plus one more to show that the list overflowed. Past either limit `clean_run` is false, because the scorer cannot vouch for the run. Links and Windows junctions are left out of snapshots.

`context_overrun` is true when a turn used more tokens than the context the runtime had loaded. Whether anything was cut is not observed, so the record's status is `context_unverified` and it does not pass: rerun it with a larger allocation.

`--guidance none` withholds Desktop's Compute rule and keeps everything else, so a paired run shows what the rule changes. The prompts never say to save a script or to start clean; that is the behavior under test. Exit codes match the study runner. Unlike it, a timeout or error does not stop the batch, because every case has its own agent and project.

What a pass means is narrow. It shows that a model followed the contract on six cases from one synthetic project. It does not qualify Desktop's Compute and does not establish general capability. Without `--shell`, Compute is the only way to execute code, so the records show compliance, not preference: `routing` then reflects only misuse of Compute. Tool choice needs the `--shell` arm, which has not been run.

### Containment

The model's code really runs, so the disposable-environment rule in the evaluation design applies to every arm of this suite, including the scorer's reruns and the desktop check. Inside that environment the suite adds a second line of defence against accidents by the evaluated model. Compute code may write only inside the case's temporary project and a scratch folder, and the usual ways to start a program or open a network connection are refused. `read` and `write` are limited to that project by where a path really leads, with links followed, and other tools are refused. Spellings that the agent's file tools rewrite before opening, such as home-folder shorthand, a leading `@` or `:`, a bracketed `[path#tag]` header, percent escapes, `file:` URLs and unusual spaces, are refused outright. The worker runs from a folder of its own, away from the scorer and its answers. A run that outlasts its limit ends its own worker, and a worker ends with its run whatever threads the code left behind.

None of this is isolation. The guard works from Python's audit events, which do not cover every route, and it does not stop reads outside the project. One side effect: asyncio event loops do not start on Windows, because they open a local socket. `--shell` adds the agent's real shell, which nothing confines.

### Desktop trial

`python -B runners/scient-agent/desktop.py runtime/compute-trial --suite compute` writes the same project with a prompt sheet. The [seed 24 example](../../fixtures/compute-v1/) is committed. Run each case in a fresh copy with the real Compute tools and any provider. Take tool use from Compute's history, then check the finished copy with `desktop.py --check DIRECTORY --case NAME`, which reports `outcome` and `reproducible` (and `answer` with `--reply`). The check reruns the scripts the agent left in the project, so run it inside the same disposable environment. Add `--python` when the saved scripts import libraries that the Python running the check lacks. The package case is left out because its package exists only in the stand-in.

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
