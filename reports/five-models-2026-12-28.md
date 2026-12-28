# Five local models in Scient Agent, December 28, 2026

## Decision

Take **MiniCPM5 2B** into a longer trial on both machines. It had the fastest fully successful Mac run, and it was one of two models to finish any Windows tasks in the first screen. Keep **Qwen3.5 9B** and **Gemma 4 12B** as Mac alternatives for harder work. None has passed the [shipping criteria](../docs/model-evaluation-methodology.md). This screen covers short text and a single page-reading tool. It cannot qualify a model for desktop file access, Compute, vision, long context or unattended research.

## Matched runtime

Both machines used Ollama 0.40.6, Scient Agent 0.2.9, identical Q4_K_M artifact digests for each pair, compact instructions, high thinking as reported by the agent and the same six [study cases](../runners/scient-agent/study.py). Each prompt had a 60-second deadline. The denominators include all scheduled cases. Each pass requires an exact answer, valid evidence and call order, normal completion and a verified context allocation.

| Build | Windows strict passes | Windows prompt timeouts | Mac strict passes | Mac median seconds |
| --- | ---: | ---: | ---: | ---: |
| MiniCPM5 2B | 3/6¹ | 2 | 6/6 | 2.05 |
| Nanbeige4.3 3B | 2/6 | 4 | 4/6 | 4.00 |
| Qwen3.5 4B | 0/6 | 6 | 5/6 | 3.88 |
| Qwen3.5 9B | 0/6 | 6 | 6/6 | 4.92 |
| Gemma 4 12B | 0/6 | 6 | 6/6 | 5.38 |

¹ MiniCPM returned a fourth correct answer on Windows in 25.140 seconds. It read pages 8 and 7 in order and stopped normally. The post-answer memory query timed out before scoring. Replaying the saved reply and calls confirmed correctness. A separate allocation check found 4,096 tokens. We keep this as a measurement error outside the strict passes and prompt timeouts.

Mac medians cover all six replies, including format misses. On Windows, at least half the prompts on four models timed out. Reporting a median of successes alone would reward timeouts. The following table preserves the individual measurements.

| Machine and model | No tool | Lookup | Missing | Correction | Arithmetic | Recovery |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Windows MiniCPM5 2B | T | T | 18.689 | 24.564 | 24.824 | 25.140 M |
| Windows Nanbeige4.3 3B | T | T | 56.888 | T | 41.703 | T |
| Windows Qwen3.5 4B | T | T | T | T | T | T |
| Windows Qwen3.5 9B | T | T | T | T | T | T |
| Windows Gemma 4 12B | T | T | T | T | T | T |
| Mac MiniCPM5 2B | 2.453 | 1.166 | 1.273 | 2.788 | 1.896 | 2.204 |
| Mac Nanbeige4.3 3B | 3.676 | 8.345 F | 3.322 | 4.935 F | 3.472 | 4.322 |
| Mac Qwen3.5 4B | 4.655 | 2.592 | 3.555 | 5.625 | 3.432 | 4.202 F |
| Mac Qwen3.5 9B | 5.584 | 3.903 | 4.729 | 7.646 | 5.113 | 4.678 |
| Mac Gemma 4 12B | 6.149 | 3.899 | 4.286 | 7.113 | 5.610 | 5.148 |

Values are seconds from prompt submission to completion. **T** means the prompt timed out. **F** indicates a completed answer that missed a requirement. **M** indicates the post-answer measurement error. The Mac Qwen3.5 4B recovery and Nanbeige correction contained the correct fact with extra wording. Nanbeige's exposure answer gave the per-frame value but emphasized the total. Every matched Mac model executed the required page reads.

## Runtime compatibility

The Mac's installed Ollama 0.30.10 ran first. A separate, temporary loopback instance of 0.40.6 then ran the same models without changing the installed service. The first Nanbeige attempt stopped at model load, so five further prompts on 0.30.10 were skipped. The 0.40.6 trial completed all six.

