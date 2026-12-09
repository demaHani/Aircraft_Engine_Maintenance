# Shapes of the data passed between the AI layer and the rest of the backend, and the two contracts (Protocols) that services depend on.
# A contract lists what an object must be able to do, so tests can plug in fakes (tests/support/stubs.py) without XGBoost or Groq.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `dataclass` writes the constructors; `field` gives dictionary fields their own new empty default.
from dataclasses import dataclass, field
# `Protocol` declares the contracts ModelRunner and Narrator.
from typing import Protocol

# pandas, used only in one type hint below.
import pandas as pd


# The raw numbers the models produce for one engine. Read-only once created.
@dataclass(frozen=True)
class ModelOutput:
    """Raw output of the trained models for one engine, before any business rules."""

    engine_id: str        # for example "FD001_7"
    subset: str           # the C-MAPSS subset, for example "FD001"
    unit: int             # the engine number inside its subset
    cycle: int            # the latest cycle the prediction is for
    predicted_rul: float  # flight cycles, already limited to the range 0 to 125
    anomaly_score: float  # the Isolation Forest's raw score
    anomaly_flag: int     # 1 = behaviour looks unusual, 0 = normal
    # feature name -> SHAP value; field(default_factory=dict) gives each object its own new empty dictionary.
    contributions: dict[str, float] = field(default_factory=dict)  # feature -> SHAP value in RUL cycles
    # feature name -> the model's input value at the latest cycle; also a new empty dictionary per object.
    features: dict[str, float] = field(default_factory=dict)  # model input at the latest cycle


# The contract for anything that can run the models. Services only depend on the members listed here.
class ModelRunner(Protocol):
    """Anything that can turn sensor history into ModelOutput. The services depend only on this."""

    # The name of the model combination, stored with each analysis.
    version: str

    # Takes the readings table and returns one ModelOutput per engine. `...` means: only the signature is declared.
    def run(self, readings: pd.DataFrame) -> list[ModelOutput]: ...

    # True when the models can be used.
    def is_ready(self) -> bool: ...


# The facts a narrator may use. It holds nothing that the models or the rule layer did not decide.
@dataclass(frozen=True)
class NarrationContext:
    """Everything a narrator may mention. It contains only facts already decided by the models and rule layer."""
    engine_id: str            # the engine the text is about
    dataset: str              # its C-MAPSS subset
    operating_conditions: int  # how many operating conditions the subset has
    cycle: int                # the latest flight cycle used
    rul: float                # remaining useful life in cycles
    health_score: float       # the Health Score from 0 to 100
    risk: str                 # the risk level text
    anomaly_flag: int         # whether the anomaly check flagged the readings
    action_label: str         # the fixed action headline
    timeframe: str            # when to act
    instruction: str          # the fixed instruction sentence
    factors: list[dict]       # the top sensors and their numbers


# Who wrote an analysis's wording (stored as `explanation_source`). The numbers always come from the models.
TEMPLATE_SOURCE = "template"  # AeroGuard's built-in sentences
LANGUAGE_MODEL_SOURCE = "groq"  # the Groq language model


# The explanation text of one analysis.
@dataclass(frozen=True)
class Narrative:
    summary: str                         # the overall paragraph
    recommendation: str                  # the recommendation paragraph
    factor_explanations: dict[str, str]  # sensor key -> one or two sentences about that sensor
    source: str  # TEMPLATE_SOURCE or LANGUAGE_MODEL_SOURCE: who wrote the text


# The contract for anything that can write explanations.
class Narrator(Protocol):
    # Takes the facts and returns the wording. `...` means: only the signature is declared here.
    def narrate(self, ctx: NarrationContext) -> Narrative: ...
