"""Load versioned extraction templates from this application package."""

from dataclasses import dataclass
from pathlib import Path

from app.schemas.draft_candidates import CANDIDATE_VERSION

PROMPT_VERSION = "extract-v1.6"


class PromptRegistryError(Exception):
    """Sanitized error for invalid prompt configuration."""


@dataclass(frozen=True, slots=True)
class PromptBundle:
    prompt_version: str
    candidate_schema_version: str
    system_template: str
    extraction_template: str


class PromptRegistry:
    def __init__(self):
        self._bundle = None

    def get(self, prompt_version: str) -> PromptBundle:
        if prompt_version != PROMPT_VERSION:
            raise PromptRegistryError("Unsupported prompt version.")
        if self._bundle is None:
            root = Path(__file__).parent / "draft"
            try:
                self._bundle = PromptBundle(
                    PROMPT_VERSION, CANDIDATE_VERSION,
                    (root / "system.md").read_text(encoding="utf-8"),
                    (root / "extract.md").read_text(encoding="utf-8"),
                )
            except (OSError, UnicodeError):
                raise PromptRegistryError("Extraction templates could not be loaded.") from None
        return self._bundle
