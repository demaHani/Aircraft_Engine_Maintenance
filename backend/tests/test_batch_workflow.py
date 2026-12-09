# FILE PURPOSE: tests the upload workflow from the API: import, automatic analysis, retries, restarts and permissions.
# `time` pauses the test while a background thread works.
import time

# Clock helpers, the batch status rules, the conflict error, and the real background thread runner.
from app.clock import new_id, now_iso
# The batch statuses, the status-rule check and the outcome rule.
from app.domain.batches import BatchStatus, outcome_status, require_transition
# The error for an illegal status change.
from app.errors import Conflict
# The background runner that uses real threads.
from app.services.processing import ThreadTaskRunner
# The base test class, the harness helpers, and the fake AI runner.
from tests.base import AppTestCase
# Test helpers: sign-in, the client, the admin, the CSV writer and the table builder.
from tests.support.harness import ADMIN, Api, create_admin, csv_bytes, make_app, observations
# The fake AI runner.
from tests.support.stubs import StubRunner


# The base for the batch tests: no demo engines, a fake AI runner with RUL 100, and small helpers for uploads.
class BatchTestCase(AppTestCase):
    # The test starts without seeded engines, so uploads create them.
    seed = False

    # Use the fake AI runner with RUL 100.
    def make_runner(self):
        # Return a fake AI with RUL 100.
        return StubRunner(rul=100.0)

    # Uploads a table or raw bytes, checks it was accepted (202), and returns the batch's full details.
    def upload(self, data, filename: str = "batch.csv", api: Api | None = None) -> dict:
        # Accept raw bytes, or turn a table into CSV bytes.
        content = data if isinstance(data, bytes) else csv_bytes(data)
        # Upload through the given client, or the supervisor.
        resp = (api or self.supervisor).upload(content, filename)
        # The upload is accepted in the background: 202.
        self.assertEqual(resp.status_code, 202, resp.get_json())
        # Then read the full batch detail.
        return self.detail(resp.get_json()["batch"]["id"])

    # Reads a batch with its per-engine results.
    def detail(self, batch_id: str) -> dict:
        # Read a batch with its engine results, as the supervisor.
        return self.supervisor.get(f"/api/batches/{batch_id}").get_json()

    # The stored readings of one engine, in cycle order, read straight from the database.
    def readings(self, engine_id: str) -> list[dict]:
        # The stored readings of one engine, with their batch id.
        return self.c.db.query_all("SELECT cycle, batch_id, sensor_4 FROM sensor_readings WHERE engine_id = ?"
                                   " ORDER BY cycle", (engine_id,))

    # One engine's details, as the engineer sees them.
    def engine(self, engine_id: str) -> dict:
        # Read one engine details as the engineer.
        return self.engineer.get(f"/api/engines/{engine_id}").get_json()["engine"]


