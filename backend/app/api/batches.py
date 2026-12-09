# Web addresses for uploading CSV batches, following their progress, retrying failed engines, and downloading the template.
# 202 means "accepted, still working": the upload returns as soon as the batch record exists; the rest runs in the background.

# Blueprint groups the routes; Response sends a raw file; jsonify builds JSON; request reads the uploaded file.
from flask import Blueprint, Response, jsonify, request

# The roles, and the error raised for a missing file.
# The roles, used by the guard.
from ..domain.enums import Role
# The error raised when no file is given.
from ..errors import ValidationError
# The function that produces the blank template text.
from ..ingestion import template_csv
# The guard decorator and the helper that reads the current user.
from ..security.guards import current_user, require_roles
# Converts service results into the JSON shape; `ser` is a short alias.
from . import serializers as ser
# Gives access to the service container.
from . import services
# Reads an optional whole number from the URL, for example the page number.
from .validation import optional_int_arg

# The group of batch routes; every URL starts with /api/batches.
bp = Blueprint("batches", __name__, url_prefix="/api/batches")
# Roles that may see the batch records. Supervisors upload and retry; administrators review.
VIEWERS = (Role.SUPERVISOR, Role.ADMIN)  # administrators review batch records; supervisors upload and retry
# The file name the browser suggests when the template is downloaded.
TEMPLATE_NAME = "aeroguard_sensor_batch_template.csv"


# GET /api/batches/template.csv: the blank CSV template. Any signed-in user may download it.
@bp.get("/template.csv")
@require_roles()
def template():
    # text/csv tells the browser the answer is a CSV file; attachment makes the browser download it.
    return Response(template_csv(), mimetype="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{TEMPLATE_NAME}"',
                             "Access-Control-Expose-Headers": "Content-Disposition"})


# GET /api/batches: one page of the batch history.
@bp.get("")
@require_roles(*VIEWERS)
def list_batches():
    # Read the page number and keep it at least 1.
    page = max(1, optional_int_arg("page", 1))
    # Read the page size, keeping it between 1 and 100.
    page_size = max(1, min(optional_int_arg("pageSize", 20), 100))  # keep the page size between 1 and 100
    # The service returns the rows of this page and the total number of batches.
    rows, total = services().batches.page(page, page_size)
    # Send the batches with the paging details.
    return jsonify({"batches": [ser.batch(b) for b in rows], "total": total, "page": page, "pageSize": page_size})


# POST /api/batches: receive a CSV file and start processing it in the background.
@bp.post("")
@require_roles(Role.SUPERVISOR)
def upload():
    # The uploaded file, sent in the form field named "file".
    file = request.files.get("file")
    # No file at all, or a file without a name: refuse.
    if file is None or not file.filename:
        # Refuse with a readable message; the browser shows it to the user.
        raise ValidationError("Choose a CSV file to upload.")
    # Hand over the file name and the bytes. The service returns the new batch record at once.
    batch = services().batches.submit(current_user(), file.filename, file.read())
    # 202 means accepted; processing continues in the background.
    return jsonify({"batch": ser.batch(batch, detail=True)}), 202


# GET /api/batches/<id>: one batch with its per-engine results (the progress screen polls this).
@bp.get("/<batch_id>")
@require_roles(*VIEWERS)
def get_batch(batch_id: str):
    # A short name for the batch service.
    batches = services().batches
    # The batch itself, and the outcome for each of its engines.
    return jsonify({"batch": ser.batch(batches.get(batch_id), detail=True),
                    "engines": [ser.batch_engine(r) for r in batches.engine_results(batch_id)]})


# POST /api/batches/<id>/retry: analyse again the engines that failed.
@bp.post("/<batch_id>/retry")
@require_roles(Role.SUPERVISOR)
def retry(batch_id: str):
    # The service restarts the failed engines in the background; 202 means accepted.
    return jsonify({"batch": ser.batch(services().batches.retry(current_user(), batch_id), detail=True)}), 202
