# Runs the trained models on engines' histories and returns one result per engine. The only place where the models are called.
# Feature building is delegated, unchanged, to the AI team's preprocessing files. SHAP comes from XGBoost's own TreeSHAP.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `logging` writes the messages about loading and failures.
import logging
# `threading` provides the lock that protects the one-time model loading.
import threading
# `Path` is the file-path type used in the signatures.
from pathlib import Path

# numpy (np) for number arrays; pandas (pd) for the input table; xgboost (xgb) for its DMatrix input format.
import numpy as np
# pandas: the table library, used under the short name pd.
import pandas as pd
# XGBoost: the gradient-boosting library, used under the short name xgb.
import xgboost as xgb

# The clipping limit of the RUL prediction (125 cycles).
from ..domain.scoring import RUL_CAP
# The error raised when the AI cannot produce a result.
from ..errors import AnalysisUnavailable
# The AI team's anomaly-feature and prediction code (unchanged).
from .anomaly_preprocessing import predict_anomalies
# The loaders for the two model packages.
from .artifacts import load_anomaly_artifact, load_rul_artifact
# The AI team's RUL feature builder (unchanged).
from .preprocessing import build_rul_features
# The result shape for one engine.
from .types import ModelOutput

# A logger for this module.
log = logging.getLogger(__name__)
# Messages shown to users when the AI cannot run; the technical details are written to the log only.
MODELS_UNAVAILABLE = "The AI models are not available. An administrator can check the AI engine status."
# Message shown when the models fail while analysing data.
INFERENCE_FAILED = "The AI engine could not analyse this sensor data."


