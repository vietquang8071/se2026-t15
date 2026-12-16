"""Approved internal combinations for the extraction pipeline."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class PipelineProfile:
    extraction: str
    candidate: str
    evidence: str
    verdict: str
    temporal_policy: str

    def __post_init__(self) -> None:
        if (self.extraction, self.candidate, self.evidence, self.verdict, self.temporal_policy) not in {
            ("extract-v1.0", "candidate-v1", "evidence-v1.3", "legacy", "legacy"),
            ("extract-v1.1", "candidate-v2", "evidence-v1.4", "v1.4", "v2"),
            ("extract-v1.2", "candidate-v3", "evidence-v1.5", "v1.5", "v2"),
            ("extract-v1.3", "candidate-v3", "evidence-v1.5", "v1.5", "v2"),
        }:
            raise ValueError("Incompatible pipeline profile.")


LEGACY_PROFILE = PipelineProfile("extract-v1.0", "candidate-v1", "evidence-v1.3", "legacy", "legacy")
TEMPORAL_PROFILE = PipelineProfile("extract-v1.1", "candidate-v2", "evidence-v1.4", "v1.4", "v2")
FOUR_MODULE_PROFILE = PipelineProfile("extract-v1.2", "candidate-v3", "evidence-v1.5", "v1.5", "v2")
HISTORICAL_PROFILES = (LEGACY_PROFILE, TEMPORAL_PROFILE)
HYBRID_PROFILE = PipelineProfile("extract-v1.3", "candidate-v3", "evidence-v1.5", "v1.5", "v2")
GROUPED_PROFILES = (FOUR_MODULE_PROFILE, HYBRID_PROFILE)
PROFILES = (*HISTORICAL_PROFILES, *GROUPED_PROFILES)
