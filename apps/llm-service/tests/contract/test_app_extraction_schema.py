"""Keep the App's offline JSON Schema snapshot tied to Contract v1."""
import json
from pathlib import Path

from app.schemas.errors import ErrorEnvelope
from app.schemas.response import ExtractionResponse

DESTINATION = Path(__file__).resolve().parents[3] / "api/src/extraction/contract"
MODELS = {"response": ExtractionResponse, "error": ErrorEnvelope}


def contract_schema(model):
    # Pydantic emits these Field constraints on Annotated JsonNumber as metadata.
    # Translate them to the equivalent JSON Schema assertion without changing the model.
    schema = model.model_json_schema()
    if model is ExtractionResponse:
        positive = schema["$defs"]["MeetingSummary"]["properties"]["duration_minutes"]
    else:
        positive = schema["properties"]["retry_after_seconds"]["anyOf"][0]
    positive["exclusiveMinimum"] = positive.pop("gt")
    return schema


def test_app_schema_snapshots() -> None:
    for name, model in MODELS.items():
        assert json.loads((DESTINATION / f"{name}.json").read_text()) == contract_schema(model)


if __name__ == "__main__":
    for name, model in MODELS.items():
        (DESTINATION / f"{name}.json").write_text(
            json.dumps(contract_schema(model), indent=2, ensure_ascii=False) + "\n"
        )


def test_app_supported_response_fixtures() -> None:
    from app.schemas.request import ExtractionRequest
    from app.schemas.response import validate_response_for_request

    fixtures = Path(__file__).parent.parent / "fixtures"
    for request_name, response_name, four_module in [
        ("summary_actions_request", "summary_actions_response", False),
        ("full_valid_request", "full_valid_response", True),
    ]:
        request = json.loads((fixtures / "requests" / f"{request_name}.json").read_text())
        response = json.loads((fixtures / "responses" / f"{response_name}.json").read_text())
        if four_module:
            modules = ["meeting_summary", "action_items", "decision_log", "open_issues"]
            request["extraction"]["requested_modules"] = modules
            response["requested_modules"] = modules
            for slot in ("follow_up_items", "timeline_events"):
                response["modules"][slot] = None
        validate_response_for_request(
            ExtractionRequest.model_validate_json(json.dumps(request)),
            ExtractionResponse.model_validate_json(json.dumps(response)),
        )