# Tests of what gets stored when a file is imported.
class ImportTests(BatchTestCase):
    # New engines are created, and their readings are stored with the batch id.
    def test_new_engines_are_registered_with_their_raw_observations(self):
        # Upload two engines, with seven and six cycles.
        data = observations({"FD001_901": range(1, 8), "FD002_902": range(1, 7)})
        # Run the upload.
        result = self.upload(data)
        # The batch part of the answer.
        batch = result["batch"]
        # The first batch is B-001.
        self.assertEqual(batch["id"], "B-001")
        # It completes.
        self.assertEqual(batch["status"], "completed")
        # Rows: total, valid, imported and duplicate, as expected.
        self.assertEqual((batch["totalRows"], batch["validRows"], batch["importedRows"], batch["duplicateRows"]),
                         (13, 13, 13, 0))
        # Two new engines, none updated.
        self.assertEqual((batch["totalEngines"], batch["newEngines"], batch["updatedEngines"]), (2, 2, 0))
        # The uploader and the file name are recorded.
        self.assertEqual((batch["uploadedBy"], batch["filename"]), ("sup1 Tester", "batch.csv"))
        # The timestamps happen in the right order.
        self.assertTrue(batch["receivedAt"] <= batch["processingStartedAt"] <= batch["importedAt"] <= batch["completedAt"])
        # Both engines are now listed in the engine list.
        self.assertEqual(sorted(e["id"] for e in self.engineer.get("/api/engines").get_json()["engines"]),
                         ["FD001_901", "FD002_902"])
        # Read the stored readings of FD001_901.
        stored = self.readings("FD001_901")
        # Cycles 1 to 7 are stored in order.
        self.assertEqual([r["cycle"] for r in stored], list(range(1, 8)))
        # Every reading points at batch B-001.
        self.assertEqual({r["batch_id"] for r in stored}, {"B-001"})
        self.assertEqual(stored[2]["sensor_4"], 1.003)  # the uploaded value itself, not a model feature

    # A second upload for an existing engine adds only the new cycles, and keeps the first batch's rows.
    def test_existing_engine_receives_new_cycles_and_keeps_its_history(self):
        # Upload cycles 1 to 6 of an engine.
        self.upload(observations({"FD001_901": range(1, 7)}))
        # Upload cycles 5 to 10 of the same engine, overlapping.
        batch = self.upload(observations({"FD001_901": range(5, 11)}))["batch"]
        # Four rows are new, two repeat, no new engine, one updated.
        self.assertEqual((batch["importedRows"], batch["duplicateRows"], batch["newEngines"], batch["updatedEngines"]),
                         (4, 2, 0, 1))
        # Cycles 1 to 4 come from B-001, cycles 5 to 10 from B-002.
        self.assertEqual([(r["cycle"], r["batch_id"]) for r in self.readings("FD001_901")],
                         [(c, "B-001") for c in range(1, 7)] + [(c, "B-002") for c in range(7, 11)])
        # The engine current cycle is 10.
        self.assertEqual(self.engine("FD001_901")["currentCycle"], 10)

    # A changed value for an already stored cycle rejects the whole file; nothing is stored.
    def test_a_conflicting_observation_rejects_the_whole_file(self):
        # Upload cycles 1 to 6 of an engine.
        self.upload(observations({"FD001_901": range(1, 7)}))
        # Build a changed copy of cycles 6 to 8.
        changed = observations({"FD001_901": range(6, 9)})
        # Change one value at cycle 6.
        changed.loc[0, "sensor_4"] = 99.0
        # Upload the changed data.
        result = self.upload(changed)
        # The batch answer.
        batch = result["batch"]
        # The batch is rejected, not imported.
        self.assertEqual(batch["status"], "validation_failed")
        # The first issue is a conflict.
        self.assertEqual(batch["issues"][0]["code"], "conflicting_observation")
        # The message names the engine, the cycle and the stored batch.
        self.assertIn("FD001_901 cycle 6, stored from batch B-001", batch["issues"][0]["message"])
        # Nothing imported, one rejected row.
        self.assertEqual((batch["importedRows"], batch["rejectedRows"]), (0, 1))
        # The stored rows are unchanged: still 6.
        self.assertEqual(len(self.readings("FD001_901")), 6)

    # Uploading the same bytes again is refused and points to the first batch.
    def test_an_exact_repeat_upload_is_detected_and_imports_nothing(self):
        # Make the bytes of a valid file.
        content = csv_bytes(observations({"FD001_901": range(1, 7)}))
        # Upload it once.
        self.upload(content)
        # Upload the identical bytes again under another name.
        batch = self.upload(content, "same_file_again.csv")["batch"]
        # It is rejected as a repeat of B-001.
        self.assertEqual((batch["status"], batch["duplicateOf"]), ("validation_failed", "B-001"))
        # The error summary names the original batch.
        self.assertIn("already imported as batch B-001", batch["errorSummary"])
        # Still only 6 readings stored.
        self.assertEqual(len(self.readings("FD001_901")), 6)

    # A file with a missing column is recorded as rejected, with nothing stored, but the history still shows it.
    def test_an_invalid_file_is_recorded_but_stores_no_observation(self):
        # Upload a file that is missing the sensor_7 column.
        result = self.upload(csv_bytes(observations({"FD001_901": range(1, 7)}).drop(columns=["sensor_7"])))
        # The batch answer.
        batch = result["batch"]
        # The batch is rejected.
        self.assertEqual(batch["status"], "validation_failed")
        # The problem names the missing column.
        self.assertEqual(batch["issues"][0]["message"], "P30 is missing from the uploaded file.")
        # The error summary explains the file was not imported.
        self.assertIn("The file was not imported.", batch["errorSummary"])
        # No readings were stored.
        self.assertEqual(self.c.db.query_one("SELECT COUNT(*) AS n FROM sensor_readings")["n"], 0)
        # No engine was registered.
        self.assertEqual(self.c.db.query_one("SELECT COUNT(*) AS n FROM engines")["n"], 0)
        # Read the batch history.
        history = self.supervisor.get("/api/batches").get_json()
        # One batch in the history, rejected.
        self.assertEqual((history["total"], history["batches"][0]["status"]), (1, "validation_failed"))

    # Different bytes that hold only already stored observations complete at once, without analysis.
    def test_a_file_of_already_stored_observations_completes_without_analysis(self):
        # Upload the data once.
        self.upload(observations({"FD001_901": range(1, 7)}))
        # Count the engine analyses so far.
        calls = len(self.c.runner.calls)
        # Build the same data again.
        same = observations({"FD001_901": range(1, 7)})
        # Reversing the column order changes the bytes but not the observations.
        result = self.upload(same[list(reversed(same.columns))])
        # It is completed with every row a duplicate, and nothing new.
        self.assertEqual((result["batch"]["status"], result["batch"]["importedRows"], result["batch"]["duplicateRows"]),
                         ("completed", 0, 6))
        # The engine result says no new data.
        self.assertEqual(result["engines"][0]["status"], "no_new_data")
        # The AI was not called again.
        self.assertEqual(len(self.c.runner.calls), calls)


