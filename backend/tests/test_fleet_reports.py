# FILE PURPOSE: tests the fleet dashboard, the fleet-wide re-analysis job, and the PDF reports.
# os and tempfile handle the temporary PDF file; shutil finds the pdftotext tool; subprocess runs it.
import os
# Copy the PDF bytes to a temporary file.
import shutil
# Run the external pdftotext tool.
import subprocess
# Create temporary files for the PDF.
import tempfile
# time pauses while the background job runs; unittest provides the test base and skipping.
import time
# Pause while the background job runs.
import unittest

# Clock helpers for inserting rows directly, the base test class, and the test helpers.
from app.clock import new_id, now_iso
# The base test class with the admin, engineer and supervisor.
from tests.base import AppTestCase
# Helpers: a test client, a CSV writer and the observation table builder.
from tests.support.harness import Api, csv_bytes, make_app, observations
# The fake AI runner.
from tests.support.stubs import StubRunner


# Tests of the fleet dashboard and the fleet re-analysis job.
class FleetTests(AppTestCase):
    # Use the fake AI runner with RUL 100.
    def make_runner(self):
        # Use the fake AI runner with RUL 100.
        return StubRunner(rul=100.0)

    # Starts a fleet job and polls until it is no longer running (up to five seconds).
    def run_job(self):
        # Start a fleet re-analysis as the supervisor.
        resp = self.supervisor.post("/api/fleet/analysis")
        # The job starts in the background: 202.
        self.assertEqual(resp.status_code, 202)
        # Poll the job up to 100 times (about five seconds).
        for _ in range(100):
            # Read the job's progress.
            job = self.supervisor.get("/api/fleet/analysis").get_json()["job"]
            # Stop polling once the job is no longer running.
            if job["status"] != "running":
                # Return the finished job.
                return job
            # Wait 50 milliseconds between polls.
            time.sleep(0.05)
        # `self.fail` ends the test with a message if the job never finished.
        self.fail("fleet job did not finish")

    # Before any analysis, every engine is unassessed and no job has run.
    def test_summary_before_any_analysis(self):
        # Read the fleet summary before any analysis.
        s = self.supervisor.get("/api/fleet/summary").get_json()
        # All 32 engines are unanalysed, and no job has run.
        self.assertEqual((s["total"], s["unanalyzed"], sum(s["counts"].values())), (32, 32, 0))
        # No job exists yet.
        self.assertIsNone(s["job"])

    # The job analyses every engine, and the summary and the engine list reflect it.
    def test_fleet_job_analyses_every_engine_and_updates_summary(self):
        # Run the fleet job to the end.
        job = self.run_job()
        # It completes with all 32 engines done.
        self.assertEqual((job["status"], job["total"], job["completed"]), ("completed", 32, 32))
        # Read the summary after the run.
        s = self.supervisor.get("/api/fleet/summary").get_json()
        # All 32 engines are Low risk, and none is unanalysed.
        self.assertEqual((s["counts"]["Low"], s["unanalyzed"]), (32, 0))
        # Read the engine list as the engineer.
        engines = self.engineer.get("/api/engines").get_json()["engines"]
        # Every engine's assessment came from the fleet run.
        self.assertTrue(all(e["analysis"]["trigger"] == "Fleet Analysis" for e in engines))

    # When the AI is down, the job is marked failed with the reason, and administrators are told.
    def test_job_reports_failure_and_notifies_admins(self):
        # Make the fake AI fail for the whole run.
        self.c.runner.fail = True
        # Run the fleet job, which will fail.
        job = self.run_job()
        # The job is marked failed.
        self.assertEqual(job["status"], "failed")
        # The failure reason mentions the AI being down.
        self.assertIn("down", job["error"])
        # Administrators were told the job failed.
        self.assertTrue(any("failed" in n["event"] for n in self.admin.get("/api/notifications").get_json()["notifications"]))

    # A second job cannot start while one is still running.
    def test_second_job_while_running_is_rejected(self):
        # Import the helpers used for a raw insert.
        from app.clock import new_id, now_iso
        # Insert a running job directly, to simulate one in progress.
        self.c.db.execute("INSERT INTO analysis_jobs (id, status, started_at, total, completed) VALUES (?, 'running', ?, 32, 0)",
                          (new_id(), now_iso()))
        # A second start is refused while one is running: 409.
        self.assertEqual(self.supervisor.post("/api/fleet/analysis").status_code, 409)

    # A job left running by a restart is marked failed when the app starts again.
    def test_a_job_interrupted_by_a_restart_is_marked_failed(self):
        # Insert a job left running, as a restart would leave it.
        self.c.db.execute("INSERT INTO analysis_jobs (id, status, started_at, total, completed) VALUES (?, 'running', ?, 32, 3)",
                          (new_id(), now_iso()))
        # Start a new app on the same database, as after a restart.
        restarted = make_app(runner=StubRunner(), settings=self.c.settings)
        # A client for the restarted app.
        api = Api(restarted)
        # Sign in as the supervisor.
        api.login("sup1", "Passw0rd!x")
        # Read the job after the restart.
        job = api.get("/api/fleet/analysis").get_json()["job"]
        # The interrupted job is now failed.
        self.assertEqual(job["status"], "failed")
        # The message says it was interrupted.
        self.assertIn("interrupted", job["error"])
        # Close the restarted app's database.
        restarted.extensions["aeroguard"].db.close()

    # One engine failing does not stop the other 31; the failure is counted and reported.
    def test_one_failing_engine_does_not_stop_the_fleet_run(self):
        # Make engine FD002_3 fail when analysed.
        self.c.runner.fail_engines = {"FD002_3"}
        # Run the fleet job.
        job = self.run_job()
        # One engine failed; 32 were processed and the job completed.
        self.assertEqual((job["status"], job["completed"], job["failed"]), ("completed", 32, 1))
        # Read every engine, keyed by id.
        engines = {e["id"]: e for e in self.engineer.get("/api/engines").get_json()["engines"]}
        # The failed engine has no assessment.
        self.assertIsNone(engines["FD002_3"]["analysis"])
        # The other 31 engines have assessments.
        self.assertEqual(sum(1 for e in engines.values() if e["analysis"]), 31)
        # Read the administrator's inbox.
        admin_inbox = self.admin.get("/api/notifications").get_json()["notifications"]
        # Administrators are told one analysis failed.
        self.assertTrue(any("1 engine analysis failed" in n["event"] for n in admin_inbox))

    # The attention list shows Critical engines first, then High; within a level, the fewest cycles left come first.
    def test_attention_list_is_ranked_critical_first_then_lowest_rul(self):
        # Read the AI runner from the container.
        runner = self.c.runner
        # Five engines with different RUL values.
        for engine, rul in [("FD001_1", 45), ("FD001_2", 15), ("FD001_3", 10), ("FD001_4", 100), ("FD001_5", 70)]:
            # Set the fake AI's RUL for this engine.
            runner.rul = rul
            # Analyse the engine as the engineer.
            self.engineer.post(f"/api/engines/{engine}/analyses")
        # Read the attention list as the supervisor.
        listing = self.supervisor.get("/api/fleet/attention").get_json()["engines"]
        # Critical first (fewest cycles), then High.
        self.assertEqual([e["id"] for e in listing], ["FD001_3", "FD001_2", "FD001_1"])
        # The risk levels match that order.
        self.assertEqual([e["analysis"]["risk"] for e in listing], ["Critical", "Critical", "High"])

    # Alerts raised by a fleet job use the same rules as a batch.
    def test_fleet_job_alerts_use_same_rules(self):
        # Set the RUL to 5 for every engine.
        self.c.runner.rul = 5
        # Run the fleet job.
        self.run_job()
        # A notification was created for each engine.
        self.assertGreaterEqual(len(self.engineer.get("/api/notifications").get_json()["notifications"]), 32)


