# FILE PURPOSE: tests the engine pages and the maintenance log: data shown, Health Score formula, failures, counts.
# new_id and now_iso give ids and times; ENGINE_TYPE is the engine type text.
from app.clock import new_id, now_iso
# The engine type text, to compare the stored value.
from app.domain.engines import ENGINE_TYPE
# The repositories used to write test rows directly.
from app.repositories.analyses import AnalysisRepository
# The engine repository, to write test rows directly.
from app.repositories.engines import EngineRepository
# The maintenance repository, to write test rows directly.
from app.repositories.maintenance import MaintenanceRepository
# The base test class with the admin, engineer and supervisor.
from tests.base import AppTestCase
# The fake AI runner, so tests control the results.
from tests.support.stubs import StubRunner

# The engine most of these tests use.
ENGINE = "FD001_1"


# Tests of the engine pages: lists, details, telemetry, analyses and counts.
class EngineTests(AppTestCase):
    # Use the fake AI runner with RUL 100.
    def make_runner(self):
        # Use the fake AI runner with RUL 100.
        return StubRunner(rul=100.0)

    # The list has all 32 seeded engines; the detail shows no assessment and no data receipt.
    def test_engine_list_and_detail_come_from_the_database(self):
        # Read the engine list as the engineer.
        engines = self.engineer.get("/api/engines").get_json()["engines"]
        # The seeded fleet has 32 engines.
        self.assertEqual(len(engines), 32)
        # Read the detail page of one engine.
        detail = self.engineer.get(f"/api/engines/{ENGINE}").get_json()
        # The detail is for the requested engine.
        self.assertEqual(detail["engine"]["id"], ENGINE)
        # Operating conditions of FD001 is 1.
        self.assertEqual(detail["engine"]["operatingConditions"], 1)
        # No analysis exists yet, so the field is null.
        self.assertIsNone(detail["engine"]["analysis"])
        # Data stored before batch tracking: no receipt time is invented for it.
        self.assertEqual((detail["engine"]["assessment"], detail["engine"]["latestData"]), ("none", None))

    # An unknown engine is a 404.
    def test_unknown_engine_is_404(self):
        # An unknown engine is refused with 404.
        self.assertEqual(self.engineer.get("/api/engines/NOPE_1").status_code, 404)

    # The telemetry returns the full history by default, or only the last 40 cycles with ?limit=40.
    def test_telemetry_default_full_and_limited(self):
        # FD002 has the long history used for the telemetry tests.
        long_engine = "FD002_1"
        # The full history of sensor 3.
        full = self.engineer.get(f"/api/engines/{long_engine}/telemetry/sensor_3").get_json()["points"]
        # The last 40 cycles of sensor 3.
        last40 = self.engineer.get(f"/api/engines/{long_engine}/telemetry/sensor_3?limit=40").get_json()["points"]
        # The full history is longer than 40 points.
        self.assertGreater(len(full), 40)
        # The limited view has exactly 40 points.
        self.assertEqual(len(last40), 40)
        # Both views end at the same cycle.
        self.assertEqual(last40[-1]["cycle"], full[-1]["cycle"])
        # Points come back in increasing cycle order.
        self.assertEqual([p["cycle"] for p in last40], sorted(p["cycle"] for p in last40))
        # Points loaded from the seed have no batch id.
        self.assertIsNone(last40[-1]["batchId"])

    # An unknown sensor or a bad limit is refused with 422.
    def test_telemetry_rejects_unknown_sensor_and_bad_limit(self):
        # An unknown sensor is refused with 422.
        self.assertEqual(self.engineer.get(f"/api/engines/{ENGINE}/telemetry/sensor_99").status_code, 422)
        # A limit of zero is refused with 422.
        self.assertEqual(self.engineer.get(f"/api/engines/{ENGINE}/telemetry/sensor_3?limit=0").status_code, 422)
        # A non-number limit is refused with 422.
        self.assertEqual(self.engineer.get(f"/api/engines/{ENGINE}/telemetry/sensor_3?limit=abc").status_code, 422)

    # A manual analysis is stored and appears in the history; it has factors with explanations.
    def test_analysis_is_stored_and_listed_in_history(self):
        # Run a manual analysis of the engine.
        resp = self.engineer.post(f"/api/engines/{ENGINE}/analyses")
        # A new assessment is created: 201.
        self.assertEqual(resp.status_code, 201)
        # Read the saved analysis from the answer.
        a = resp.get_json()["analysis"]
        # Risk Low, started by a manual run.
        self.assertEqual((a["risk"], a["trigger"]), ("Low", "Manual Analysis"))
        # The Health Score for this data is 86.
        self.assertEqual(a["healthScore"], 86.0)
        # The top factor is sensor 11.
        self.assertTrue(a["factors"] and a["factors"][0]["sensor"] == "sensor_11")
        # Every factor has a sentence explaining it.
        self.assertTrue(all(f["explanation"] for f in a["factors"]))
        # Read the assessment history as the supervisor.
        history = self.supervisor.get(f"/api/engines/{ENGINE}/analyses").get_json()["analyses"]
        # History holds exactly the one new assessment.
        self.assertEqual([h["id"] for h in history], [a["id"]])

    # Several RUL and anomaly combinations must give the expected Health Score, risk level and Health Score band.
    def test_health_formula_and_risk_tiers(self):
        # Each row: (RUL, anomaly flag, expected Health Score, expected risk, expected band). The band is the level the
        # Health Score alone points to, so it can be milder than the risk: RUL 15 is Critical with a High-band score.
        for rul, anomaly, health, risk, band in [
                (125, 0, 100.0, "Low", "Low"), (100, 0, 86.0, "Low", "Low"), (70, 0, 69.2, "Medium", "Medium"),
                (45, 0, 55.2, "High", "High"), (60, 1, 33.6, "High", "High"), (15, 0, 38.4, "Critical", "High"),
                (50, 1, 28.0, "Critical", "Critical"), (10, 1, 5.6, "Critical", "Critical")]:
            # Set the fake AI's RUL and anomaly for this case.
            self.c.runner.rul, self.c.runner.anomaly = rul, anomaly
            # Run the analysis with those values.
            a = self.engineer.post(f"/api/engines/{ENGINE}/analyses").get_json()["analysis"]
            # The Health Score, the risk and the band must match the expected values.
            self.assertEqual((a["healthScore"], a["risk"], a["healthBand"]), (health, risk, band), (rul, anomaly))

    # The assessment text names the remaining life as it is stored and shown, never the unrounded prediction.
    def test_the_wording_uses_the_remaining_life_as_shown(self):
        # A prediction just below a half: it is stored with two decimals as 82.5, which the page shows as 83.
        self.c.runner.rul = 82.497
        # Run the analysis.
        a = self.engineer.post(f"/api/engines/{ENGINE}/analyses").get_json()["analysis"]
        # The stored value has two decimals.
        self.assertEqual(a["rul"], 82.5)
        # The sentence rounds the stored value the way the page does: 83, not the 82 of the exact prediction.
        self.assertIn("with about 83 flight cycles of estimated remaining life", a["summary"])

    # When the AI fails, the error is reported clearly, the old assessment stays, and administrators are told.
    def test_failed_analysis_keeps_old_data_and_reports_clearly(self):
        # Save a first good assessment to compare against later.
        first = self.engineer.post(f"/api/engines/{ENGINE}/analyses").get_json()["analysis"]
        # Make the fake AI fail from now on.
        self.c.runner.fail = True
        # Try to run a new analysis, which will fail.
        resp = self.engineer.post(f"/api/engines/{ENGINE}/analyses")
        # The failure is reported as unavailable: 503.
        self.assertEqual(resp.status_code, 503)
        # The error code says the AI was unavailable.
        self.assertEqual(resp.get_json()["error"]["code"], "analysis_unavailable")
        # Read the history again after the failure.
        history = self.engineer.get(f"/api/engines/{ENGINE}/analyses").get_json()["analyses"]
        # The old assessment is still the only one.
        self.assertEqual([h["id"] for h in history], [first["id"]])
        # Read the administrator's inbox.
        admin_inbox = self.admin.get("/api/notifications").get_json()["notifications"]
        # The administrator was told about the failure.
        self.assertTrue(any(n["kind"] == "system" and "failed" in n["event"] for n in admin_inbox))

    # An engine with too few cycles is refused with 409 and the code "insufficient_data".
    def test_not_enough_history_gives_clear_error(self):
        # Delete the readings after cycle 3, leaving too few.
        self.c.db.execute("DELETE FROM sensor_readings WHERE engine_id = ? AND cycle > 3", (ENGINE,))
        # Try to analyse the engine with too little data.
        resp = self.engineer.post(f"/api/engines/{ENGINE}/analyses")
        # Refused with 409.
        self.assertEqual(resp.status_code, 409)
        # The code names the insufficient-data problem.
        self.assertEqual(resp.get_json()["error"]["code"], "insufficient_data")

    # An engine with no readings gets a clear message, and nothing is saved or sent to the AI.
    def test_an_engine_without_readings_is_reported_clearly_and_nothing_is_saved(self):
        # Add an engine with no readings at all.
        EngineRepository(self.c.db).add_engines([("FD001_999", "FD001", 999, ENGINE_TYPE, 1, now_iso())])
        # Try to analyse that empty engine.
        resp = self.engineer.post("/api/engines/FD001_999/analyses")
        # Refused with 409.
        self.assertEqual(resp.status_code, 409)
        # The message says there are no readings.
        self.assertIn("no recorded sensor readings yet", resp.get_json()["error"]["message"])
        # Nothing was saved to the analyses table.
        self.assertEqual(self.c.db.query_one("SELECT COUNT(*) AS n FROM analyses")["n"], 0)
        # The AI was never called for it.
        self.assertEqual(self.c.runner.calls, [])

    # The counts are exact even above the list limits (201 analyses and 501 records).
    def test_record_counts_are_exact_beyond_the_listing_limits(self):
        # Create one assessment to copy many times.
        analysis = self.engineer.post(f"/api/engines/{ENGINE}/analyses").get_json()["analysis"]
        # Read the stored row to use as the template.
        stored = AnalysisRepository(self.c.db).get(analysis["id"])
        # The maintenance repository, for the extra records.
        maintenance = MaintenanceRepository(self.c.db)
        # Add 200 more copies of the analysis and 501 maintenance records, in one transaction.
        with self.c.db.transaction():
            # Insert 200 extra copies of the assessment.
            for _ in range(200):
                # One copy with a new id each time.
                AnalysisRepository(self.c.db).insert({**stored, "id": new_id()})
            # Insert 501 maintenance records.
            for _ in range(501):
                # One record per loop turn, with a fresh id.
                maintenance.insert({"id": new_id(), "engine_id": ENGINE, "performed_on": "2026-01-01",
                                    "action": "Filter condition inspected", "notes": "", "performed_by_id": "x",
                                    "performed_by_name": "x", "created_at": now_iso()})
        # Read the engine page to see the counts.
        detail = self.engineer.get(f"/api/engines/{ENGINE}").get_json()
        # The counts are exact: 201 analyses and 501 records.
        self.assertEqual((detail["analysisCount"], detail["maintenanceCount"]), (201, 501))


