# Turns the model's SHAP numbers into the key factors (which sensors matter, and how), and writes the built-in explanation sentences.
# SHAP is additive, so a sensor's contribution is the exact sum of the contributions of all model features built from that sensor.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `re` provides the regular expression used to recognise sensor feature names.
import re

# The action tiers (the fixed maintenance action per risk level) and the risk-level enum.
from ..domain.recommendations import ACTION_TIERS
# The four risk levels as an enum.
from ..domain.enums import RiskLevel
# The sensor catalogue, used to look up a sensor's symbol, name and unit.
from ..domain.sensors import SENSOR_BY_KEY
# The shapes and source labels shared with the rest of the AI layer.
from .types import LANGUAGE_MODEL_SOURCE, TEMPLATE_SOURCE, ModelOutput, NarrationContext, Narrative
# Writes "about 6 cycles", "about 1 cycle" or "less than 1 cycle", and rounds the Health Score as the page does.
from ..wording import about_cycles, whole

# A pattern: starts with "sensor_" followed by one or more digits. The parentheses capture the part "sensor_12".
_SENSOR_RE = re.compile(r"^(sensor_\d+)")
# The number of cycles over which the trend is measured.
TREND_WINDOW = 10
# A change larger than this (in standard deviations) counts as rising or falling; smaller changes count as steady.
TREND_THRESHOLD_SIGMA = 0.25  # below this the sensor is described as stable
# A sensor whose total effect is smaller than this many cycles is not reported.
MIN_IMPACT_CYCLES = 0.05  # explanation significance threshold: smaller sensor contributions are not reported
# The sentence used when no sensor passes the threshold.
NO_SIGNIFICANT_FACTOR = "No individual sensor contribution exceeded the explanation significance threshold."

# Feature-name endings made by the AI team's preprocessing, and how to describe each one in words.
# Read as: a feature whose name ends in "_mean10" is the sensor's 10-cycle average, and so on.
_DRIVER_LABELS = {
    "_vs_start": "its change since early life",
    "_delta10": "its 10-cycle change",
    "_delta30": "its 30-cycle change",
    "_mean10": "its 10-cycle average",
    "_mean30": "its 30-cycle average",
    "_mean5": "its 5-cycle average",
    "_std10": "its 10-cycle variability",
    "_std30": "its 30-cycle variability",
}


# Describes which form of a sensor reading the model relied on most, from the feature name's ending.
def _driver_label(feature: str) -> str:
    """Describe which form of the sensor reading the model mainly used."""
    # Check each known ending in turn; the first one that matches gives the description.
    for suffix, label in _DRIVER_LABELS.items():
        # `endswith` checks whether the feature name ends with this suffix.
        if feature.endswith(suffix):
            # Return the matching description.
            return label
    # A feature with no special ending is the raw current reading.
    return "its current reading"


