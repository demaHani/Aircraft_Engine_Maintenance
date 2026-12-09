# Asks the Groq language model to reword an explanation, and checks the reply strictly before it is used.
# The model only phrases what the rule layer already decided: risk, RUL, Health Score and action tier are never taken from it.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `json` turns the facts into JSON text and reads the reply.
import json

# `requests` sends the HTTP request to Groq.
import requests

# The built-in headline function, so both narrators start the recommendation the same way.
from .explanation import deterministic_headline
# The contexts, the narrative shape and the source label shared with the rest of the AI layer.
from .types import LANGUAGE_MODEL_SOURCE, NarrationContext, Narrative

# The instructions given to the language model. Every rule is a constraint on what it may write.
SYSTEM_PROMPT = """You explain AI engine-health results to aircraft maintenance engineers.
Rules:
- Use ONLY the data in the user message. Never invent numbers, sensors, part names or faults.
- Do not change or contradict the risk level, RUL, Health Score or action tier you are given.
- Sensor trends are in sigma (σ): standard deviations away from what is normal for the engine's operating condition.
- "rulImpact" is how many flight cycles that sensor adds to (+) or removes from (-) the predicted RUL (SHAP).
  A positive rulImpact makes the engine look healthier; never present it as a problem.
- Describe sensor behaviour as evidence to check, never as a confirmed mechanical fault.
- Keep recommendation_detail in line with the action tier: for routine monitoring, say what to keep watching
  rather than asking for inspections.
- Write short, plain sentences (under 25 words each) for a mixed technical audience.
- Reply with a single JSON object and nothing else, in exactly this shape:
{"summary": "2-3 sentences on the engine's overall condition and why",
 "factors": [{"sensor": "<sensor key from input>", "explanation": "1-2 sentences"}],
 "recommendation_detail": "2-3 sentences of concrete things to inspect or verify, tied to the listed sensors
 (the action tier is shown right before this text, so do not repeat it)"}"""

# Longest accepted text (in characters) for each field; longer replies are cut and end with "…".
_MAX = {"summary": 700, "explanation": 450, "recommendation": 700}


# The error raised for any problem with Groq's answer. Callers catch it and keep the built-in text.
class NarrationError(RuntimeError):
    """Groq could not produce usable wording (network error, bad reply...). Callers keep the built-in text."""
    # `pass` means: this class adds no new behaviour; it only has a new name.
    pass


