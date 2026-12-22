# LLM-05 B07.2 implementation report

## B07 baseline

The saved `llm05-b07-low-grouped-01` run restored with 18 completions and three failures over 21 variants. HARD-03 terminated on list-stage output truncation at 32,768 reported output tokens. HARD-04 failed V15 validation after a completed Verifier response. MEDIUM-04 failed closed on an unsafe publication conflict. The one-variant B07 smoke record also restored with its original failure. These are historical observations from the external evaluation results, read without rerunning the provider.

## Implemented

- The explicit Hybrid profile `extract-v1.3 / candidate-v3 / evidence-v1.5 / v1.5 / v2` executes Action Items, Decision Log + Open Issues, Meeting Summary and the shared V15 Verifier sequentially. The request mask selects stages and module instructions. Each extraction uses the complete transcript. Candidate parsing requires null for every list root outside the current stage mask.
- The Summary consumes compact, request-bound hints from structurally source-validated candidates. Action hints omit dedicated deadline fields. The Summary prompt instructs the model to apply explicit corrections and withdrawals to the same commitment and to omit unclear deadlines. The shared Verifier checks Summary claims against the transcript. Temporal resolution and publication continue to enforce existing evidence requirements and retain original candidate indexes.
- Invalid V15 output remains a terminal error. Internal diagnostics retain a bounded category and schema-owned paths with wildcard positions, or a generic verdict/inventory failure category. Provider values, claim IDs and unknown field names are excluded from those diagnostics.
- The evaluation phase `hybrid` freezes strategy `hybrid-1-2-1-v1`, versioned stage identities, runtime and generation fingerprints, ordered variants, and per-stage budgets. It retains authorization, replay, generation-count and stage-budget guards for scripted execution. All four Hybrid caps default to 32,768 tokens and the explicit development composition accepts per-stage overrides.
- TEMPORAL remains the startup default. Hybrid is selected explicitly with `profile=HYBRID_PROFILE`. The original Grouped path remains available for historical compatibility, and Combined remains an evaluation-only strategy. Public Contract v1, dataset and gold files, rubric, and historical evaluation records were preserved.

## Offline verification

| Check | Result |
| --- | --- |
| Targeted existing Grouped orchestration, hints, V15 and diagnostics pytest selection | 116 passed |
| Hybrid HTTP and evaluation selection plus existing scripted execution and historical restore tests | 26 passed |
| Updated stale deadline and Summary topic supersession regression | 1 passed |
| `python -m evaluation.four_module_runner preflight hybrid` | Ready offline. 21 full-module variants, 84 planned generations and four 32,768-token caps |
| `python -m evaluation.four_module_runner validate-dataset` | 21 draft V4 requests and four synthetic probes |
| `python -m evaluation.runner validate-dataset` | Historical dataset validated, 16 cases |
| Saved B07 run restore | One smoke failure and 18 of 21 Grouped completions restored with existing provenance |
| `uv run --locked --extra test pytest -q` | 3,394 passed in 266.32 seconds |
| `git diff --check` and B07.2 documentation links | Passed |

The HTTP tests exercise all 15 supported masks with an in-process provider. They check stage order, complete transcript input, explicit budgets, source-filtered hints, original identity preservation, temporal supersession, and terminal failures. The scripted runner test executes one selected full-module variant and verifies that the remaining variants stay unattempted under the test authorization limit. All 21 variants were validated in preflight.

## Limits and remaining reliability risks

Hybrid makes one additional application generation on a full request and sends the complete transcript to that stage. Actual completion, quality, latency, provider capacity, and cost require separate evidence. Dense meetings can still exceed an extraction or Verifier budget. Unsupported or contradictory claims can still trigger fail-closed publication, as in MEDIUM-04. Free-text hints may contain temporal language, so semantic handling of supersession still depends on the Summary and Verifier interpreting the transcript correctly. The stage budgets constrain requested output and do not establish available upstream context or a billing cap.

No live inference, production activation, commit, or push was performed.