# The AI runner. One instance is created by container.py and shared by all requests.
class XGBoostIsolationRunner:
    # The model combination name, stored with each analysis as model_version.
    version = "xgboost-rul-enhanced + isolation-forest"  # stored with each analysis as model_version

    # Remembers where the two model files are; nothing is loaded yet.
    def __init__(self, rul_model_path: Path, anomaly_model_path: Path):
        # Store the path to the RUL model file.
        self._rul_path = Path(rul_model_path)
        # Store the path to the anomaly model file.
        self._anomaly_path = Path(anomaly_model_path)
        # A lock so two threads cannot load the models at the same moment.
        self._lock = threading.Lock()
        # The loaded RUL package; None until it has been loaded.
        self._rul_artifact: dict | None = None      # None until loaded
        # The loaded anomaly package; None until it has been loaded.
        self._anomaly_artifact: dict | None = None

    # ------------------------------------------------------------------ loading (lazy, once per process)
    # Loads both model packages the first time they are needed; later calls return at once.
    def _ensure_loaded(self) -> None:
        # Fast path: both packages are already loaded, so there is nothing to do.
        if self._rul_artifact is not None and self._anomaly_artifact is not None:
            return  # fast path: already loaded
        # Only one thread at a time may load the models.
        with self._lock:
            # Check again inside the lock: another thread may have loaded them while this one waited.
            if self._rul_artifact is not None and self._anomaly_artifact is not None:
                return  # another thread loaded them while we waited for the lock
            # Try to load both packages; any problem is handled below.
            try:
                # Load the RUL package.
                rul = load_rul_artifact(self._rul_path)
                # Load the anomaly package.
                anomaly = load_anomaly_artifact(self._anomaly_path)
                # The Health Score formula assumes the same cap the model was trained with.
                if float(rul["rul_cap"]) != RUL_CAP:
                    # Refuse to run with mismatched caps.
                    raise ValueError(f"RUL model was trained with cap {rul['rul_cap']}, the rule layer uses {RUL_CAP}.")
            # Any failure (missing file, corrupt file, version mismatch) is logged in full and reported politely.
            except Exception as exc:  # missing or corrupt file, version mismatch...
                # Write the full error and traceback to the log.
                log.exception("Could not load the AI artifacts (%s, %s)", self._rul_path, self._anomaly_path)
                # Raise the user-friendly error, keeping the original as its cause.
                raise AnalysisUnavailable(MODELS_UNAVAILABLE) from exc
            # Store both packages for later use.
            self._rul_artifact, self._anomaly_artifact = rul, anomaly
            # Write a log line saying which files were loaded.
            log.info("AI artifacts loaded (%s, %s)", self._rul_path.name, self._anomaly_path.name)

    # True when the models can be used; loads them if necessary.
    def is_ready(self) -> bool:
        """True when the models can be loaded (loads them if needed)."""
        # Try to load the models.
        try:
            # Load them now if they are not loaded yet.
            self._ensure_loaded()
            # Loading worked, so the models are ready.
            return True
        # A load failure means "not ready", not a crash.
        except AnalysisUnavailable:
            # Report not ready.
            return False

    # ------------------------------------------------------------------ inference
    # Runs the models for every engine in `readings` and returns one ModelOutput per engine.
    def run(self, readings: pd.DataFrame) -> list[ModelOutput]:
        """Assess every engine in `readings` (their full histories) at its latest cycle."""
        # Nothing to assess: refuse with a clear message.
        if readings.empty:
            # Refuse: there are no readings, so there is nothing to assess.
            raise AnalysisUnavailable("No sensor readings were provided to the AI engine.")
        # Make sure the models are loaded.
        self._ensure_loaded()
        # Local names for the two packages, to keep the lines below short.
        rul_art, ano_art = self._rul_artifact, self._anomaly_artifact
        # Run the models; any failure is handled below.
        try:
            # `latest` = one row per engine (its latest cycle); `features` = the model input for those rows.
            latest, features = build_rul_features(readings, rul_art)
            # Predict RUL for every row, convert to decimal numbers, and clip into the range 0 to 125 cycles.
            predicted = np.clip(np.asarray(rul_art["model"].predict(features), dtype=float), 0.0, RUL_CAP)
            # The SHAP contribution of each feature for each engine.
            contributions = self._shap_contributions(rul_art["model"], features)
            # The anomaly results, indexed by engine id for easy lookup.
            anomalies = predict_anomalies(readings, ano_art).set_index("engine_id")
        # Any failure inside the models is logged in full and reported politely.
        except Exception as exc:
            # Write the full error and traceback to the log.
            log.exception("AI inference failed")
            # Raise the user-friendly error, keeping the original as its cause.
            raise AnalysisUnavailable(INFERENCE_FAILED) from exc

        # Combine the three results per engine into one ModelOutput each.
        outputs: list[ModelOutput] = []
        # The feature names, in the same order as the contribution columns.
        columns = list(features.columns)
        # `i` is the row number; `row` holds the engine's identity and latest cycle.
        for i, row in enumerate(latest.itertuples(index=False)):
            # The engine this row belongs to.
            engine_id = row.engine_id
            # The anomaly model must have a result for every engine.
            if engine_id not in anomalies.index:
                # Refuse when the anomaly result is missing.
                raise AnalysisUnavailable(f"The anomaly model returned no result for {engine_id}.")
            # This engine's anomaly result.
            anomaly = anomalies.loc[engine_id]
            # Build the engine's ModelOutput from the three results.
            outputs.append(ModelOutput(
                engine_id=engine_id,
                subset=str(row.subset),
                unit=int(row.unit),
                cycle=int(row.cycle),
                predicted_rul=float(predicted[i]),
                anomaly_score=float(anomaly["anomaly_score_raw"]),
                anomaly_flag=int(anomaly["anomaly_flag"]),
                # zip pairs each feature name with its value; strict=True fails loudly if the lengths differ.
                contributions=dict(zip(columns, map(float, contributions[i]), strict=True)),
                features=dict(zip(columns, map(float, features.iloc[i].to_numpy()), strict=True)),
            ))
        # Return one result per engine.
        return outputs

    # Computes the SHAP contributions with XGBoost's own built-in method.
    @staticmethod
    def _shap_contributions(model, features: pd.DataFrame) -> np.ndarray:
        """One row per engine, one column per feature: that feature's SHAP value in RUL cycles."""
        # pred_contribs=True asks XGBoost for the SHAP values; DMatrix wraps the table in XGBoost's own format.
        values = model.get_booster().predict(xgb.DMatrix(features), pred_contribs=True)
        # Drop the last column: it is the model's base value, not a feature.
        return np.asarray(values)[:, :-1]  # last column is the bias term