# Groups the 117 features by sensor and picks the top sensors.
def build_factors(output: ModelOutput, max_factors: int = 3) -> list[dict]:
    """Rank sensors by their net SHAP impact on the predicted RUL."""
    # sensor -> the sum of its features' SHAP values.
    net: dict[str, float] = {}
    # sensor -> (the biggest single absolute SHAP value, the name of that feature).
    strongest: dict[str, tuple[float, str]] = {}
    # Go through every feature's SHAP value.
    for feature, value in output.contributions.items():
        # Match the feature name against the sensor pattern.
        match = _SENSOR_RE.match(feature)
        # The other features (the cycle count and the subset flags) are not sensor readings, so they are skipped. The
        # operating settings are never model features: they only choose the flight condition a sensor is compared in.
        if not match:
            continue  # non-sensor features are not reported as factors
        # The captured sensor name, for example "sensor_12".
        sensor = match.group(1)
        # Add this feature's value to the sensor's total (0.0 when the sensor is new).
        net[sensor] = net.get(sensor, 0.0) + value
        # Remember which single feature had the biggest effect for this sensor; it is used to describe the driver.
        if abs(value) > strongest.get(sensor, (-1.0, ""))[0]:
            # Store the new strongest feature for this sensor.
            strongest[sensor] = (abs(value), feature)

    # Sort the sensors by the size of their total effect, biggest first.
    ranked = sorted(net.items(), key=lambda kv: abs(kv[1]), reverse=True)
    # The list of factors that will be returned.
    factors: list[dict] = []
    # Walk the sensors from the biggest effect down.
    for sensor, impact in ranked:
        # Stop when enough factors are collected, or when the remaining effects are too small.
        if len(factors) >= max_factors or abs(impact) < MIN_IMPACT_CYCLES:
            # Stop: the list is full, or the remaining effects are too small to report.
            break
        # The sensor's name, symbol and unit from the catalogue.
        meta = SENSOR_BY_KEY[sensor]
        # Trend = the sensor's normalised change over the last 10 cycles, taken from the model's own input. It is in
        # standard deviations of that sensor in the same flight condition, so a change of flight condition is not a trend.
        delta = output.features.get(f"{sensor}_delta{TREND_WINDOW}", 0.0)
        # Classify the trend as "up", "down" or "flat" (within the threshold).
        direction = "up" if delta > TREND_THRESHOLD_SIGMA else "down" if delta < -TREND_THRESHOLD_SIGMA else "flat"
        # Keys are camelCase because this dictionary is stored as JSON and sent to the frontend as it is.
        factors.append({
            # The position of this factor: 1 is the largest.
            "rank": len(factors) + 1,
            "sensor": sensor,
            "symbol": meta.symbol,
            "name": meta.name,
            "unit": meta.unit,
            "direction": direction,
            # The words for the direction, looked up in a small dictionary.
            "label": {"up": "Increasing trend", "down": "Decreasing trend", "flat": "Stable"}[direction],
            # Text such as "+0.80 σ over the last 10 cycles"; :+.2f shows the sign and two decimals.
            "change": f"{delta:+.2f} σ over the last {TREND_WINDOW} cycles",
            # The rounded total effect in cycles (negative means it lowers the remaining life).
            "rulImpact": round(impact, 1),
            "effect": "Decreases RUL" if impact < 0 else "Increases RUL",
            "driver": _driver_label(strongest[sensor][1]),
            "explanation": "",  # filled in later by the narrator
        })
    # Return the top factors.
    return factors


# ---------------------------------------------------------------------------- shared by every narrator
# Bundles the facts a narrator may use: the engine, the results, and the fixed action for the risk level.
def narration_context(engine: dict, *, cycle: int, rul: float, health: float, risk: str, anomaly_flag: int,
                      factors: list[dict]) -> NarrationContext:
    """The facts a narrator may use: an engine's model results plus the rule layer's action tier."""
    # The fixed action for this risk level.
    tier = ACTION_TIERS[RiskLevel(risk)]
    # Build the context object from the engine row, the results and the action tier.
    return NarrationContext(
        engine_id=engine["id"], dataset=engine["subset"], operating_conditions=engine["operating_conditions"],
        cycle=cycle, rul=rul, health_score=health, risk=risk, anomaly_flag=anomaly_flag, action_label=tier.label,
        timeframe=tier.timeframe, instruction=tier.instruction, factors=factors)


# Turns a narrative into the fields stored on the analysis; each factor receives its explanation text.
def wording_fields(narrative: Narrative, factors: list[dict]) -> dict:
    """The stored analysis fields that hold its wording (the factors keep their numbers, gaining explanations)."""
    # Return the fields that the analysis row stores.
    return {
        "summary": narrative.summary, "recommendation": narrative.recommendation,
        # A new list of factor dictionaries, each with its explanation added; the original factors are not changed.
        "factors": [{**f, "explanation": narrative.factor_explanations.get(f["sensor"], "")} for f in factors],
        "explanation_source": narrative.source,
    }


# A sentence saying who wrote the wording; it is used in the PDF report.
def wording_source(source: str) -> str:
    """One sentence on who wrote an analysis's wording, for reports."""
    # The Groq case gets its own sentence.
    if source == LANGUAGE_MODEL_SOURCE:
        # Groq wrote the wording: say so.
        return "The explanation text was written by the Groq language model from the model results and SHAP values."
    # Every other source is the built-in wording.
    return "The explanation text is AeroGuard's built-in wording, filled in with the model results and SHAP values."


