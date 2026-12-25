# B04 independent gold review closure

This targeted review addresses the four supplied AI-assisted findings for the V4 development dataset; it is not an independent human review or official D15 acceptance. Review covered the cited segments, associated gold fields and evidence, optional-field policy, and affected manifest hashes. It does not constitute a complete re-annotation of the dataset.

- MEDIUM-04 ACT-04: SEG-0014 says “cuối tháng sau”, while Ngọc's later SEG-0022 states 2026-12-22. The later explicit statement is used as the final deadline; the discrepancy remains in the unchanged transcript. ACT-04, FACT-06, TOPIC-06 and overview now agree, with both segments cited for the action and summary and SEG-0022 for the date.
- HARD-02 ACT-06: SEG-0032 requires the estimate to identify missing duration results and not represent old assumptions as measured data. This condition is now in the action core and material conditions; the existing context expectation is retained.
- EASY-09 ISS-01: SEG-0007 mentions the unresolved TTL; SEG-0008 explicitly raises the question. Its speaker_2 is mapped to David in meeting participants, so his existing attribution is retained.
- Optional fields: existing gold-null expectations remain unchanged. Grounded, relevant, contract-compliant additions are not inherently model errors; assessment remains subject to the approved rubric.

Smoke #3 is accepted by the project owner as stated in the B04 instruction, with the context discrepancy acknowledged. Formal offline scoring is deferred; this is not a D15 acceptance decision. The original record was restored without modification using an archive of its frozen revision `e7046e6337364c5b5c820362a46c5c3c7dbb9c79`: one record restored. This checks restoration against that revision, not a new generation or score.

Validation from `apps/llm-service`: `python -m evaluation.four_module_runner validate-dataset` passed (21 draft requests, 4 probes); `python evaluation/datasets/llm05-pilot-v1-v4/validate_drafts.py` passed all 21 draft variants. Both commands used `uv run --locked --extra test` and a temporary uv cache. The attempted focused pytest selection `tests/evaluation/test_four_module.py -k 'dataset or validation'` selected no tests (45 deselected); no test pass is claimed for it. Transcript files were not changed. Manifest hashes for both changed gold files were updated in the case, request variant and file inventory.

B05 can proceed with these targeted corrections as draft input; human review/approval, formal offline scoring and the applicable evaluation and acceptance gates remain outstanding. No live inference or paid API call was performed.

The directly affected dataset-loading check `uv run --locked --extra test pytest -q tests/evaluation/test_four_module.py -k pairs_and_strict_root` passed (1 passed, 44 deselected).
