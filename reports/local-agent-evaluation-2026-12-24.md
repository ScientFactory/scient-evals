# Local agent evaluation pilot, December 24, 2026

Status: Draft
Owner: Yaacov
Created: 2026-12-24
Last updated: 2026-12-24
Purpose: Establish what the Scient agent can test with a real local model and which results still require desktop validation.
Doc type: Research evidence

## Finding

The real Scient agent can complete and trace a multi-step study lookup using a locally installed Ollama model. The pilot also exposed a practical reason to check active context before benchmarking. Ollama reported a 4,096-token allocation for both models after the first task. The agent catalog returned 32,768 for Qwen2.5 3B and 262,144 for Qwen3 4B. A selectable model and an advertised long window do not demonstrate a working long-context session.

## Setup

The [runner and reproduction guide](../runners/scient-agent/README.md) describe the interface. The pilot used Windows 11, approximately 16 GB installed RAM, Intel HD Graphics 630, Ollama 0.40.6 and Bun 1.4.4. The Ollama snapshots reported zero VRAM allocation. The agent checkout reported revision 0cc2657692aa52755424b4c1cc1435a395f4459b. A locally modified build ID was observed during the pilot, so this is a working checkout test. No desktop app was launched. The [desktop transport](https://github.com/ScientFactory/scient-desktop/blob/main/apps/server/src/provider/omp/OmpRpcProcess.ts) and agent share the rpc-ui protocol. This experiment uses the real agent with an artificial tool, no user files and no actual project integrations.

The locally available controls were qwen2.5:3b (digest 357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b) and qwen3:4b (359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7). Neither is Qwen3.5. The six compact cases used seed 24, fixed order, one attempt and a fresh conversation per case. Initial model selection was via the command line. Task durations exclude process startup and conversation reset and include any model load after submission. Caching, machine load and reasoning settings were uncontrolled.

## Compact results

The [sanitized attempt records](../results/windows-pilot-2026-12-24.jsonl) cover all eleven attempts in five batches. The scheduled count repeats within each batch. Four skipped questions have no attempt records. Setup failures and the RPC timeout have separate status labels. First input includes cached tokens and output counts sum over assistant messages. Session identifiers and diagnostic logs are omitted.

| Task | Required evidence | Qwen2.5 3B observed answer | Exact format | Seconds |
| --- | --- | --- | --- | ---: |
| No tool | No call | 23 | Yes | 10.374 |
| Lookup | 2 | 105 frames at 12 ms per frame. | No | 5.461 |
| Missing field | 4 | UNKNOWN | Yes | 4.269 |
| Correction | 1 then 3 | The corrected image count is 85, and the source page is 3. | No | 10.631 |
| Arithmetic | 5 | The sum of accepted images across all stations is 22. | No | 5.703 |
| Recovery | 8 then 7 | 122 | Yes | 8.875 |

All required page sequences were observed with no extraneous pages. The reference facts appeared correctly in 6/6 replies on manual inspection. Three of six passed the exact answer contract. The arithmetic case required summing three accepted counts and excluding nine rejected images. The recovery case supplied a fallback page in text. It did not simulate a server crash. Median prompt-to-completion time was 7.289 seconds across six different tasks. This is diagnostic timing only.

Qwen3 4B answered 23 with no tool in 80.430 seconds. The provider reported 266 output tokens for that request, compared with three for Qwen2.5. The page lookup exceeded its 150-second RPC budget with no completed assistant message recorded. The batch stopped, leaving four cases unattempted. The result is one strict pass, one timeout and four skipped, with no basis for a general model ranking.

## Standard prompt and context

Two attempts to start the standard-prompt lookup failed before the question reached the model. The agent exited early on one attempt and Ollama discovery timed out on the next. These are setup failures. The runner now selects the model via set_model after RPC startup and checks the active state before prompting.

With that change Qwen2.5 3B read page 2 and returned “105 frames at 12 ms per frame” in 122.049 seconds. It found the requested value but missed the exact format again. With the same question and one tool, the first request used 3,298 tokens including cache under the standard instructions and 446 under compact instructions. That left at most 798 and 3,650 tokens respectively in the observed allocation for further input and generation before context management. The standard trial started a fresh process while the compact lookup followed another task. The latency difference cannot be attributed to the prompt alone.

Nine automated harness checks passed. Replaying the scorer against the eight completed replies reproduced the pass and fail decisions. The earlier runner labeled the 150-second timeout as an error with the message “RPC time limit”. The current runner records a separate timeout status.

In a tokenizer-only calibration, the generated early, middle and late variants had identical question lengths within each tokenizer. Using seed 24, 40, 1,000 and 2,000 distractors took 1,106, 26,066 and 52,066 tokens with the Qwen3.5 9B tokenizer and 1,107, 26,067 and 52,067 with Gemma 4 12B. These counts exclude system text, template and tools. Source revisions are in the [capability matrix](../models/local-agent-capabilities-2026-12-24.csv). This checks the fixture construction only.

## Decision

Keep answer correctness, format compliance, retrieval steps, execution errors and timeouts visible separately. Confirm loaded context before using any result for routing. Re-run the most informative pairs on a fixed setup. Start with MiniCPM5 2B and Nanbeige4.3 3B for small tool use, Qwen3.5 4B and 9B as controls, Gemma 4 12B for visual material, and Muse Glimmer 1.5 on a higher-memory machine. Use the [draft methodology](../docs/model-evaluation-methodology.md) for promotion criteria. Desktop, model quality at long lengths, real file effects, offline operation, throughput under stable load and peak memory remain unverified.