# Tests of the automatic analysis that follows an import.
class AutomaticAnalysisTests(BatchTestCase):
    # Only the engines in the new batch are analysed, but each uses its whole history.
    def test_only_the_engines_in_a_batch_are_analysed_using_their_whole_history(self):
        # Upload three engines, each with six cycles.
        self.upload(observations({"FD001_901": range(1, 7), "FD001_902": range(1, 7), "FD002_903": range(1, 7)}))
        # Forget the earlier model calls.
        self.c.runner.calls.clear()
        # Forget the earlier model inputs.
        self.c.runner.inputs.clear()
        # Upload three new cycles of one engine only.
        result = self.upload(observations({"FD001_902": range(7, 10)}))
        # Only that engine is sent to the AI.
        self.assertEqual(self.c.runner.calls, [["FD001_902"]])
        self.assertEqual(list(self.c.runner.inputs[0]["cycle"]), list(range(1, 10)))  # accumulated history
        # Read its current assessment.
        analysis = self.engine("FD001_902")["analysis"]
        # Cycle 9, from batch B-002, started by the batch.
        self.assertEqual((analysis["cycle"], analysis["batchId"], analysis["trigger"]), (9, "B-002", "Batch Analysis"))
        # The batch engine result points at the same assessment.
        self.assertEqual(result["engines"][0]["analysisId"], analysis["id"])
        # The other engine keeps its B-001 assessment.
        self.assertEqual(self.engine("FD001_901")["analysis"]["batchId"], "B-001")

    # An engine with fewer than 5 cycles is stored but not assessed, until enough cycles arrive.
    def test_an_engine_with_too_few_cycles_is_imported_but_not_assessed(self):
        # Upload an engine with only three cycles.
        result = self.upload(observations({"FD003_904": range(1, 4)}))
        # The batch itself completes.
        self.assertEqual(result["batch"]["status"], "completed")
        # One engine had too few cycles.
        self.assertEqual(result["batch"]["insufficientEngines"], 1)
        # Read that engine result.
        engine_result = result["engines"][0]
        # It is marked insufficient data.
        self.assertEqual(engine_result["status"], "insufficient_data")
        # The error gives the cycle count and the minimum.
        self.assertIn("has 3 recorded cycles; an assessment needs at least 5", engine_result["error"])
        # The engine has no assessment and three readings stored.
        self.assertEqual((self.engine("FD003_904")["assessment"], len(self.readings("FD003_904"))), ("none", 3))
        # Upload two more cycles, making five.
        later = self.upload(observations({"FD003_904": range(4, 6)}))
        # This time it is analysed.
        self.assertEqual(later["engines"][0]["status"], "analyzed")
        # Its assessment is at cycle 5.
        self.assertEqual(self.engine("FD003_904")["analysis"]["cycle"], 5)

    # When one engine's analysis fails, its old assessment stays, the others succeed, and a retry fixes it.
    def test_a_failed_analysis_keeps_the_previous_assessment_and_can_be_retried(self):
        # Upload three engines with six cycles each.
        engines = {"FD001_901": range(1, 7), "FD001_902": range(1, 7), "FD001_903": range(1, 7)}
        # Upload them.
        self.upload(observations(engines))
        # Read the current assessment of one engine.
        before = self.engine("FD001_902")["analysis"]
        # Make the fake AI fail for FD001_902 only.
        self.c.runner.fail_engines = {"FD001_902"}
        # Upload new cycles for all three engines.
        result = self.upload(observations({e: range(7, 9) for e in engines}))
        # Read the batch answer.
        batch = result["batch"]
        # The batch is partly analysed, with two good and one failed.
        self.assertEqual((batch["status"], batch["analyzedEngines"], batch["failedEngines"]),
                         ("partially_analyzed", 2, 1))
        # Find the engine that failed.
        failed = next(e for e in result["engines"] if e["engineId"] == "FD001_902")
        # It is marked failed, with the model message.
        self.assertEqual((failed["status"], failed["error"]), ("failed", "Stub model rejected this engine's data."))
        # Read the engine state.
        engine = self.engine("FD001_902")
        # The old assessment is still the current one, and it is marked outdated because newer data arrived.
        self.assertEqual((engine["analysis"]["id"], engine["analysis"]["batchId"]), (before["id"], "B-001"))
        # The old assessment is still there, marked outdated, with the newer batch.
        self.assertEqual((engine["assessment"], engine["latestData"]["batchId"]), ("outdated", "B-002"))
        self.assertEqual(len(self.readings("FD001_902")), 8)  # the observations stay even though the analysis failed

        # Make the AI work again; only supervisors may retry, and retry works once.
        self.c.runner.fail_engines = set()
        # Only supervisors may retry: an engineer gets 403.
        self.assertEqual(self.engineer.post("/api/batches/B-002/retry").status_code, 403)
        # The supervisor retries the batch.
        retried = self.supervisor.post("/api/batches/B-002/retry")
        # The retry is accepted: 202.
        self.assertEqual(retried.status_code, 202)
        # Read the batch after the retry.
        after = self.detail("B-002")
        # Every engine now succeeded.
        self.assertEqual((after["batch"]["status"], after["batch"]["failedEngines"]), ("completed", 0))
        # Read the engine after the retry.
        engine = self.engine("FD001_902")
        # It is current, using batch B-002.
        self.assertEqual((engine["assessment"], engine["analysis"]["batchId"]), ("current", "B-002"))
        # A second retry has nothing to do: 409.
        self.assertEqual(self.supervisor.post("/api/batches/B-002/retry").status_code, 409)
        # The summaries of batch B-002 in the supervisor's inbox, oldest first (the inbox lists the newest first).
        summaries = [n["event"] for n in reversed(self.supervisor.get("/api/notifications").get_json()["notifications"])
                     if n["batchId"] == "B-002"]
        # The first run reports its two analysed engines and its failure; the retry reports only the engine it retried.
        self.assertEqual(summaries, [
            "Batch B-002 was partially analysed. 2 engines analysed. None is at High or Critical risk. 0 new alerts. "
            "1 analysis failed.",
            "Batch B-002 completed after the retry. 1 engine analysed. None is at High or Critical risk. 0 new alerts."])
        # The administrators' notice of the failure gives its reason.
        self.assertIn("Batch B-002 was partially analysed. 1 engine analysis failed. Stub model rejected this engine's data.",
                      [n["event"] for n in self.admin.get("/api/notifications").get_json()["notifications"]])

    # When every analysis fails, the batch is failed, its data is kept, and administrators are told.
    def test_when_every_analysis_fails_the_batch_fails_but_its_data_is_kept(self):
        # Make the fake AI fail for the whole batch.
        self.c.runner.fail = True
        # Upload an engine with new data.
        batch = self.upload(observations({"FD001_901": range(1, 7)}))["batch"]
        # The batch failed, with six rows imported and one failed engine.
        self.assertEqual((batch["status"], batch["importedRows"], batch["failedEngines"]), ("failed", 6, 1))
        # Read the administrators inbox.
        admin_inbox = self.admin.get("/api/notifications").get_json()["notifications"]
        # They were told that batch B-001 failed.
        self.assertTrue(any("B-001" in n["event"] and "failed" in n["event"] for n in admin_inbox))

    # Alerts follow the rules, do not duplicate while open, and each batch ends with one summary.
    def test_batch_alerts_follow_the_rules_without_duplicates_and_end_with_one_summary(self):
        self.c.runner.rul = 5  # Critical, Health Score 32.8: both default rules fire
        # Upload two engines with six cycles each.
        self.upload(observations({"FD001_901": range(1, 7), "FD002_902": range(1, 7)}))
        # Four engine alerts were raised.
        self.assertEqual(len(self.engine_alerts(self.engineer)), 4)
        # Upload the next two cycles of both engines.
        self.upload(observations({"FD001_901": range(7, 9), "FD002_902": range(7, 9)}))
        self.assertEqual(len(self.engine_alerts(self.engineer)), 4)  # same conditions still open: no duplicates
        # Keep only the summary notices for the supervisor.
        summaries = [n for n in self.supervisor.get("/api/notifications").get_json()["notifications"]
                     if n["batchId"] == "B-001"]
        # Exactly one summary for the batch.
        self.assertEqual(len(summaries), 1)
        # The summary is Critical, the most serious risk.
        self.assertEqual(summaries[0]["severity"], "Critical")
        # The summary text names the counts and the engines.
        self.assertEqual(summaries[0]["event"],
                         "Batch B-001 completed. 2 engines analysed. 2 need attention (2 Critical, 0 High): "
                         "FD001_901, FD002_902. 4 new alerts.")