# Tests of the PDF engine report.
class ReportTests(AppTestCase):
    # Use the fake AI runner with RUL 30.
    def make_runner(self):
        # Use the fake AI runner with RUL 30.
        return StubRunner(rul=30.0)

    # A report cannot be made before an analysis exists.
    def test_report_requires_an_analysis(self):
        # A report before any analysis is refused: 409.
        resp = self.engineer.get("/api/engines/FD001_1/report.pdf")
        # The status is 409.
        self.assertEqual(resp.status_code, 409)

    # The report is a real PDF with the expected content, and it is logged for the reports page.
    def test_report_is_a_real_pdf_with_the_engine_results_and_is_logged(self):
        # Analyse the engine and keep its result.
        analysis = self.engineer.post("/api/engines/FD001_1/analyses").get_json()["analysis"]
        # Log a maintenance action with a note.
        self.engineer.post("/api/engines/FD001_1/maintenance", {"action": "Filter condition inspected", "notes": "Clean."})
        # Download the PDF report as the supervisor.
        resp = self.supervisor.get("/api/engines/FD001_1/report.pdf")
        # The download succeeds.
        self.assertEqual(resp.status_code, 200)
        # The response is a PDF.
        self.assertEqual(resp.mimetype, "application/pdf")
        # Every PDF file starts with the characters "%PDF-".
        self.assertTrue(resp.data.startswith(b"%PDF-"))
        # The file is sent as an attachment.
        self.assertIn("attachment", resp.headers["Content-Disposition"])
        # Read the text of the PDF.
        text = _pdf_text(resp.data)
        # Check the PDF contains these expected pieces of text.
        for expected in ("FD001_1", "Filter condition inspected", analysis["risk"].upper(), "Health Score", "HPC",
                         "AeroGuard's built-in wording"):
            # Each expected text must appear in the PDF.
            self.assertIn(expected, text)
        self.assertEqual(text.count("replace professional judgment"), 1)  # one disclaimer per report
        # Read the report log.
        rows = self.supervisor.get("/api/reports").get_json()["reports"]
        # One report exists, generated by the supervisor.
        self.assertEqual((len(rows), rows[0]["generatedBy"]), (1, "sup1 Tester"))

    # Administrators may also download reports.
    def test_administrators_can_download_reports(self):
        # Analyse the engine as the engineer.
        self.engineer.post("/api/engines/FD001_1/analyses")
        # The administrator may also download the report.
        self.assertEqual(self.admin.get("/api/engines/FD001_1/report.pdf").status_code, 200)

    # The report says which batch its data is based on, and warns about newer data that was not assessed.
    def test_report_names_the_data_it_is_based_on_and_flags_newer_unassessed_data(self):
        # Upload the first six cycles of an engine.
        self.supervisor.upload(csv_bytes(observations({"FD001_901": range(1, 7)})))
        # Make the second upload's analysis fail, so its data stays unassessed.
        self.c.runner.fail = True
        # Upload two more cycles of the same engine.
        self.supervisor.upload(csv_bytes(observations({"FD001_901": range(7, 9)})))
        # Turn the failure mode off again.
        self.c.runner.fail = False
        # Read the PDF for this engine.
        text = _pdf_text(self.engineer.get("/api/engines/FD001_901/report.pdf").data)
        # The report names the first batch.
        self.assertIn("Data up to batch B-001", text)
        # The report warns about the newer batch.
        self.assertIn("Newer data was received in batch B-002", text)
        self.assertEqual(self.c.runner.calls[-1], ["FD001_901"])  # the report itself ran no model


# Reads the text of a PDF with the pdftotext tool. Skips the test when the tool is not installed.
def _pdf_text(data: bytes) -> str:
    """The PDF's text on one line (pdftotext from poppler; Git for Windows ships it in its ucrt64\\bin folder)."""
    # shutil.which returns None when the program is not on the PATH; then the test is skipped.
    if not shutil.which("pdftotext"):
        # Skip this test if the pdftotext tool is missing.
        raise unittest.SkipTest("pdftotext is not on PATH")
    # Write the PDF to a temporary file, because pdftotext reads files.
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        # Write the PDF bytes into the temporary file.
        f.write(data)
    # Run the tool in a block that always removes the file.
    try:
        # Run pdftotext and capture its output as text; "-" means "print to the output".
        text = subprocess.run(["pdftotext", f.name, "-"], capture_output=True, text=True, check=True).stdout
    # Always remove the temporary file, even if the tool failed.
    finally:
        # Delete the temporary file.
        os.unlink(f.name)
    # Collapse all whitespace (including line breaks) into single spaces, so phrases can be searched.
    return " ".join(text.split())
