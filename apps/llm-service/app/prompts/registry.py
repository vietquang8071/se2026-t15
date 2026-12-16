"""Load approved, versioned prompt templates from this application package."""

from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from string import Template

from app.schemas.candidates import GROUP_MODULES, HYBRID_MODULES, SUMMARY_STAGES


GROUPED_PROMPT_MODULES = frozenset({"action_items", "decision_log", "meeting_summary", "open_issues"})


_PROMPT_FILES: dict[str, tuple[str, str, str]] = {
    "extract-v1.4": ("draft/system.md", "draft/extract.md", "candidate-v4"),
    "extract-v1.0": ("v1/system.md", "v1/summary_actions.md", "candidate-v1"),
    "extract-v1.1": ("v1_1/system.md", "v1_1/summary_actions.md", "candidate-v2"),
}
_EVIDENCE_PROMPT_FILES: dict[str, tuple[str, str]] = {
    "evidence-v1.0": ("v1/evidence_system.md", "v1/evidence_verification.md"),
    "evidence-v1.1": ("v1_1/evidence_system.md", "v1_1/evidence_verification.md"),
    "evidence-v1.2": ("v1_2/evidence_system.md", "v1_2/evidence_verification.md"),
    "evidence-v1.3": ("v1_3/evidence_system.md", "v1_3/evidence_verification.md"),
    "evidence-v1.4": ("v1_4/evidence_system.md", "v1_4/evidence_verification.md"),
}


class PromptRegistryError(Exception):
    """Sanitized error raised when a prompt bundle cannot be loaded."""


@dataclass(frozen=True, slots=True)
class PromptBundle:
    """Immutable prompt templates and their independent schema versions."""

    prompt_version: str
    candidate_schema_version: str
    system_template: str
    extraction_template: str


@dataclass(frozen=True, slots=True)
class EvidencePromptBundle:
    """Immutable versioned templates for semantic evidence verification."""

    prompt_version: str
    system_template: str
    verification_template: str


@dataclass(frozen=True, slots=True)
class GroupedEvidencePromptBundle:
    prompt_version: str
    system_template: str = field(repr=False)
    verification_template: str = field(repr=False)
    _integrity: bytes = field(repr=False)

    def __post_init__(self):
        validate_grouped_evidence_bundle(self)


@dataclass(frozen=True, slots=True)
class GroupedPromptBundle:
    prompt_version: str
    candidate_schema_version: str
    stage: str
    system_template: str
    group_template: str
    module_templates: tuple[tuple[str, str], ...]


class PromptRegistry:
    """Resolve supported prompt versions without accepting arbitrary paths."""

    def __init__(self, template_root: Path | None = None) -> None:
        self._template_root = template_root or Path(__file__).parent
        self._bundles: dict[str, PromptBundle] = {}

    def get(self, prompt_version: str) -> PromptBundle:
        """Return a cached bundle for an explicitly supported prompt version."""

        try:
            system_path, extraction_path, schema_version = _PROMPT_FILES[prompt_version]
        except (KeyError, TypeError) as error:
            raise PromptRegistryError("Unsupported prompt version.") from error

        cached = self._bundles.get(prompt_version)
        if cached is not None:
            return cached

        system_template = self._read_template(system_path)
        extraction_template = self._read_template(extraction_path)
        bundle = PromptBundle(
            prompt_version=prompt_version,
            candidate_schema_version=schema_version,
            system_template=system_template,
            extraction_template=extraction_template,
        )
        self._bundles[prompt_version] = bundle
        return bundle

    def get_evidence(self, prompt_version: str) -> EvidencePromptBundle:
        """Return an approved evidence-verification prompt bundle."""

        try:
            system_path, verification_path = _EVIDENCE_PROMPT_FILES[prompt_version]
        except (KeyError, TypeError) as error:
            raise PromptRegistryError("Unsupported evidence prompt version.") from error

        system_template = self._read_template(system_path)
        verification_template = self._read_template(verification_path)
        return EvidencePromptBundle(
            prompt_version=prompt_version,
            system_template=system_template,
            verification_template=verification_template,
        )

    def get_grouped_evidence(self, prompt_version: str = 'evidence-v1.5') -> GroupedEvidencePromptBundle:
        if type(prompt_version) is not str or prompt_version != 'evidence-v1.5':
            raise PromptRegistryError('Unsupported grouped evidence version.')
        try:
            system = self._read_template('v1_5/evidence_system.md')
            template = self._read_template('v1_5/evidence_verification.md')
        except PromptRegistryError:
            raise PromptRegistryError('Grouped evidence resources could not be loaded.') from None
        return GroupedEvidencePromptBundle(prompt_version, system, template, _evidence_digest(prompt_version, system, template))

    def get_grouped(self, prompt_version: str, stage: str, modules: tuple[str, ...]) -> GroupedPromptBundle:
        groups = {"extract-v1.2": GROUP_MODULES, "extract-v1.3": HYBRID_MODULES}.get(prompt_version, {})
        if stage not in groups:
            raise PromptRegistryError("Unsupported grouped prompt version or stage.")
        if not modules or len(modules) != len(set(modules)) or not set(modules) <= GROUPED_PROMPT_MODULES or not set(modules) <= set(groups[stage]):
            raise PromptRegistryError("Unsupported grouped prompt modules.")
        ordered = tuple(name for name in groups[stage] if name in modules)
        base = "extract_v1_2/"
        system = self._read_template(base + "system.md")
        group_path = base + stage + ".md" if prompt_version == "extract-v1.2" else "extract_v1_3/" + ("summary.md" if stage in SUMMARY_STAGES else "list.md")
        group = self._read_template(group_path)
        blocks = tuple((name, self._read_template(base + "modules/" + name + ".md")) for name in ordered)
        bundle = GroupedPromptBundle(prompt_version, "candidate-v3", stage, system, group, blocks)
        validate_grouped_bundle(bundle, prompt_version, "candidate-v3", stage, ordered)
        return bundle

    def _read_template(self, relative_path: str) -> str:
        try:
            template = (self._template_root / relative_path).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as error:
            raise PromptRegistryError("Prompt template could not be loaded.") from error

        if not template.strip():
            raise PromptRegistryError("Prompt template is empty.")
        return template