# Tests of the e-mail summary for a batch.
class BatchEmailTests(BatchTestCase):
    # The server address is fake, so e-mails fail; that is fine, the test checks how many were attempted.
    app_overrides = {"smtp_host": "smtp.invalid.example"}

    # One summary e-mail per recipient, not one per alert.
    def test_a_batch_sends_one_summary_email_per_recipient_instead_of_one_per_alert(self):
        # Make every reading raise an alert: RUL 5.
        self.c.runner.rul = 5
        # Upload two engines.
        self.upload(observations({"FD001_901": range(1, 7), "FD002_902": range(1, 7)}))
        # Read the e-mail deliveries for this batch alerts.
        emails = self.c.db.query_all(
            "SELECT a.kind, a.batch_id FROM alert_deliveries d JOIN alerts a ON a.id = d.alert_id"
            " WHERE d.channel = 'email'")
        # Each delivery is a system alert for batch B-001.
        self.assertEqual({(e["kind"], e["batch_id"]) for e in emails}, {("system", "B-001")})
        self.assertEqual(len(emails), 2)  # the engineer and the supervisor


# Tests of the status rules, the one-job-at-a-time rule, and restart recovery.
class LifecycleTests(BatchTestCase):
    # The allowed status changes are accepted; illegal ones raise Conflict; the final status follows the counts.
    def test_status_transitions_follow_the_lifecycle(self):
        # A new batch may move from uploaded to validating.
        require_transition("uploaded", BatchStatus.VALIDATING)
        # An analysing batch may become partially analysed.
        require_transition("analyzing", BatchStatus.PARTIALLY_ANALYZED)
        # A partially analysed batch may be analysed again.
        require_transition("partially_analyzed", BatchStatus.ANALYZING)
        # Completed batches cannot move back; uploaded cannot jump to completed.
        for current, target in [("completed", BatchStatus.ANALYZING), ("uploaded", BatchStatus.COMPLETED),
                                ("validation_failed", BatchStatus.IMPORTING), ("validating", BatchStatus.ANALYZING)]:
            # Each of these illegal moves must raise Conflict.
            with self.assertRaises(Conflict):
                # Try the illegal move.
                require_transition(current, target)
        # Three engines analysed is complete, one failed is partial, none analysed with two failed is failed.
        self.assertEqual([outcome_status(3, 0), outcome_status(2, 1), outcome_status(0, 2)],
                         [BatchStatus.COMPLETED, BatchStatus.PARTIALLY_ANALYZED, BatchStatus.FAILED])

    # While a batch or fleet run is active, another upload or fleet run is refused with 409.
    def test_only_one_batch_or_fleet_run_is_processed_at_a_time(self):
        # Start a batch that is in progress.
        self.upload(observations({"FD001_901": range(1, 7)}))
        # Force the batch into an active status directly in the database.
        self.c.db.execute("UPDATE data_batches SET status = 'analyzing' WHERE id = 'B-001'")
        # Another upload is refused while the batch is running: 409.
        self.assertEqual(self.supervisor.upload(csv_bytes(observations({"FD001_902": range(1, 7)}))).status_code, 409)
        # A fleet analysis is also refused: 409.
        self.assertEqual(self.supervisor.post("/api/fleet/analysis").status_code, 409)
        # Mark the batch as completed, so the gate opens again.
        self.c.db.execute("UPDATE data_batches SET status = 'completed' WHERE id = 'B-001'")
        # A running fleet job also blocks uploads.
        self.c.db.execute("INSERT INTO analysis_jobs (id, status, started_at, total, completed) VALUES (?, 'running', ?, 1, 0)",
                          (new_id(), now_iso()))
        # The running fleet job refuses the new upload too: 409.
        self.assertEqual(self.supervisor.upload(csv_bytes(observations({"FD001_902": range(1, 7)}))).status_code, 409)

    # A batch cut off by a restart is marked failed, its unfinished engines too, and never shows as completed.
    def test_work_interrupted_by_a_restart_is_recorded_and_never_appears_completed(self):
        # Upload two engines with six cycles.
        self.upload(observations({"FD001_901": range(1, 7), "FD001_902": range(1, 7)}))
        # The database handle for direct changes.
        db = self.c.db
        # Simulate a batch that was analysing when the server stopped.
        db.execute("UPDATE data_batches SET status = 'analyzing', completed_at = NULL WHERE id = 'B-001'")
        # Pretend one engine was still pending when the server stopped.
        db.execute("UPDATE batch_engine_results SET status = 'pending' WHERE engine_id = 'FD001_902'")
        # A second batch that was still importing.
        db.execute("INSERT INTO data_batches (id, seq, original_filename, file_hash, file_size, uploaded_by,"
                   " uploaded_by_name, status, received_at) VALUES ('B-002', 2, 'x.csv', 'h', 1, ?, 'sup1 Tester',"
                   " 'importing', ?)", (self.user_id("sup1"), now_iso()))
        # Start a new app on the same database: this is the "restart".
        restarted = make_app(runner=StubRunner(), settings=self.c.settings)
        # A client for the restarted app.
        api = Api(restarted)
        # Sign in as the supervisor.
        api.login("sup1", "Passw0rd!x")
        # Read the batch after the restart.
        first = api.get("/api/batches/B-001").get_json()
        # The batch is partly analysed with one failed engine.
        self.assertEqual((first["batch"]["status"], first["batch"]["failedEngines"]), ("partially_analyzed", 1))
        # The pending engine was marked interrupted.
        self.assertIn("interrupted", next(e for e in first["engines"] if e["engineId"] == "FD001_902")["error"])
        # Read the second batch, which had not finished.
        second = api.get("/api/batches/B-002").get_json()["batch"]
        # It is marked failed.
        self.assertEqual(second["status"], "failed")
        # The message says nothing was imported.
        self.assertIn("Nothing was imported", second["errorSummary"])
        # Close the restarted app database.
        restarted.extensions["aeroguard"].db.close()

    # With a real background thread, the progress can be followed by polling until the batch finishes.
    def test_background_processing_can_be_followed_by_polling(self):
        # A new app that runs background work on real threads.
        app = make_app(runner=StubRunner(), tasks=ThreadTaskRunner())
        # Create the administrator.
        create_admin(app)
        # A client for the admin.
        admin = Api(app)
        # Sign in as the administrator.
        admin.login(*ADMIN)
        # Create a second supervisor.
        admin.post("/api/users", {"name": "Sup Two", "username": "sup2", "password": "Passw0rd!x", "role": "supervisor"})
        # A client for the second supervisor.
        supervisor = Api(app)
        # Sign in as the second supervisor.
        supervisor.login("sup2", "Passw0rd!x")
        # Upload a batch; it is processed in a background thread.
        response = supervisor.upload(csv_bytes(observations({"FD001_901": range(1, 7)})))
        # Accepted: 202.
        self.assertEqual(response.status_code, 202)
        # Read the batch id.
        batch_id = response.get_json()["batch"]["id"]
        # Poll for up to ten seconds (200 times, 0.05 s apart) until the status is final.
        for _ in range(200):
            # Read the batch current status.
            batch = supervisor.get(f"/api/batches/{batch_id}").get_json()["batch"]
            # Stop once it is no longer in progress.
            if batch["status"] not in ("uploaded", "validating", "importing", "analyzing"):
                # The batch is no longer in progress, so stop waiting.
                break
            # Wait 50 milliseconds before checking again.
            time.sleep(0.05)
        # The batch completes with one analysed engine.
        self.assertEqual((batch["status"], batch["analyzedEngines"]), ("completed", 1))
        # Close the database.
        app.extensions["aeroguard"].db.close()


