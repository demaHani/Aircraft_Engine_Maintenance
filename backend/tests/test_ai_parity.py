# FILE PURPOSE: proves the AeroGuard AI gives exactly the AI team's published results, using the real models.
# The CSV reader (for the team's result file), JSON (for the SHAP file), the unit-test framework, and file paths.
import csv
# JSON, to read the AI team's result file.
import json
# The unit-test framework.
import unittest
# Paths within the project.
from pathlib import Path

# numpy and pandas for the arithmetic and tables in the checks.
import numpy as np
# pandas, to read the NASA data.
import pandas as pd

# The production runner, the settings (for the model file locations), and the engine repository.
from app.ai.model_runner import XGBoostIsolationRunner
# The settings, with the model file paths.
from app.config import Settings
# The map from file column names (symbols) to internal keys.
from app.domain.sensors import FILE_TO_KEY
# The repository that reads stored engines.
from app.repositories.engines import EngineRepository
# The harness helpers: the admin login, the NASA file path, the test client and the app builder.
from tests.support.harness import ADMIN, NASA_CSV, Api, create_admin, make_app

# The folder with the AI team's reference results.
FIXTURES = Path(__file__).parent / "fixtures"
# Largest allowed difference in predicted RUL (cycles).
RUL_TOLERANCE = 0.01
# Largest allowed difference in Health Score.
HEALTH_TOLERANCE = 0.02
# Largest allowed difference in a SHAP value.
SHAP_TOLERANCE = 1e-3
# Number of engines in the NASA test set.
ENGINES = 707


# Reads the team's reference results into a dictionary keyed by engine id.
def team_results() -> dict[str, dict]:
    # newline="" is the correct way to open CSV files.
    with open(FIXTURES / "final_engine_health_results.csv", newline="") as f:
        # DictReader turns each row into a dictionary keyed by the column names.
        return {r["engine_id"]: r for r in csv.DictReader(f)}


# Checks the inference code on the raw NASA file, without the database.
class ModelParityTests(unittest.TestCase):
    # Runs once for the whole class: the expensive model run happens only once.
    @classmethod
    def setUpClass(cls):
        # Read the default settings, which point at the model files.
        settings = Settings()
        # Read the NASA sample data.
        # The file uses the engineering symbols, so rename them to the internal keys the model expects.
        cls.readings = pd.read_csv(NASA_CSV).rename(columns=FILE_TO_KEY)
        # Build the production runner from the model files.
        runner = XGBoostIsolationRunner(settings.rul_model_path, settings.anomaly_model_path)
        # Run the real models and index the results by engine id.
        cls.outputs = {o.engine_id: o for o in runner.run(cls.readings)}
        # Read the AI team's published results.
        cls.team = team_results()

    # Every one of the 707 engines must have a result, and exactly the team's engines.
    def test_every_engine_has_a_result(self):
        # There must be one result per team engine.
        self.assertEqual(len(self.team), ENGINES)
        # The engines analysed match the team's list.
        self.assertEqual(set(self.outputs), set(self.team))

    # The RUL and anomaly flag must match the team's for every engine (within tolerance).
    def test_rul_and_anomaly_match_the_team_results(self):
        # Collect the engines that differ: (engine, team value, our value).
        mismatches = [(e, row["predicted_rul"], self.outputs[e].predicted_rul) for e, row in self.team.items()
                      if abs(self.outputs[e].predicted_rul - float(row["predicted_rul"])) >= RUL_TOLERANCE
                      or self.outputs[e].anomaly_flag != int(row["anomaly_flag"])]
        # The first three differences are shown if any exist; an empty list means success.
        self.assertEqual(mismatches[:3], [])

    # Each of the team's top SHAP features must match our value (within tolerance).
    def test_shap_values_match_the_teams_tree_explainer(self):
        # Count compared features and collect mismatches.
        compared, mismatches = 0, []
        # Read the team's SHAP explanations for each engine.
        for entry in json.loads((FIXTURES / "shap_engine_explanations.json").read_text()):
            # This engine's values from the deployed model.
            contributions = self.outputs[entry["engine_id"]].contributions
            # Each of the team's top features.
            for item in entry["top_features"]:
                # Count one compared feature.
                compared += 1
                # A value outside the tolerance is a mismatch.
                if abs(contributions[item["feature"]] - item["shap_value"]) > SHAP_TOLERANCE:
                    # Record it.
                    mismatches.append((entry["engine_id"], item["feature"]))
        # 707 engines with five features each: 3,535 comparisons, as documented.
        self.assertEqual(compared, ENGINES * 5)
        # No mismatches allowed.
        self.assertEqual(mismatches[:3], [])

    # The overall accuracy (RMSE and MAE) against the true remaining life must match the documented numbers.
    def test_accuracy_against_the_nasa_ground_truth(self):
        """RMSE of the predicted RUL at each engine's last cycle against RUL_CAPPED (ground truth capped at 125)."""
        # The last row of each engine (its final cycle).
        last = self.readings.sort_values(["subset", "unit", "cycle"]).groupby(["subset", "unit"]).tail(1)
        # The error of each engine: predicted minus true.
        errors = np.array([self.outputs[f"{s}_{u}"].predicted_rul - truth
                           for s, u, truth in zip(last["subset"], last["unit"], last["RUL_CAPPED"], strict=True)])
        # Root mean square error: the square root of the average of the squared errors.
        rmse = float(np.sqrt(np.mean(errors ** 2)))
        self.assertAlmostEqual(rmse, 11.172, places=2)  # documented in the README; a change means the model changed
        # Mean absolute error: the average of the errors without their sign.
        self.assertAlmostEqual(float(np.mean(np.abs(errors))), 7.679, places=2)


