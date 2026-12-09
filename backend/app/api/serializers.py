# Converts database rows into the camelCase JSON the browser expects, and decides exactly which fields may leave the server.
# The database uses snake_case names (health_score); JavaScript uses camelCase (healthScore). Secrets never pass through here.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# The domain rule that decides whether an engine's assessment is current, outdated or missing.
from ..domain.batches import assessment_state
# The risk level a Health Score alone points to; the browser colours Health Scores with it.
from ..domain.scoring import health_band


# Converts a user row. The password hash is deliberately not part of the output.
def user(row: dict) -> dict:
    # Build the JSON object with only the fields the browser may see.
    return {
        "id": row["id"], "name": row["name"], "username": row["username"], "email": row["email"],
        "role": row["role"], "status": row["status"], "lastAccess": row["last_access_at"],
        "createdAt": row["created_at"],
    }


# Converts an assessment row. Optional parts are added only when the row contains them.
def analysis(row: dict | None) -> dict | None:
    # No assessment: null in the JSON.
    if row is None:
        # Nothing to convert, so answer None.
        return None
    # The core fields every assessment has.
    data = {
        "id": row["id"], "engineId": row["engine_id"], "timestamp": row["created_at"], "trigger": row["trigger"],
        "cycle": row["cycle"], "rul": row["rul"], "healthScore": row["health_score"], "risk": row["risk"],
        # The colour band of the Health Score, worked out from the rule layer's limits (never stored).
        "healthBand": health_band(row["health_score"]).value,
        # The database stores 0 or 1; the browser receives false or true.
        "anomalyFlag": bool(row["anomaly_flag"]), "actionLabel": row["action_label"],
        "recommendation": row["recommendation"], "summary": row["summary"],
        "explanationSource": row["explanation_source"], "batchId": row.get("batch_id"),
    }
    # Only the detail views include the timeframe, the factors and the model version.
    if "timeframe" in row:
        # Add the timeframe text when it is present.
        data["timeframe"] = row["timeframe"]
    # Add the factor list and the model version when the row has them.
    if "factors" in row:
        # The sensor factors, already decoded into a list.
        data["factors"] = row["factors"]
        # Which trained model version produced the result.
        data["modelVersion"] = row["model_version"]
    # Only the history includes who requested the analysis.
    if "requested_by_name" in row:
        # The name of the person who started the analysis.
        data["requestedBy"] = row["requested_by_name"]
    # Return the finished JSON object.
    return data


# Converts "latest data received" to the JSON shape, or null when there is none.
def data_receipt(latest_data: dict | None) -> dict | None:
    # When data exists, return its batch id and time of receipt; otherwise return None.
    return {"batchId": latest_data["batch_id"], "receivedAt": latest_data["received_at"]} if latest_data else None


# Converts an engine row together with its assessment and data receipt.
def engine(row: dict, latest: dict | None, latest_data: dict | None) -> dict:
    # Build the engine's JSON object.
    return {
        "id": row["id"], "engineNumber": row["unit"], "dataset": row["subset"], "type": row["engine_type"],
        "operatingConditions": row["operating_conditions"], "currentCycle": row["current_cycle"],
        # The newest data receipt, converted, or null.
        "latestData": data_receipt(latest_data), "analysis": analysis(latest),
        # "none", "current" or "outdated", decided by the domain rule.
        "assessment": assessment_state(latest, latest_data),
    }


# Converts one telemetry reading (one cycle's value).
def telemetry_point(row: dict) -> dict:
    # The cycle number, the measured value, and the batch the value came from.
    return {"cycle": row["cycle"], "value": row["value"], "batchId": row["batch_id"]}


# Converts one maintenance record.
def maintenance(row: dict) -> dict:
    # The record's id, engine, date, action, performer, notes and the time it was saved.
    return {"id": row["id"], "engineId": row["engine_id"], "date": row["performed_on"], "action": row["action"],
            "performedBy": row["performed_by_name"], "notes": row["notes"], "recordedAt": row["created_at"]}


# Converts one inbox item. "read" is true when a read time has been set.
def notification(row: dict) -> dict:
    # Build the notification's JSON object.
    return {
        "id": row["delivery_id"], "alertId": row["alert_id"], "severity": row["severity"],
        "engineId": row["engine_id"], "batchId": row["batch_id"], "event": row["message"], "kind": row["kind"],
        # The time the notification was raised, and whether it was read: `is not None` is true when a read time exists.
        "timestamp": row["created_at"], "read": row["read_at"] is not None, "status": row["alert_status"],
        "acknowledgedBy": row["acknowledged_by_name"], "acknowledgedAt": row["acknowledged_at"],
    }


