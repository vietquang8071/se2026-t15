# LLM-05.4.3C — Reasoning truncation correction

## Observed smoke failure

The first authorized smoke on commit `6076adf` failed for `EASY-01-grouped` at Group A. The saved execution reports 3,612 input tokens and 8,192 output tokens, all 8,192 reported as reasoning, on Relace. Finish reason was `length`, category `provider_truncated`, with cost $0.00416824. This is an observed failure, not evidence that changing effort will succeed. The failed execution and its consumed authorization remain unchanged. The saved request record SHA-256 is `6c84834206b5a37123cf4359154a4c0588cfd042e1e55775a566794f564bcc9e`; its index SHA-256 is `fdecc53aab323d22a19a9c223d5552c63bdfca32d0a58a1be9c717fbe7ffdc0e`.

## Change and evidence

`OPENROUTER_REASONING_EFFORT` is optional and defaults to unset. When configured, OpenRouter receives `reasoning.effort`; `low` is set only in the private evaluation environment for a future separately authorized attempt. The runtime and generation fingerprints bind the effective value, and each started evaluation call records it. Grouped composition rejects inconsistent adapter settings. Model, prompts, caps, temperature, timeout, routing, spending guards and retry behavior are unchanged. Earlier saved metadata records omit the field and retain their original identity during restore.

[OpenRouter's chat API documentation](https://openrouter.ai/docs/api/api-reference/chat/send-chat-completion-request) documents the `reasoning` object and effort setting. The existing `metadata/model-endpoints.json` snapshot advertises both `reasoning` and `reasoning_effort` for all 63 listed endpoints, including both Relace entries. Advertised support does not prove the behavior of a selected upstream provider. Preflight requires advertised reasoning support when the parameter is set.

## Validation

The affected provider, grouped factory/orchestration, grouped execution, four-module evaluation and historical DeepSeek runner suite passed **272 tests in 118.15 seconds**. The pipeline profile and extraction boundary suite passed **12 tests in 0.31 seconds**. The existing failed smoke was restored offline through the runner and remained `failed`, with one call and `PROVIDER_FAILURE`. Both dataset validators passed: historical 16 cases and V4 21 variants / four synthetic probes. The non-generating live preflight using the external environment and endpoint metadata reported `reasoning_effort=low`, 59 parameter-compatible endpoints and `ready=false`: worktree dirty, separate phase authorization missing, and account/billing/privacy evidence missing. No provider inference was sent.

## Next smoke, only after separate authorization

First review and commit a clean revision and pass required CI. Refresh endpoint pricing, route and account/privacy evidence, rerun the preflight below and prepare a new authorization ID bound to its new runtime, plan and capability evidence hashes. The old authorization is consumed and cannot be reused.

```bash
uv run --locked --extra test --env-file /home/vitquay1708/Study_Space/SE-Evaluation-Results/llm05/eval.env python -m evaluation.four_module_runner preflight smoke --mode live --model-endpoints /home/vitquay1708/Study_Space/SE-Evaluation-Results/llm05/metadata/model-endpoints.json
uv run --locked --extra test --env-file /home/vitquay1708/Study_Space/SE-Evaluation-Results/llm05/eval.env python -m evaluation.four_module_runner preflight smoke --mode live --model-endpoints /home/vitquay1708/Study_Space/SE-Evaluation-Results/llm05/metadata/model-endpoints.json --authorization /private/new-smoke-auth.json
uv run --locked --extra test --env-file /home/vitquay1708/Study_Space/SE-Evaluation-Results/llm05/eval.env python -m evaluation.four_module_runner run smoke /home/vitquay1708/Study_Space/SE-Evaluation-Results/llm05/results /private/new-smoke-auth.json --mode live --model-endpoints /home/vitquay1708/Study_Space/SE-Evaluation-Results/llm05/metadata/model-endpoints.json
```

The commands are not approval for inference or spending. No full local regression, CI, live inference, spending, holdout access or production activation was performed for this change.