# Checks the whole stored pipeline: upload the NASA file as a batch, store it, read it back, and compare.
class StoredPipelineParityTests(unittest.TestCase):
    """Scenario 2: the NASA demonstration file uploaded through the batch workflow and analysed automatically."""

    # Runs once for the whole class: the upload and the analysis happen only once.
    @classmethod
    def setUpClass(cls):
        # Build a fresh app for the whole-upload test.
        cls.app = make_app()
        # Its service container.
        cls.c = cls.app.extensions["aeroguard"]
        # Create the first administrator.
        create_admin(cls.app)
        # Sign in as the administrator and create a supervisor.
        admin = Api(cls.app)
        # Sign in as the administrator.
        admin.login(*ADMIN)
        # Create the supervisor account.
        admin.post("/api/users", {"name": "Sup Tester", "username": "sup1", "password": "Passw0rd!x",
                                  "role": "supervisor"})
        # A client for the supervisor.
        cls.supervisor = Api(cls.app)
        # Sign in as the supervisor.
        cls.supervisor.login("sup1", "Passw0rd!x")
        # Upload the whole NASA file as a batch.
        cls.response = cls.supervisor.upload(NASA_CSV.read_bytes(), NASA_CSV.name)
        # The batch id from the upload answer.
        cls.batch_id = cls.response.get_json()["batch"]["id"]
        # Read the batch details back.
        cls.detail = cls.supervisor.get(f"/api/batches/{cls.batch_id}").get_json()
        # Read the team's results.
        cls.team = team_results()
        # The newest saved assessment of every engine.
        cls.saved = cls.c.fleet._analyses.latest_for_all_engines()

    # Closes the database after all tests in the class.
    @classmethod
    def tearDownClass(cls):
        # Close the database.
        cls.c.db.close()

    # The batch must be accepted, completed, and every row and engine counted correctly.
    def test_the_batch_imported_every_observation_and_engine(self):
        # The batch details from the server.
        batch = self.detail["batch"]
        # The upload is accepted: 202.
        self.assertEqual(self.response.status_code, 202)
        # The batch finished as completed.
        self.assertEqual(batch["status"], "completed")
        # Count the rows of the NASA file.
        rows = len(pd.read_csv(NASA_CSV))
        # Every row is valid and imported.
        self.assertEqual((batch["totalRows"], batch["validRows"], batch["importedRows"]), (rows, rows, rows))
        # Every engine is new, and every engine was analysed.
        self.assertEqual((batch["totalEngines"], batch["newEngines"], batch["analyzedEngines"]), (ENGINES, ENGINES, ENGINES))
        # The RUL columns of the NASA file are extra and must be listed as ignored.
        self.assertEqual(batch["ignoredColumns"], ["RUL", "RUL_CAPPED"])

    # Every saved assessment must agree with the team's values for RUL, flag, Health Score, risk, action and cycle.
    def test_saved_assessments_match_the_team_results(self):
        # Collect the engines whose values do not match.
        mismatches = []
        # Compare each engine with the team's value.
        for engine_id, expected in self.team.items():
            # The stored analysis of this engine.
            got = self.saved[engine_id]
            # All six comparisons must hold for the engine to count as a match.
            ok = (abs(got["rul"] - float(expected["predicted_rul"])) < RUL_TOLERANCE
                  and got["anomaly_flag"] == int(expected["anomaly_flag"])
                  and abs(got["health_score"] - float(expected["health_score"])) < HEALTH_TOLERANCE
                  and got["risk"] == expected["risk_level"]
                  and got["action_label"] == expected["maintenance_recommendation"]
                  and got["cycle"] == int(expected["current_cycle"]))
            # Count it as a mismatch if the value is off.
            if not ok:
                # Record the mismatch.
                mismatches.append(engine_id)
        # No mismatches allowed.
        self.assertEqual(mismatches[:3], [])

    # Every assessment belongs to this batch, and every engine outcome says "analyzed" with an analysis id.
    def test_every_assessment_is_linked_to_the_batch(self):
        # Every stored analysis belongs to this one batch.
        self.assertEqual({a["batch_id"] for a in self.saved.values()}, {self.batch_id})
        # Every engine's result is analysed and has an analysis id.
        self.assertTrue(all(e["status"] == "analyzed" and e["analysisId"] for e in self.detail["engines"]))

    # Rows whose Mach number (setting_2) is negative zero must still have it after being stored and read back.
    def test_negative_zero_setting_2_survives_storage(self):
        # Read the NASA file again, with its columns renamed to the internal keys (Mach -> setting_2).
        source = pd.read_csv(NASA_CSV).rename(columns=FILE_TO_KEY)
        # Count the rows whose setting_2 is zero with a negative sign, in the source file.
        expected = int(((source["setting_2"] == 0) & np.signbit(source["setting_2"])).sum())
        # Read the same values back from the database.
        stored = EngineRepository(self.c.db).history_frame(sorted(self.saved))
        # The team's count must be positive.
        self.assertGreater(expected, 0)
        # Stored values with negative zero setting_2 match the team's count.
        self.assertEqual(int(((stored["setting_2"] == 0) & np.signbit(stored["setting_2"])).sum()), expected)
