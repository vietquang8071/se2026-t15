# B05.9 timeout alignment and evaluation recovery

Development evaluation now freezes provider, absolute request and client timeouts at 120, 420 and 450 seconds. The private evaluation environment sets the first two values; the client deadline is derived as request timeout plus 30 seconds. The evaluation runner enforces the absolute request deadline around the complete invocation and retains cancellation. Production defaults, prompts, caps and validation remain unchanged.

`--resume-from` creates a fresh phase freeze for exactly the parent's ordered `not_attempted` variants. It binds the parent index and stable parent replay identity, verifies the entire chain and requires the same phase, planned inputs and exact runtime. Fresh per-phase authorization is required; competing continuations of the same parent are blocked by the local exclusive replay ledger. Aggregated restore and reporting retain the original failed/completed records and execution IDs. Unknown historical costs stay unknown; a live continuation requires a fresh operator-confirmed remaining account budget and applies normal spending guards to the new run. No billing reconciliation or automatic retries are performed. The replay ledger is host-local, and the chain is limited to 128 folders; retain the folders and their absolute paths.

A graceful cancellation writes a restorable partial index. An abrupt process termination before the index is written is not recoverable by this continuation mechanism; consumed replay slots remain consumed and no unverified record should be treated as an unattempted case.

Offline validation from `apps/llm-service`: `UV_CACHE_DIR=/tmp/llm05-uv-cache uv run --locked --extra test pytest -q` passed **3371 tests in 222.73s**. The scripted paired recovery exercised all 27 variants across a timeout and two continuations: the original timeout remained failed with unknown cost, and the other 26 completed using fake provider outputs; aggregate reporting retained the unknown charge. The tests cover cancellation, runtime fingerprint drift, authorization, parent tampering and competing continuations. All nine available historical B05 paired, combined and probe folders through Round 4 restored without modification. These scripted completions do not establish model quality.

Prior B05 runs used different source/runtime or 90/300-second timeouts. They remain restorable but cannot be continued or merged into the 120/420/450 runtime: Round 5 must begin as a new authorized phase. A non-generating paired preflight on the uncommitted worktree confirmed 120/420/450 and reported `ready=false` because the revision was dirty and new phase authorization, account, billing-scope and privacy evidence were missing. The endpoint snapshot advertised minimum output 32768 and a conservative $1.4155776 per-generation bound; it is not a guarantee of actual route capability or charges.

## Round 5 commands

From `apps/llm-service`, after this revision is committed and separately approved, set private paths below and obtain fresh phase-specific authorization using the reported plan, runtime and capability evidence hashes. These commands are instructions, not permission to run inference:

```bash
uv run --locked --extra test --env-file /home/vitquay1708/Study_Space/SE-Evaluation-Results/llm05/eval.env python -m evaluation.four_module_runner preflight paired --mode live --model-endpoints /home/vitquay1708/Study_Space/SE-Evaluation-Results/llm05/metadata/model-endpoints.json
uv run --locked --extra test --env-file /home/vitquay1708/Study_Space/SE-Evaluation-Results/llm05/eval.env python -m evaluation.four_module_runner preflight paired --mode live --model-endpoints /home/vitquay1708/Study_Space/SE-Evaluation-Results/llm05/metadata/model-endpoints.json --authorization /private/r5-paired-auth.json
uv run --locked --extra test --env-file /home/vitquay1708/Study_Space/SE-Evaluation-Results/llm05/eval.env python -m evaluation.four_module_runner run paired /home/vitquay1708/Study_Space/SE-Evaluation-Results/llm05/results /private/r5-paired-auth.json --mode live --model-endpoints /home/vitquay1708/Study_Space/SE-Evaluation-Results/llm05/metadata/model-endpoints.json
```

Repeat the preflight and run for `probes` with a separate authorization. If a phase stops with unattempted variants, use its newest output folder as `/private/previous-run`, verify current account allowance, and obtain a new authorization for the exact continuation freeze:

```bash
uv run --locked --extra test --env-file /home/vitquay1708/Study_Space/SE-Evaluation-Results/llm05/eval.env python -m evaluation.four_module_runner preflight paired --mode live --model-endpoints /home/vitquay1708/Study_Space/SE-Evaluation-Results/llm05/metadata/model-endpoints.json --resume-from /private/previous-run
uv run --locked --extra test --env-file /home/vitquay1708/Study_Space/SE-Evaluation-Results/llm05/eval.env python -m evaluation.four_module_runner preflight paired --mode live --model-endpoints /home/vitquay1708/Study_Space/SE-Evaluation-Results/llm05/metadata/model-endpoints.json --resume-from /private/previous-run --authorization /private/new-continuation-auth.json
uv run --locked --extra test --env-file /home/vitquay1708/Study_Space/SE-Evaluation-Results/llm05/eval.env python -m evaluation.four_module_runner run paired /home/vitquay1708/Study_Space/SE-Evaluation-Results/llm05/results /private/new-continuation-auth.json --mode live --model-endpoints /home/vitquay1708/Study_Space/SE-Evaluation-Results/llm05/metadata/model-endpoints.json --resume-from /private/previous-run
uv run --locked --extra test python -m evaluation.four_module_runner prepare-review /private/latest-run /private/review.json
uv run --locked --extra test python -m evaluation.four_module_runner report /private/latest-run /private/review.json /private/report.json
```

`/private/latest-run` is the newest continuation folder. An incomplete run, failed designated case, absent review or outstanding acceptance gates cannot be turned into a passing result by continuation.
