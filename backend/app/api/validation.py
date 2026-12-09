# Small helpers that read and check the input of a request: the JSON body, required text fields and whole numbers in the URL.
# A bad input raises ValidationError, which the error handlers turn into a 422 answer.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `request` is the incoming HTTP request of the current call.
from flask import request

# The error that becomes a 422 answer when the input is wrong.
from ..errors import ValidationError


# Returns the JSON body as a dictionary; refuses anything else.
def json_body() -> dict:
    # Parse the body as JSON. silent=True returns None instead of crashing when the JSON is invalid.
    data = request.get_json(silent=True)
    # Only a JSON object (a dictionary) is accepted.
    if not isinstance(data, dict):
        # Anything else (a list, a number, broken JSON) is refused with a readable message.
        raise ValidationError("Request body must be a JSON object.")
    # Return the checked dictionary.
    return data


# Reads a required text field from the body.
def required_text(data: dict, key: str, label: str | None = None) -> str:
    # data.get returns None when the key is missing.
    value = data.get(key)
    # The value must be text and must not be only spaces.
    if not isinstance(value, str) or not value.strip():
        # `label or key`: use the friendly label when one is given, otherwise the key name.
        raise ValidationError(f"{label or key} is required.")
    # Return the checked text.
    return value


# Reads an optional whole number from the URL query, for example ?page=2.
def optional_int_arg(name: str, default: int | None = None) -> int | None:
    # request.args holds the query parameters; the result is None when the parameter is absent.
    raw = request.args.get(name)
    # Absent or empty: use the default.
    if raw in (None, ""):
        # Nothing was sent: use the default value.
        return default
    # Try to convert the text into a whole number.
    try:
        # The text is a valid whole number, so return it.
        return int(raw)
    # Not a whole number (for example "abc"): refuse with a readable message.
    except ValueError as exc:
        # Turn the conversion problem into a 422 answer that names the field.
        raise ValidationError(f"{name} must be a whole number.") from exc