# Tests of who may upload, retry and see batch records.
class BatchPermissionTests(BatchTestCase):
    # Only supervisors upload and retry; anonymous callers get 401 and nothing is stored.
    def test_only_supervisors_upload_and_retry(self):
        # The file content for the permission checks.
        content = csv_bytes(observations({"FD001_901": range(1, 7)}))
        # An engineer may not upload: 403.
        self.assertEqual(self.engineer.upload(content).status_code, 403)
        # An administrator may not upload: 403.
        self.assertEqual(self.admin.upload(content).status_code, 403)
        # An anonymous client is refused: 401.
        self.assertEqual(Api(self.app).upload(content).status_code, 401)
        # Nothing was stored by the refused uploads.
        self.assertEqual(self.c.db.query_one("SELECT COUNT(*) AS n FROM data_batches")["n"], 0)
        # A supervisor uploads a batch.
        self.upload(content)
        # Only a supervisor may retry: the admin gets 403.
        self.assertEqual(self.admin.post("/api/batches/B-001/retry").status_code, 403)

    # Batch records are for supervisors and administrators only.
    def test_batch_records_are_visible_to_supervisors_and_administrators_only(self):
        # Upload one batch so there is something to read.
        self.upload(observations({"FD001_901": range(1, 7)}))
        # Each role expected answer for listing and reading batches.
        for api, expected in [(self.supervisor, 200), (self.admin, 200), (self.engineer, 403), (Api(self.app), 401)]:
            # The list answer for this role.
            self.assertEqual(api.get("/api/batches").status_code, expected)
            # The single batch answer for this role.
            self.assertEqual(api.get("/api/batches/B-001").status_code, expected)
        # An unknown batch id is 404.
        self.assertEqual(self.supervisor.get("/api/batches/B-999").status_code, 404)

    # Everyone signed in can download the template as a CSV attachment.
    def test_every_signed_in_user_can_download_the_template(self):
        # Each signed-in role downloads the template.
        for api in (self.supervisor, self.admin, self.engineer):
            # Download the template.
            resp = api.get("/api/batches/template.csv")
            # It is a CSV file, sent as a download.
            self.assertEqual((resp.status_code, resp.mimetype), (200, "text/csv"))
            # The attachment header is set.
            self.assertIn("attachment", resp.headers["Content-Disposition"])
        # An anonymous client is refused: 401.
        self.assertEqual(Api(self.app).get("/api/batches/template.csv").status_code, 401)

    # The upload form's data dictionary comes from /api/meta and covers exactly the required columns.
    def test_meta_describes_every_required_column(self):
        # Read the reference data as an engineer.
        meta = self.engineer.get("/api/meta").get_json()
        # The three operating settings in NASA's order: file column name, internal key and unit.
        self.assertEqual([(s["symbol"], s["key"], s["unit"]) for s in meta["operatingSettings"]],
                         [("altitude", "setting_1", "thousand ft"), ("Mach", "setting_2", ""), ("TRA", "setting_3", "")])
        # The file names of every described setting and sensor, in order.
        described = [column["symbol"] for column in meta["operatingSettings"] + meta["sensors"]]
        # The required columns are the engine, the cycle, then exactly those names.
        self.assertEqual(meta["batchUpload"]["requiredColumns"], ["subset", "unit", "cycle", *described])

    # An upload request with no file is refused with 422.
    def test_an_upload_without_a_file_is_refused(self):
        # Post an upload form with no file.
        resp = self.supervisor.call("POST", "/api/batches", data={}, content_type="multipart/form-data")
        # Refused as invalid input: 422.
        self.assertEqual(resp.status_code, 422)
