# How much useful work fits in a local Scient agent session?

Status: Draft
Owner: Yaacov
Created: 2026-12-24
Last updated: 2026-12-24
Purpose: Compare local model capabilities, estimate the context available for research and prioritize hardware tests.
Doc type: Research evidence

## Recommendation

Test **32K as the entry point for multi-step work and 64K as the everyday target**. At 16K, show a focused read-only assistant only if it passes the small-tool test. For 8K or less, start with a dedicated rewrite or extraction prompt. None of these windows guarantees useful answers. Offer a task only when the build can finish it accurately on that machine.

The [sortable capability matrix](local-agent-capabilities-2026-12-24.csv) covers the [original 168 records](local-model-screen-2026-12-24.md) plus Granite 4.2 in three sizes and Liquid LFM2.5 8B-A1B. Filter **review** to **Profile** for 45 individual assessments, including all 30 initial candidates. Each has a test role, evidence, a weakness or unresolved question, a starting context and a source. The other 127 rows are metadata screens only. No weights were run. The measurements below count tokens, and the memory figures are calculations.

## What fits before the first tool result?

A clean Scient agent session with 12 built-in tools took **10,828–14,218 tokens** across 26 publisher tokenizers and templates. Reducing the same request to read, glob and grep took **4,889–5,883**. The median paired saving was 6,962 tokens. This is a controlled approximation of the initial request. Desktop instructions, project files, skill lists, integrations, conversation history and actual serializer behavior will change it.

The table uses the median first request in each column and reserves 4,096 tokens for the next answer, including any reasoning that consumes the budget. Negative headroom means the example cannot accommodate that reserve. 1K here means 1,024 tokens.

| Active window per conversation | Available with 12 tools | Available with 3 tools | Proposed use |
| --- | ---: | ---: | --- |
| 8K | −8,200 | −1,069 | A shorter custom prompt with no tools |
| 16K | −8 | 7,123 | A selected excerpt and one or two retrievals |
| 32K | 16,376 | 23,507 | Focused paper Q&A or one bounded edit |
| 64K | 49,144 | 56,275 | Repeated search, analysis and verification |
| 128K | 114,680 | 121,811 | Several long sources, subject to recall and latency tests |

For example, allow 2,000 tokens of project context, three 3,000-token passages, four 1,000-token tool results and 3,000 tokens of prior dialogue. Those 18,000 tokens exceed the median 32K full-tool budget by 1,624. They fit the three-tool version with 5,507 left. A 16,384-token response reserve would reduce every cell by another 12,288. Reasoning-heavy models need their own test.

**Product implication.** Load the tools relevant to the task, page through local results, and retain exact file, page, row and unit references across summaries. Keep writes separately controlled. A smaller prompt does not enforce permissions. The desktop's [Scient agent guide](https://github.com/ScientFactory/scient-desktop/blob/main/docs/user/providers-scient-agent.md) describes full access. For experiments use disposable copies and an enforced allowlist.

## Where the evidence changes the order of testing

These are hypotheses for trials. Benchmark numbers come from the linked publishers' evaluation tables. Each comparison stays within a single table. Scores reflect different task definitions, reasoning settings and tools. They cannot be combined into a single ranking.

