"""The contracts between the SANAA services (M3.5): one JSON Schema per internal endpoint
answer and per event.

A provider test calls its real endpoint and validates the answer (validate). A consumer test
takes the examples of the schema (examples), plays them through a mocked HTTP layer and
checks what its client function returns. So a renamed or removed field breaks a test on both
sides, not the demo. To change a contract, change the schema first, in its own pull request.

    validate("profiles", data)            # raises jsonschema.ValidationError
    examples("search_area")               # the example answers written in the schema
    validate_event("review.created", data)
"""

import json
from functools import cache
from importlib import resources

from jsonschema import Draft202012Validator

# One file per answer of an internal endpoint (the name of the file without .json).
ENDPOINTS = (
    "users",  # GET /internal/users (auth)
    "trades_exists",  # GET /internal/trades/exists (workers)
    "can_apply",  # GET /internal/workers/{user_id}/can-apply (workers)
    "search_area",  # GET /internal/workers/{user_id}/search-area (workers)
    "profiles",  # GET /internal/workers/profiles (workers)
    "profile_user",  # GET /internal/workers/profiles/{profile_id}/user (workers)
    "score_update",  # POST /internal/workers/{user_id}/score-update, answer (temporary)
    "score_update_request",  # POST .../score-update, request body (temporary)
)
# The five events of section 5, in contracts/events/.
EVENTS = (
    "application.created",
    "application.confirmed",
    "application.not_selected",
    "request.completed",
    "review.created",
)


@cache
def schema(name: str) -> dict:
    """The JSON Schema of an endpoint answer (ENDPOINTS) or of an event ("events/<name>")."""
    text = resources.files(__package__).joinpath(f"{name}.json").read_text(encoding="utf-8")
    return json.loads(text)


@cache
def _validator(name: str) -> Draft202012Validator:
    return Draft202012Validator(schema(name), format_checker=Draft202012Validator.FORMAT_CHECKER)


def validate(name: str, data) -> None:
    """Raise jsonschema.ValidationError when data does not follow the contract."""
    if name not in ENDPOINTS:
        raise KeyError(f"No contract named {name!r}")
    _validator(name).validate(data)


def validate_event(name: str, data: dict) -> None:
    """Raise jsonschema.ValidationError when the data of this event breaks its contract."""
    if name not in EVENTS:
        raise KeyError(f"No event named {name!r}")
    _validator(f"events/{name}").validate(data)


def examples(name: str) -> list:
    """The example answers written in the schema (a copy: tests may change them)."""
    key = name if name in ENDPOINTS else f"events/{name}"
    return json.loads(json.dumps(schema(key)["examples"]))
