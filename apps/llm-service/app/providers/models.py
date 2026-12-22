"""Small, provider-neutral generation models; content is unverified candidate data."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictInt, StrictStr, field_validator, model_validator

StructuredOutputMode = Literal["text", "json_object", "json_schema"]
NonNegativeInt = Annotated[StrictInt, Field(ge=0)]
ActualCost = Annotated[StrictInt | StrictFloat, Field(ge=0, allow_inf_nan=False)]


class ProviderModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class ProviderMessage(ProviderModel):
    role: Literal["system", "user", "assistant"]
    content: StrictStr = Field(repr=False)


class ProviderRequest(ProviderModel):
    messages: list[ProviderMessage] = Field(min_length=1, repr=False)
    structured_output_mode: StructuredOutputMode | None = None
    json_schema: Annotated[dict[str, object], Field(min_length=1)] | None = None
    max_output_tokens: Annotated[StrictInt, Field(gt=0)] | None = None
    temperature: Annotated[float, Field(ge=0, le=2, allow_inf_nan=False)] | None = None

    @model_validator(mode="after")
    def validate_schema_mode(self) -> "ProviderRequest":
        if (self.structured_output_mode == "json_schema") != (self.json_schema is not None):
            raise ValueError("A schema is required exactly when the request uses json_schema mode.")
        return self


class ProviderUsage(ProviderModel):
    input_tokens: NonNegativeInt
    output_tokens: NonNegativeInt
    reasoning_tokens: NonNegativeInt | None = None


class ProviderObservations(ProviderModel):
    """Sanitized measurements captured even when a provider response is unusable."""

    returned_model_id: StrictStr | None = None
    input_tokens: NonNegativeInt | None = None
    output_tokens: NonNegativeInt | None = None
    reasoning_tokens: NonNegativeInt | None = None
    actual_cost_usd: ActualCost | None = None
    upstream_route: StrictStr | None = None
    finish_category: Literal["stop", "length", "other", "unknown"] | None = None

    @field_validator("returned_model_id", "upstream_route")
    @classmethod
    def validate_identity(cls, value):
        if value is not None and (not value or value != value.strip()
                                  or any(char.isspace() or ord(char) < 32 for char in value)):
            raise ValueError("Invalid provider observation identity.")
        return value


class ProviderResult(ProviderModel):
    content: StrictStr = Field(repr=False)
    model_id: Annotated[StrictStr, Field(min_length=1)]
    finish_reason: StrictStr | None
    usage: ProviderUsage | None = None
    actual_cost_usd: ActualCost | None = None
    upstream_route: StrictStr | None = None