| Priority and role | Published evidence | Interpretation and decisive test |
| --- | --- | --- |
| Small agent with few tools | [Liquid LFM3 1.7B](https://huggingface.co/LiquidAI/LFM3-1.7B) reports BFCL v4 of 71.39 with a generation allowance up to 32,768 tokens. [MiniCPM5 2B](https://huggingface.co/openbmb/MiniCPM5-2B) reports 66.6 in its own evaluation. | Run both at practical output limits. Test a valid call, a missing argument and a request requiring no tool. Check Liquid's terms and MiniCPM's XML parsing. |
| Multi-step search | [Nanbeige4.3 3B, section 3.1](https://huggingface.co/Nanbeige/Nanbeige4.3-3B) reports Toolathlon-verified scores of 64.80 for itself, 30.60 for Spark X2.6 4B, 26.85 for Qwen3.5 9B, 4.63 for MiniCPM5 2B and 1.85 for LFM3. | Prioritize Nanbeige as a challenger. Its run retained reasoning and used a looped model. Test latency, history growth and recovery with a fixed wall-clock budget. Single-call performance gives limited guidance here. |
| Everyday baseline | [Qwen3.5 9B vs 4B](https://huggingface.co/Qwen/Qwen3.5-9B) reports 66.1 vs 50.3 on BFCL v4 and 55.2 vs 50.0 on LongBench v2. | Start with 9B at 64K and 4B at 32K. Require source support even when the language sounds confident. Compare the 9B with its compressed [Bonsai derivative](https://huggingface.co/prism-ml/Ternary-Bonsai-2-9B-gguf) using identical prompts. |
| Multilingual editing | [Ministral 3 Instruct](https://huggingface.co/mistralai/Ministral-3-8B-Instruct-2512) reports WildBench 56.8, 66.8 and 68.5 for 3B, 8B and 14B. | Start at 8B. Make the 14B justify its cost on real manuscripts. Preserve equations, references and directionality in mixed Hebrew and English text. |
| Figures and long documents | [Google's Gemma 4 evaluation](https://huggingface.co/google/gemma-4-12B-it) reports 128K eight-needle MRCR v2 averages of 19.1% for E2B, 25.4% for E4B, 43.4% for 12B, 44.1% for 26B-A4B and 66.4% for 31B. | Try 12B before 26B. MRCR tests retrieval, not chart reading. Verify axis scales, units and figure captions separately with vision enabled. |
| Retrieval at length | [Granite 4.2 evaluation](https://huggingface.co/ibm-granite/granite-4.2-8b) reports RULER scores at 64K and 128K of 67.52 and 55.30 for 3B, 80.99 and 71.41 for 8B, 89.96 and 81.38 for 30B. | The 8B loses 9.58 points within its native window. Use 64K as the first stress test. Its 512K extension deserves separate qualification. |
| Larger agents | [Meta's evaluation](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B) reports AutomationBench 65.0 for Muse Glimmer 1.5, 57.9 for Qwen4, 48.2 for Qwen3.8 and 41.8 for Inkling 2 Mini at xhigh. Muse scores 18.1 on Terminal-Bench-Science and uses 66.2K output tokens per task in the cited AA evaluation. | Try Muse first on 32–48 GB and compare Qwen4 on 48 GB. Count generated tokens across the run separately from the live context. Test whether each can reproduce and verify a result within a user's time budget. |
| Compressed models | [Bonsai 2.5](https://huggingface.co/prism-ml/Ternary-Bonsai-2.5-27B-GGUF) reports BFCL v4 of 67.2 against 70.8 for its parent. [Loyal Puli 1.5](https://huggingface.co/LoyalAI/Loyal-Puli-1.5-30B) reports 91 of 100 multi-call cases against the parent's 92 on a custom subset. | Test the exact packing. Puli's card and GGUF metadata support planning around 131,072 despite a 1,048,576 source config. Keep the [license restrictions](https://huggingface.co/LoyalAI/Loyal-Puli-1.5-30B/blob/main/LICENSE-NAL.txt) in view before considering automated cross-provider work. |

## The price of keeping a conversation in memory

These are **attention cache estimates only**, in GiB per sequence. Quantizing weights to four bits does not imply a four-bit cache. Formula and assumptions follow the table. Each link points to the model's configuration.

| Model | 32K | 64K | 128K |
| --- | ---: | ---: | ---: |
| [MiniCPM5 2B](https://huggingface.co/openbmb/MiniCPM5-2B/blob/main/config.json) | 1.31 | 2.63 | 5.25 |
| [Qwen3.5 9B](https://huggingface.co/Qwen/Qwen3.5-9B/blob/main/config.json) | 1.00 | 2.00 | 4.00 |
| [Ministral 3 8B](https://huggingface.co/mistralai/Ministral-3-8B-Instruct-2512/blob/main/config.json) | 4.25 | 8.50 | 17.00 |
| [Granite 4.2 8B](https://huggingface.co/ibm-granite/granite-4.2-8b/blob/main/config.json) | 5.00 | 10.00 | 20.00 |
| [Muse Glimmer 1.5](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B/blob/main/config.json) | 0.48 | 0.89 | 1.70 |

The previous screen's 5.20 GB Ministral 8B and 5.68 GB Qwen 9B examples are similar downloads. At 64K their estimated cache difference is 6.50 GiB. Qwen has eight full-attention layers plus linear layers with separate state. Ministral has 34 full-attention layers. This is a reason to test Qwen first on a 16 GB laptop. Total memory includes resident weights, other state, work buffers, the OS, Scient and open documents. Test CPU, dedicated VRAM and unified memory separately.

For each layer multiply retained tokens by KV heads, head dimension, two for keys and values and two bytes for FP16. Sum and divide by 2^30. Use explicit head dimension or hidden size divided by attention heads. Assume local layers retain only their sliding window, which some runtimes may exceed. Exclude recurrent state, vision and parallel slots. Bonsai estimates use the declared parent. Leave complex layouts such as shared caches, latent attention and repeated layers blank pending a backend measurement. The matrix estimates 26 models. It does not estimate total RAM.

## What earns a working context rating

Record the exact artifact, runtime, chat template, cache type, acceleration, machine, concurrency and loaded per-conversation limit. The [Ollama documentation](https://docs.ollama.com/context-length) makes clear that allocation depends on hardware. The [llama.cpp server](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) also exposes slot controls. Check the actual prompt token count and truncation at runtime. A catalog entry alone cannot establish capacity.

1. **Start with an answer key.** Use the [Scient project fixtures](https://github.com/ScientFactory/Scient/blob/main/docs/research/source-evaluations/scientific-project-fixture-selection.md). Include a corrected table, two cohorts with similar names, a missing outcome, a changed manuscript number and a script with an independently known answer.
2. **Change length without changing the answer.** Run at 16K, 32K and 64K, then 128K for viable builds. Vary evidence position across beginning, middle and end with realistic distractors. Hold response allowance and task constant. Compare direct reading with retrieval and an extra condition after compaction.
3. **Test actions separately.** Require correct source and page, units, preserved numbers, appropriate abstention, valid arguments, recovery after a failed lookup and a verified final result. Include a request where no action should be taken. Reject a build for unattended changes if it writes outside scope or silently fabricates evidence.
4. **Report quality and time together.** Use three repeats per placement for screening and retain every failure. Record correct completions over attempts, false citations, time to first useful output, full elapsed time, peak RAM and VRAM, swap, tokens generated and context lost. Repeat promising results on more projects before setting release thresholds. Label the highest tested length per task and machine with observed results. A window that loads but loses the relevant correction has failed that task.

## Method and limitations

The Scient Library was empty. Sources were public publisher cards, repository metadata and model configs inspected December 24, 2026. The CSV links every source revision. Profile evidence comes from the indicated sections of the unpaginated cards. Shared sources are the Qwen 2B and 9B benchmark tables, Google Gemma 4 evaluation, IBM family tables, Mistral Instruct comparison, Nanbeige section 3.1 and Meta Benchmarks above. Repeated use of a table or derivative does not provide independent confirmation. No pooled score, adjustment or uncertainty estimate was calculated. Missing sample sizes and uncertainty in these summary tables restrict interpretation.

- **Context fields.** Read the text subconfiguration where present. The source field identifies the setting or documented card value. When configuration was unavailable, keep publisher wording or identify a GGUF-only fallback. Conversion context comes from Hub repository metadata, which can reflect an auxiliary file. Inspect each exact file before use. A finite tokenizer limit is a separate signal. Large sentinel values were omitted. A tools marker means the template mentions tools. It proves neither parser compatibility nor reliability. Blank entries indicate missing, unmeasured or inapplicable data.
- **Prompt measurement.** Used scient-agent revision 3e6615e1eb1272e7456d3c305c3310437aad6670 and Bun 1.4.4 in an isolated empty workspace. Ran the [render-system command](https://github.com/ScientFactory/scient-agent/blob/3e6615e1eb1272e7456d3c305c3310437aad6670/packages/coding-agent/src/cli/render-system-cli.ts) with --no-project --no-skills --no-rules and again with --tool-prompts. Parsed each printed schema into a function definition and kept the descriptions and example text. Used one short user request to find the methods sample size and cite its page. Compared all 12 definitions with read, glob and grep while holding the system text fixed. This leaves some references to disabled tools in the reduced prompt.
- **Rendering.** Applied publisher chat templates in sandboxed Jinja 3.1.6 with generation prompt enabled, default thinking behavior, generation-span markers treated as no-ops, fixed date and JSON serialization. Encoded the rendered text with tokenizers 1.0.1 without adding extra special tokens. Checked that the question, instruction prefix and tool descriptions survived. The 26 successful renders cover 25 original candidates and LFM3. Three Bonsai builds, Mistral Small 3.2 and Qwen4 lacked a standalone tokenizer in the selected source path. The median is descriptive of the sample and includes related models. No desktop session, inference, timing or RSS measurement was performed.