def validate_grouped_bundle(bundle: GroupedPromptBundle, prompt_version: str, candidate_version: str, stage: str, modules: tuple[str, ...]) -> None:
    """Validate a prepared bundle without consulting the filesystem."""
    if (type(bundle) is not GroupedPromptBundle or bundle.prompt_version != prompt_version
            or bundle.candidate_schema_version != candidate_version or bundle.stage != stage
            or type(bundle.module_templates) is not tuple
            or any(type(item) is not tuple or len(item) != 2 for item in bundle.module_templates)
            or tuple(name for name, _ in bundle.module_templates) != modules):
        raise PromptRegistryError("Incompatible grouped prompt bundle.")
    placeholders = {"output_language", "requested_modules_json", "meeting_context_json", "transcript_segments_json", "module_instructions"}
    if stage in SUMMARY_STAGES:
        placeholders.add("unverified_group_a_hints_json")
    for text, expected in [(bundle.system_template, set()), (bundle.group_template, placeholders),
                           *((block, set()) for _, block in bundle.module_templates)]:
        if not isinstance(text, str) or not text.strip():
            raise PromptRegistryError("Grouped prompt template is empty.")
        template = Template(text)
        identifiers = [match.group("named") or match.group("braced") for match in template.pattern.finditer(text)
                       if match.group("named") or match.group("braced")]
        if not template.is_valid() or set(identifiers) != expected or len(identifiers) != len(expected):
            raise PromptRegistryError("Grouped prompt placeholders are invalid.")


def _evidence_digest(version: str, system: str, template: str) -> bytes:
    return sha256(repr((version, system, template)).encode('utf-8')).digest()


def validate_grouped_evidence_bundle(bundle: GroupedEvidencePromptBundle) -> None:
    """Validate already prepared V15 resources without filesystem access."""
    try:
        if (type(bundle) is not GroupedEvidencePromptBundle or type(bundle.prompt_version) is not str
                or bundle.prompt_version != 'evidence-v1.5' or type(bundle._integrity) is not bytes
                or any(type(value) is not str or not value.strip() for value in (bundle.system_template, bundle.verification_template))
                or bundle._integrity != _evidence_digest(bundle.prompt_version, bundle.system_template, bundle.verification_template)):
            raise ValueError()
        required = {'request_context_json', 'participant_mapping_json', 'transcript_segments_json', 'artifact_contexts_json', 'claims_json'}
        for content, expected in ((bundle.system_template, set()), (bundle.verification_template, required)):
            template = Template(content)
            names = [m.group('named') or m.group('braced') for m in template.pattern.finditer(content) if m.group('named') or m.group('braced')]
            if not template.is_valid() or set(names) != expected or len(names) != len(expected):
                raise ValueError()
    except (ValueError, TypeError, AttributeError):
        raise PromptRegistryError('Invalid grouped evidence resources.') from None
