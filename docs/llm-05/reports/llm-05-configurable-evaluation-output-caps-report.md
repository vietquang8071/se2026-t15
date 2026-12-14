# LLM-05 configurable evaluation output caps

`Settings` now owns the Group A, Group B, Combined and verification caps (defaults 8192, 8192, 16384, 12288). The evaluation runtime uses the frozen values for prompts and checks each request against the authorized stage; existing runtime-hash checks reject configuration drift before generation. Provider metadata capacity and the conservative spending bound use the largest cap planned for the phase. Changing a cap changes the runtime and generation fingerprints and requires fresh capability evidence and phase authorization. Historical records are not migrated.

Changed files: `apps/llm-service/app/core/config.py`, `app/services/grouped_evidence.py`, `evaluation/four_module_runner.py`, `evaluation/four_module_runtime.py`, `evaluation/README.md`, `.env.example`, `tests/evaluation/test_four_module.py`, `tests/unit/services/test_foundation_05_1b.py`, and `docs/llm-05/llm-05-technical-contracts.md`. The external `eval.env` adds Group A 16384; reasoning remains `low` and the other settings were not changed.

Validation (from `apps/llm-service`, using `UV_CACHE_DIR=/tmp/llm05-uv-cache`):

- `uv run --locked --extra test pytest -q tests/evaluation/test_four_module.py tests/unit/services/test_foundation_05_1b.py`: 85 passed (before the new focused tests were added).
- `uv run --locked --extra test pytest -q tests/evaluation/test_four_module.py -k 'custom_caps or cap_drift'`: 4 passed, including custom Grouped and Combined requests over mock transport, capacity, bound, fingerprint and drift checks.
- `uv run --locked --extra test pytest -q tests/unit/services/test_foundation_05_1b.py`: 49 passed, including invalid Combined caps.
- Both dataset validators passed: four-module 21 draft variants and 4 synthetic probes; historical dataset 16 cases. Smoke #1 and #2 each restored one record from their original external folders without modification.
- Live-mode preflight with the external environment and endpoint snapshot made no inference calls. It reported caps 16384/8192/16384/12288, reasoning `low`, minimum advertised output 32768, 59 parameter-compatible endpoints, and a $1.3369344 conservative per-generation bound. `ready=false`: uncommitted runtime, missing phase authorization and missing verified account, billing-scope and privacy evidence.

After separate approval, a clean committed revision, fresh preflight and phase authorization covering the updated bound, the next smoke command is:

```bash
uv run --locked --extra test --env-file /home/vitquay1708/Study_Space/SE-Evaluation-Results/llm05/eval.env python -m evaluation.four_module_runner run smoke /home/vitquay1708/Study_Space/SE-Evaluation-Results/llm05/results /private/new-smoke-auth.json --mode live --model-endpoints /home/vitquay1708/Study_Space/SE-Evaluation-Results/llm05/metadata/model-endpoints.json
```

The endpoint snapshot is advertised evidence, not a guarantee of route capability or billed cost; account, privacy, current pricing and actual route still need independent confirmation. Full regression is left to CI. No live inference or production activation was performed.