# Converts one alert rule.
def alert_rule(row: dict) -> dict:
    # Every field of the rule, with browser-friendly names.
    return {"id": row["id"], "name": row["name"], "ruleType": row["rule_type"], "threshold": row["threshold"],
            "minRisk": row["min_risk"], "severity": row["severity"], "recipientRoles": row["recipient_roles"],
            "enabled": row["enabled"], "updatedAt": row["updated_at"]}


# Converts one line of the administrator's alert log, with its delivery counts grouped together.
def alert_log(row: dict) -> dict:
    # Build the alert's JSON object.
    return {
        "id": row["id"], "kind": row["kind"], "severity": row["severity"], "engineId": row["engine_id"],
        "batchId": row["batch_id"], "message": row["message"], "status": row["status"],
        "createdAt": row["created_at"], "acknowledgedBy": row["acknowledged_by_name"],
        # `or 0` turns an empty count (NULL in SQL) into zero, and the four counts are grouped under "deliveries".
        "deliveries": {"inApp": row["in_app"] or 0, "emailDelivered": row["email_delivered"] or 0,
                       "emailFailed": row["email_failed"] or 0, "emailSkipped": row["email_skipped"] or 0},
    }


# Converts one delivery record: who received an alert, by which channel, and whether it worked.
def delivery(row: dict) -> dict:
    # The recipient, their role, the channel, the result, the detail text and the time.
    return {"recipient": row["recipient_name"], "role": row["recipient_role"], "channel": row["channel"],
            "status": row["status"], "detail": row["detail"], "deliveredAt": row["delivered_at"]}


# Converts a fleet analysis run. Returns None when no run exists.
def job(row: dict | None) -> dict | None:
    # No run has ever been started: null in the JSON.
    if row is None:
        # Nothing to convert, so answer None.
        return None
    # The run's id, state, timing, counts, error text and who started it.
    return {"id": row["id"], "status": row["status"], "startedAt": row["started_at"],
            "finishedAt": row["finished_at"], "total": row["total"], "completed": row["completed"],
            "failed": row["failed"], "error": row["error"], "requestedBy": row["requested_by_name"]}


# Converts a batch. The detail view adds the file fingerprint, the ignored columns and the validation issues.
def batch(row: dict | None, *, detail: bool = False) -> dict | None:
    # No batch: null in the JSON.
    if row is None:
        # Nothing to convert: answer None.
        return None
    # The fields every batch view shows: the batch's identity, timing, row counts and engine counts.
    data = {
        "id": row["id"], "filename": row["original_filename"], "fileSize": row["file_size"],
        "uploadedBy": row["uploaded_by_name"], "status": row["status"], "receivedAt": row["received_at"],
        "processingStartedAt": row["processing_started_at"], "importedAt": row["imported_at"],
        "completedAt": row["completed_at"], "totalRows": row["total_rows"], "validRows": row["valid_rows"],
        # Derived values: the rejected rows, and the engines that will be analysed (new plus updated).
        "rejectedRows": row["total_rows"] - row["valid_rows"], "importedRows": row["imported_rows"],
        "duplicateRows": row["duplicate_rows"], "totalEngines": row["total_engines"], "newEngines": row["new_engines"],
        "updatedEngines": row["updated_engines"], "enginesToAnalyze": row["new_engines"] + row["updated_engines"],
        "analyzedEngines": row["analyzed_engines"], "failedEngines": row["failed_engines"],
        "insufficientEngines": row["insufficient_engines"], "errorSummary": row["error_summary"],
        "duplicateOf": row["duplicate_of"],
    }
    # Only the detail view also carries the file fingerprint, the ignored columns and the issues.
    if detail:
        # `|=` adds the detail-only keys to the dictionary.
        data |= {"fileHash": row["file_hash"], "ignoredColumns": row["ignored_columns"], "issues": row["issues"]}
    # Return the finished batch object.
    return data


# Converts one engine's outcome inside a batch.
def batch_engine(row: dict) -> dict:
    # The engine's readings, cycle range, outcome, assessment result and error, if any.
    return {
        "engineId": row["engine_id"], "isNewEngine": bool(row["is_new_engine"]),
        "newReadings": row["new_readings_count"], "duplicateReadings": row["duplicate_readings_count"],
        "firstCycle": row["first_cycle"], "lastCycle": row["last_cycle"], "status": row["status"],
        "analysisId": row["analysis_id"], "risk": row["risk"], "healthScore": row["health_score"], "rul": row["rul"],
        "error": row["error_message"], "startedAt": row["started_at"], "completedAt": row["completed_at"],
    }


# Converts one entry of the report log.
def report(row: dict) -> dict:
    # The report's id, which engine and assessment it covers, who made it, when, and the file details.
    return {"id": row["id"], "engineId": row["engine_id"], "analysisId": row["analysis_id"],
            "generatedBy": row["generated_by_name"], "generatedAt": row["generated_at"],
            "filename": row["filename"], "sizeBytes": row["size_bytes"]}
