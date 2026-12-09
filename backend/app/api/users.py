# Web addresses for managing accounts. Only administrators may use them. The rules are in services/user_service.py.

# Blueprint groups the routes; jsonify builds the JSON answers.
from flask import Blueprint, jsonify

# The role names used by the guard.
from ..domain.enums import Role
# The guard decorator and the helper that reads the current user.
from ..security.guards import current_user, require_roles
# Converts account rows to the JSON shape; `ser` is a short alias.
from . import serializers as ser
# Gives access to the service container.
from . import services
# Reads the JSON body of the request.
from .validation import json_body

# The group of account routes; every URL starts with /api/users.
bp = Blueprint("users", __name__, url_prefix="/api/users")


# GET /api/users: the full account list.
@bp.get("")
@require_roles(Role.ADMIN)
def list_users():
    # Convert every account row to its JSON shape and put them in a list.
    return jsonify({"users": [ser.user(u) for u in services().users.list_users()]})


# POST /api/users: create one account.
@bp.post("")
@require_roles(Role.ADMIN)
def create_user():
    # Read the JSON body with the new account's details.
    data = json_body()
    # data.get reads each field; status defaults to "Active" when it is not sent.
    created = services().users.create(current_user(), name=data.get("name"), username=data.get("username"),
                            password=data.get("password"), role=data.get("role"),
                            status=data.get("status", "Active"), email=data.get("email"))
    # 201 means "created".
    return jsonify({"user": ser.user(created)}), 201


# PATCH /api/users/<id>: change some fields of one account.
@bp.patch("/<user_id>")
@require_roles(Role.ADMIN)
def update_user(user_id: str):
    # The service receives only the fields that were sent in the body.
    return jsonify({"user": ser.user(services().users.update(current_user(), user_id, json_body()))})


# POST /api/users/<id>/disable: switch the account off.
@bp.post("/<user_id>/disable")
@require_roles(Role.ADMIN)
def disable_user(user_id: str):
    # "Disabled" is the new status; the person is signed out at their next request.
    return jsonify({"user": ser.user(services().users.set_status(current_user(), user_id, "Disabled"))})


# POST /api/users/<id>/enable: switch the account on again.
@bp.post("/<user_id>/enable")
@require_roles(Role.ADMIN)
def enable_user(user_id: str):
    # "Active" is the new status; the person can sign in again.
    return jsonify({"user": ser.user(services().users.set_status(current_user(), user_id, "Active"))})
