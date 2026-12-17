from app.prompts.registry import PROMPT_VERSION, PromptRegistry
from app.schemas.draft_candidates import MODULE_ADAPTERS


def test_decision_instructions_and_candidate_schema_keep_active_grounded_decisions():
    prompt = PromptRegistry().get(PROMPT_VERSION).system_template

    assert "agreement or decision authority" in prompt
    assert "remain in effect" in prompt
    assert "Preserve material limits" in prompt
    assert "reasons or alternatives only when stated" in prompt
    assert "Do not emit generated artifact IDs, calculated timestamps, review reasons, or verification verdicts" in prompt

    schema = MODULE_ADAPTERS["decision_log"].json_schema()
    candidate = schema["$defs"]["DecisionCandidate"]
    assert candidate["additionalProperties"] is False
    assert set(candidate["required"]) == {
        "decision", "rationale", "alternatives_considered", "source_segment_ids", "review_hints",
    }