# The Groq client. It is created only when an API key is configured.
class GroqNarrator:
    # Stores the settings. The `session` argument can be replaced by a fake in tests.
    def __init__(self, api_key: str, model: str, base_url: str, timeout: float, session: requests.Session | None = None):
        # Keep the secret key for the Authorization header.
        self._api_key = api_key
        # Keep the model name to ask Groq for.
        self._model = model
        # The chat endpoint: the base address with "/chat/completions" added (any trailing slash is removed first).
        self._url = base_url.rstrip("/") + "/chat/completions"
        # The longest time to wait for an answer, in seconds.
        self._timeout = timeout
        # Use the given session, or create a new one (`x or y` gives x when it is given, otherwise y).
        self._http = session or requests.Session()

    # Asks Groq to write the wording for one assessment.
    def narrate(self, ctx: NarrationContext) -> Narrative:
        """Ask Groq to word this assessment. Raises NarrationError on any problem."""
        # The request body: the model name, a low temperature, a token cap, and the two chat messages.
        payload = {
            "model": self._model,
            "temperature": 0.2,
            "max_completion_tokens": 2500,
            "messages": [
                # The rules for the model.
                {"role": "system", "content": SYSTEM_PROMPT},
                # This engine's facts as JSON; ensure_ascii=False keeps characters such as σ readable.
                {"role": "user", "content": json.dumps(self._facts(ctx), ensure_ascii=False)},
            ],
        }
        # Try to send the request; network problems are handled below.
        try:
            # Send the request. The API key goes in the Authorization header.
            response = self._http.post(
                self._url, json=payload, timeout=self._timeout,
                headers={"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"},
            )
        # No network, timeout, or DNS failure: report it as a NarrationError.
        except requests.RequestException as exc:  # no network, timeout, DNS failure...
            # Keep the original error as the cause.
            raise NarrationError(f"Groq request failed: {exc}") from exc
        # Any answer other than "200 OK" is an error; the first 200 characters of the text help to diagnose it.
        if response.status_code != 200:
            # Report the status code and the start of the text.
            raise NarrationError(f"Groq returned HTTP {response.status_code}: {response.text[:200]}")
        # Try to read the text of the first answer.
        try:
            # OpenAI-style reply: {"choices": [{"message": {"content": "<the model's text>"}}]}
            content = response.json()["choices"][0]["message"]["content"]
        # A reply with a different shape is an error.
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            # Report the unexpected shape, keeping the original error as the cause.
            raise NarrationError("Groq response had an unexpected shape.") from exc
        # Read the JSON out of the text, then check it and convert it into a Narrative.
        return self._to_narrative(ctx, self._parse_json(content))

    # ------------------------------------------------------------------ helpers
    # Builds the only information Groq receives: numbers and labels that AeroGuard has already decided.
    @staticmethod
    def _facts(ctx: NarrationContext) -> dict:
        """The only information Groq receives: numbers and labels already decided by AeroGuard."""
        # Return the facts as a dictionary that will be turned into JSON.
        return {
            "engine": ctx.engine_id,
            "dataset": ctx.dataset,
            "operatingConditions": ctx.operating_conditions,
            "currentCycle": ctx.cycle,
            # round(..., 1) keeps the numbers short and readable for the model.
            "estimatedRulCycles": round(ctx.rul, 1),
            "healthScore": round(ctx.health_score, 1),
            "riskLevel": ctx.risk,
            # bool(...) makes the flag a true or false value rather than 0 or 1.
            "anomalyDetected": bool(ctx.anomaly_flag),
            "actionTier": {"label": ctx.action_label, "timeframe": ctx.timeframe},
            # One small dictionary per key factor, with only the fields the model needs.
            "topFactors": [
                {"sensor": f["sensor"], "symbol": f["symbol"], "name": f["name"], "trend": f["label"],
                 "change": f["change"], "rulImpact": f["rulImpact"], "effect": f["effect"], "mainDriver": f["driver"]}
                for f in ctx.factors
            ],
        }

    # Finds the JSON object inside the model's text and parses it.
    @staticmethod
    def _parse_json(content: str) -> dict:
        """Take the JSON object out of the reply (models sometimes add text around it)."""
        # The first "{" and the last "}" mark the object, even when the model wrapped it in other text.
        start, end = content.find("{"), content.rfind("}")
        # No braces, or they are in the wrong order: there is no JSON object.
        if start == -1 or end <= start:
            # Report that the reply had no JSON.
            raise NarrationError("Groq reply did not contain JSON.")
        # Try to read the text between the braces as JSON.
        try:
            # Read the JSON object into a Python dictionary.
            data = json.loads(content[start:end + 1])
        # The text between the braces is not valid JSON.
        except json.JSONDecodeError as exc:
            # Report invalid JSON, keeping the original error as the cause.
            raise NarrationError("Groq reply was not valid JSON.") from exc
        # JSON that is a list or a number instead of an object is refused.
        if not isinstance(data, dict):
            # Report the wrong shape.
            raise NarrationError("Groq JSON was not an object.")
        # Return the parsed object.
        return data

    # Tidies a piece of text: joins line breaks and extra spaces, and cuts it to the maximum length.
    @staticmethod
    def _clean(value, limit: int) -> str:
        """Collapse whitespace and cut overly long text."""
        # split() with no arguments splits on any whitespace; join puts single spaces back between the words.
        text = " ".join(str(value or "").split())
        # Cut at limit-1 characters and add "…", so the total never exceeds the limit.
        return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"

    # Checks the parsed reply and builds the Narrative. Any missing part is an error.
    def _to_narrative(self, ctx: NarrationContext, data: dict) -> Narrative:
        """Check the reply is complete and build the Narrative; anything missing is an error, not a gap."""
        # Clean the summary and the recommendation detail, each within its length limit.
        summary = self._clean(data.get("summary"), _MAX["summary"])
        # Read the detail text, cleaned and cut to its length limit.
        detail = self._clean(data.get("recommendation_detail"), _MAX["recommendation"])
        # Both are required.
        if not summary or not detail:
            # Refuse a reply that is missing either text.
            raise NarrationError("Groq reply was missing the summary or recommendation.")
        # The set of sensors that must each receive an explanation.
        wanted = {f["sensor"] for f in ctx.factors}
        # The explanations accepted so far, keyed by sensor.
        explanations: dict[str, str] = {}
        # Go through the factor explanations in the reply (an empty list when the key is missing).
        for item in data.get("factors") or []:
            # Only sensors we asked about are accepted; anything invented is ignored.
            if isinstance(item, dict) and item.get("sensor") in wanted:
                # Clean this explanation's text.
                text = self._clean(item.get("explanation"), _MAX["explanation"])
                # Keep it only when something is left after cleaning.
                if text:
                    # Store the explanation under its sensor.
                    explanations[item["sensor"]] = text
        # Any sensor left without an explanation makes the whole reply unusable.
        missing = wanted - explanations.keys()
        # Refuse the reply when some sensors were not explained.
        if missing:
            # Name the sensors that are missing.
            raise NarrationError(f"Groq reply did not explain: {sorted(missing)}")
        # The recommendation always begins with the fixed headline from the action tier.
        return Narrative(
            summary=summary,
            recommendation=f"{deterministic_headline(ctx.risk)} {detail}",
            factor_explanations=explanations,
            source=LANGUAGE_MODEL_SOURCE,
        )
