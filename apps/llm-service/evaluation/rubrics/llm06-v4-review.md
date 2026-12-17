# LLM-06 V4 human review

Use the project lead's frozen V4 gold and the historical rubric's business definitions.
One reviewer annotates each delivered draft. Request second-reviewer adjudication
for ambiguous or disputed findings, including disputes over serious hallucinations.
Preserve both original reviews, their hashes, and the adjudicator's resolution.

Match list artifacts one-to-one by core meaning. Assign unmatched predictions as
false positives and unmatched gold as false negatives. Record material qualifier,
field, lifecycle, grounding and temporal errors even when the draft flags review.
Assess summary facts and faithfulness separately. For the English variant, assess
whether the draft is written in English and record a rationale, allowing names,
quotations and terms that should remain in their original language.

Record unsupported claims in grounding reviews. Use serious hallucinations for
fabricated business-critical decisions, actions or concrete deadlines. Use other
hallucinations for less consequential fabrications. Record affected IDs and
transcript evidence when available. Record fabricated temporal resolutions
separately, even when they also qualify as serious hallucinations.

Report measured values and review completeness. Missing reviews carry no semantic
credit. Observed extraction failures contribute missed gold artifacts. The
additional English variant is scored independently of the Vietnamese benchmark.