# Tests of the maintenance log.
class MaintenanceTests(AppTestCase):
    # The maintenance tests do not need any particular AI result.
    def make_runner(self):
        # Use the fake AI runner (not used by these tests).
        return StubRunner()

    # An engineer logs an action; both the engineer and the supervisor can read it back.
    def test_engineer_logs_and_both_roles_read_it(self):
        # Log a maintenance action as the engineer.
        resp = self.engineer.post(f"/api/engines/{ENGINE}/maintenance",
                                  {"action": "Borescope inspection performed", "notes": " HPC blades checked ", "date": "2026-08-20"})
        # The record was created: 201.
        self.assertEqual(resp.status_code, 201)
        # Read the new record from the answer.
        record = resp.get_json()["record"]
        # The notes are trimmed of spaces, and the engineer's name is recorded.
        self.assertEqual((record["date"], record["notes"], record["performedBy"]), ("2026-08-20", "HPC blades checked", "eng1 Tester"))
        # Both roles must see the same record.
        for api in (self.engineer, self.supervisor):
            # Read the engine's maintenance list for this role.
            records = api.get(f"/api/engines/{ENGINE}/maintenance").get_json()["records"]
            # The list contains only the new record.
            self.assertEqual([r["id"] for r in records], [record["id"]])

    # A record is stored in the database, so it survives a new request.
    def test_records_survive_a_new_request_context(self):
        # Log one action, which is stored in the database.
        self.engineer.post(f"/api/engines/{ENGINE}/maintenance", {"action": "Filter condition inspected"})
        # The row is really stored.
        self.assertEqual(self.c.db.query_one("SELECT COUNT(*) AS n FROM maintenance_records")["n"], 1)

    # Unknown actions, future dates, bad dates, long notes and unknown engines are each refused.
    def test_validation(self):
        # The URL of this engine's maintenance log.
        url = f"/api/engines/{ENGINE}/maintenance"
        # An action that is not on the fixed list is refused: 422.
        self.assertEqual(self.engineer.post(url, {"action": "Made up action"}).status_code, 422)
        # A date in the future is refused: 422.
        self.assertEqual(self.engineer.post(url, {"action": "Filter condition inspected", "date": "2999-01-01"}).status_code, 422)
        # A date that is not a date is refused: 422.
        self.assertEqual(self.engineer.post(url, {"action": "Filter condition inspected", "date": "yesterday"}).status_code, 422)
        # Notes over 1000 characters are refused: 422.
        self.assertEqual(self.engineer.post(url, {"action": "Filter condition inspected", "notes": "x" * 1001}).status_code, 422)
        # Notes that are not text (here a number) are refused with a clear message, not a server error.
        resp = self.engineer.post(url, {"action": "Filter condition inspected", "notes": 5})
        # Status 422, and the message names the problem.
        self.assertEqual((resp.status_code, resp.get_json()["error"]["message"]), (422, "Notes must be text."))
        # An unknown engine is refused: 404.
        self.assertEqual(self.engineer.post("/api/engines/NOPE_1/maintenance", {"action": "Filter condition inspected"}).status_code, 404)

    # The supervisor's overview counts engines with and without records, and lists the latest records with risk.
    def test_supervisor_overview_endpoints(self):
        # Create one record on engine 1.
        self.engineer.post(f"/api/engines/{ENGINE}/maintenance", {"action": "Filter condition inspected"})
        # Create one record on engine 2.
        self.engineer.post("/api/engines/FD001_2/maintenance", {"action": "Visual inspection performed"})
        # Read the fleet's maintenance summary.
        summary = self.supervisor.get("/api/maintenance/summary").get_json()
        # Two engines have records, and 30 do not.
        self.assertEqual(summary, {"enginesWithRecords": 2, "enginesWithoutRecords": 30, "totalEvents": 2})
        # Read the latest maintenance records across the fleet.
        recent = self.supervisor.get("/api/maintenance/recent").get_json()["records"]
        # Two records are listed.
        self.assertEqual(len(recent), 2)
        # Each record shows its engine's risk.
        self.assertIn("engineRisk", recent[0])