# ---------------------------------------------------------------------------- template narrator
# Words used to describe each trend direction inside a sentence.
_TREND_PHRASE = {"up": "has been rising", "down": "has been falling", "flat": "has stayed steady"}
# Words for the rank of a factor. The first and second contributors get their own sentence.
_RANK_PHRASE = {1: "This is the largest contributor.", 2: "This is the second largest contributor."}


# The built-in sentence about one factor.
def _factor_text(f: dict) -> str:
    """The built-in sentence about one factor."""
    # "lowers" for a negative (harmful) effect, "raises" for a positive one.
    verb = "lowers" if f["rulImpact"] < 0 else "raises"
    # The rank sentence; any rank beyond 2 uses the "smaller contributor" text.
    rank = _RANK_PHRASE.get(f["rank"], "This is a smaller contributor.")
    # Assemble the sentence from the sensor name, the trend, the driver and the effect.
    return (
        f"{f['name']} ({f['symbol']}) {_TREND_PHRASE[f['direction']]} over the last {TREND_WINDOW} cycles "
        f"compared with what is normal for this operating condition. The model mainly reads {f['driver']}. "
        f"This {verb} the estimated remaining life by {about_cycles(f['rulImpact'])}. {rank}"
    )


# The first sentence of every recommendation, taken from the fixed action tier.
def deterministic_headline(risk: str) -> str:
    """First sentence of every recommendation, always from the fixed action tier, e.g.
    "Prioritize maintenance inspection (within the next 5 to 10 flight cycles)."."""
    # The action tier for this risk level.
    tier = ACTION_TIERS[RiskLevel(risk)]
    # The label, followed by the timeframe in brackets, and a full stop.
    return f"{tier.label} ({tier.timeframe})."


# The built-in writer of explanations. It needs no internet connection and never fails.
class TemplateNarrator:
    """Rule-based wording. Always available, so a result is never left without an explanation."""

    # Writes the summary, the recommendation, and one sentence per factor.
    def narrate(self, ctx: NarrationContext) -> Narrative:
        # One explanation sentence per factor, keyed by sensor.
        explanations = {f["sensor"]: _factor_text(f) for f in ctx.factors}
        # The anomaly sentence depends on the flag.
        anomaly = (
            "The anomaly check flagged the latest readings as unusual for this operating condition."
            if ctx.anomaly_flag else
            "The anomaly check found the latest readings normal for this operating condition."
        )
        # The opening sentence: risk, remaining life, Health Score, then the anomaly sentence.
        lead = (
            f"{ctx.engine_id} is rated {ctx.risk} risk, with {about_cycles(ctx.rul, 'flight cycle')} of estimated "
            f"remaining life and a Health Score of {whole(ctx.health_score)} out of 100. {anomaly}"
        )
        # Name the top sensor when there is one; otherwise say that no sensor passed the threshold.
        if ctx.factors:
            # The first factor is the largest contributor.
            top = ctx.factors[0]
            # Add the sentence naming that sensor.
            lead += f" The sensor with the largest effect is {top['name']} ({top['symbol']})."
        # No factor passed the threshold: use the standard sentence.
        else:
            # No sensor was significant, so add the standard sentence.
            lead += f" {NO_SIGNIFICANT_FACTOR}"
        # A list of all the factor sensors, joined with commas, for example "Sensor A (T2), Sensor B (P2)".
        focus = ", ".join(f"{f['name']} ({f['symbol']})" for f in ctx.factors)
        # The fixed instruction, followed by the sensors to start with, when there are any.
        detail = ctx.instruction + (f" Start with the {focus}." if focus else "")
        # Return the finished narrative.
        return Narrative(
            summary=lead,
            recommendation=f"{deterministic_headline(ctx.risk)} {detail}",
            factor_explanations=explanations,
            source=TEMPLATE_SOURCE,
        )