| Mac model | Installed 0.30.10 | Isolated 0.40.6 | Observed issue on 0.30.10 |
| --- | ---: | ---: | --- |
| MiniCPM5 2B | 1/6 | 6/6 | Printed call syntax on all five retrieval tasks. No calls executed. |
| Nanbeige4.3 3B | Blocked | 4/6 | Runtime rejected the nanbeige architecture before inference. |
| Qwen3.5 4B | 4/6 | 5/6 | Extra wording on correction and recovery. |
| Qwen3.5 9B | 5/6 | 6/6 | Extra formatting on lookup. |
| Gemma 4 12B | 6/6 | 6/6 | No scored misses. |

Run a real tool round trip and check the result when selecting a runtime. The MiniCPM tag advertised tools on both versions. Version, rendering, process state, caching, concurrent downloads and stochastic decoding all varied. A single trial cannot isolate their effects. Gemma's reported Mac allocation was smaller than the downloaded weights, so exclude that field from memory sizing.

## Windows follow-up

After downloads ended, MiniCPM5 2B passed **5/6** with all seven required page reads. Exposure took 23.073 seconds, missing information 36.936, correction 22.342, arithmetic 24.240 and recovery 31.218. The opening no-tool prompt timed out again. The median for the five completed evidence tasks was 24.240 seconds. Qwen3.5 4B also timed out on a separate repeat of the opening prompt. That was its only repeat.

This follow-up was prompted by overlapping downloads and the allocation query failure. The order was fixed, and the no-tool question always came first. Repeat a cold and a warmed no-tool prompt in counterbalanced order before interpreting that failure as poor arithmetic ability. Do not assume downloads explain the change.

## Reproduction and scope

- [Source revision](https://github.com/ScientFactory/scient-evals/tree/66561a84dab471939b827503c944adf3050af10c) and [runner guide](../runners/scient-agent/README.md). We used the installed platform executables of Scient Agent, the actual RPC tool loop and a synthetic project. The Mac compatibility run set the runner's local HOST to the isolated daemon port. Runtime GPU allocation was observed on the M5 Pro with 48 GiB unified memory and 32,768 tokens. The Windows i7-7700 with 16 GiB used CPU inference and 4,096 tokens where observed. These are runtime allocations, not measured effective context.
- Each build used a fresh process at the start, fresh conversations for subsequent prompts and a new process for remaining cases after an interrupted batch. Downloads and checksums overlapped some early Windows runs and the initial Mac screen. Cold loading after submission counts toward the deadline. Startup and model discovery happen outside prompt timing. A timeout leaves accuracy unknown. The December 24 Qwen3 4B screen allowed 240 seconds, so its pass counts are not directly comparable.
- The [sanitized records](../results/five-models-2026-12-28.jsonl) contain exact tags, digests, platform binary hashes and case results. Filter to `arm=matched` excluding `setup_error` for the 60 paired attempts. `original` covers the older Mac runtime and `recheck` covers Windows follow-ups. `pages` lists successful reads in order. Reported output counts on interrupted tasks cover only completed messages. Nulls indicate missing measurements. The optional after-batch fields reflect a later allocation snapshot. Raw replies, user paths and session identifiers stay outside Git.
- The archive contains 60 matched attempts, 25 earlier Mac records including the blocked load, seven follow-up Windows prompts and seven Windows setup errors. Three additional Gemma recovery preflight attempts stopped before a record could be opened. All setup failures were retried. No scored attempt was replaced. The Windows MiniCPM and Nanbeige files were fetched directly after a stalled download, SHA-256 checked and imported into Ollama. Their final digests matched the Mac pulls. The publisher's [Nanbeige deployment notes](https://huggingface.co/Nanbeige/Nanbeige4.3-3B-GGUF) describe the architecture requirement.
- Reproduce one batch from the repository root with an installed tag and a new output path. Run the default task order with seed 24. Repeat only the remaining cases with repeated `--case` flags after an interrupted batch. The seed selects the fictional study values. It does not fix model sampling.

```sh
python -B runners/scient-agent/run.py qwen3.5:4b --binary /path/to/scient-agent --profile compact --seed 24 --timeout 60 --output runtime/paired-qwen35-4b.jsonl
```
