# Loads the two saved model packages the same way on every operating system. The RUL model needs a workaround to load on Windows.
# The workaround replaces XGBoost's machine-specific memory snapshot with its portable "Model" section; predictions are unchanged.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `Path` is the file-path type used in the function signatures.
from pathlib import Path

# joblib loads the Isolation Forest files; xgboost (imported as xgb) rebuilds the booster.
import joblib
# Import XGBoost under the short name xgb; it rebuilds the booster.
import xgboost as xgb
# NumpyUnpickler is joblib's own loader for pickle files that may contain numpy arrays; we subclass it below.
from joblib.numpy_pickle import NumpyUnpickler

# In XGBoost's UBJSON snapshot {"Config": {...}, "Model": {...}}, a key is 'L', an 8-byte big-endian length and the name.
# Keys are sorted, so "Model" is the last entry and its value runs up to the snapshot's closing brace.
# Builds the exact byte sequence that marks the start of the "Model" entry: b"L" + 8-byte length of "Model" + b"Model".
_MODEL_KEY = b"L" + len(b"Model").to_bytes(8, "big") + b"Model"


# A stand-in for XGBoost's Booster class. It only keeps the saved state, without rebuilding XGBoost's internals.
class _BoosterSnapshot:
    """Stands in for xgboost.core.Booster while unpickling and keeps its raw state."""

    # Called by the unpickler with the saved state; stores it under self.state.
    def __setstate__(self, state: dict) -> None:
        # Keep the saved state so the model bytes can be read later.
        self.state = state


# A loader that behaves like joblib's normal loader, except that it swaps XGBoost's Booster for the stand-in above.
class _PortableUnpickler(NumpyUnpickler):
    """joblib's normal loader, except that XGBoost boosters become _BoosterSnapshot placeholders."""
    # Python calls this for every class name stored in the file.
    def find_class(self, module: str, name: str):
        # If the class is XGBoost's Booster, return the placeholder instead.
        if (module, name) == ("xgboost.core", "Booster"):
            # Return the placeholder class instead of XGBoost's real Booster.
            return _BoosterSnapshot
        # Every other class is loaded normally by the parent class.
        return super().find_class(module, name)


# Rebuilds a working XGBoost booster from the raw snapshot bytes.
def booster_from_snapshot(snapshot: bytes) -> xgb.Booster:
    """Build a working XGBoost booster from the portable "Model" part of a saved snapshot."""
    # Find where the "Model" entry starts inside the snapshot.
    start = snapshot.find(_MODEL_KEY)
    # Refuse anything that does not look like an XGBoost snapshot: wrong marker, or not wrapped in braces.
    if start < 0 or not snapshot.startswith(b"{") or not snapshot.endswith(b"}"):
        # Report that the file is not a recognisable model.
        raise ValueError("The RUL model does not contain a recognisable XGBoost model snapshot.")
    # An empty booster object that will receive the model.
    booster = xgb.Booster()
    # Everything after the "Model" key, minus the snapshot's final closing brace, is the model itself.
    # bytearray(...) gives XGBoost a mutable copy of those bytes, as its loader expects.
    booster.load_model(bytearray(snapshot[start + len(_MODEL_KEY):-1]))
    # Return the working booster.
    return booster


# Loads the RUL package: the model plus the feature list and the other values the AI team saved with it.
def load_rul_artifact(path: Path) -> dict:
    """The RUL package (model, feature columns, normaliser...) with its booster restored portably."""
    # Open the file as raw bytes ("rb") and read it with the portable loader.
    with open(path, "rb") as handle:  # "rb" means read as raw bytes
        # ensure_native_byte_order=True makes the numbers use this machine's byte order (needed on Windows).
        artifact = _PortableUnpickler(str(path), handle, ensure_native_byte_order=True).load()
    # The model object is inside the package under the key "model".
    model = artifact["model"]
    # Replace the placeholder booster with a real one, rebuilt from the saved state.
    model._Booster = booster_from_snapshot(bytes(model._Booster.state["handle"]))
    # Safety check: the model must expect exactly as many inputs as the saved feature list names.
    if model._Booster.num_features() != len(artifact["feature_columns"]):
        # Refuse a model that does not match its feature list.
        raise ValueError("The RUL model and its feature list do not match.")
    # Return the complete package.
    return artifact


# Loads the Isolation Forest packages. These are ordinary scikit-learn files, so joblib can read them directly.
def load_anomaly_artifact(path: Path) -> dict:
    """The per-dataset Isolation Forest package (plain scikit-learn objects, portable as saved)."""
    # joblib reads the file and returns the saved object.
    return joblib.load(path)
