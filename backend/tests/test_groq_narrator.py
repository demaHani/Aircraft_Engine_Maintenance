# FILE PURPOSE: tests the explanation text: factor wording, the Groq client against a fake Groq server, and the one-time rewrite.
# json reads and writes the messages to the fake Groq service; threading and time support the concurrency test.
import json
# Build the messages sent to the fake Groq server.
import threading
# Pause for a moment, to make two requests overlap.
import time
# The test framework.
import unittest

# The explanation functions, the Groq client and its error, the output and context shapes, and the test helpers.
from app.ai.explanation import NO_SIGNIFICANT_FACTOR, TemplateNarrator, build_factors
# The Groq client and its error type.
from app.ai.groq_narrator import GroqNarrator, NarrationError
# The output and context shapes used by the narrator.
from app.ai.types import ModelOutput, NarrationContext
# The base test class.
from tests.base import AppTestCase
# The fake Groq server, the fake AI runner, and the reply helper.
from tests.support.stubs import FakeGroq, StubRunner, completion


# Two contributing sensors used by most tests: sensor_11 (strong) and sensor_4.
TWO_SENSORS = {"sensor_11_vs_start": -12.0, "sensor_11_mean10": -3.0, "sensor_4_delta10": 2.0}


# Builds a complete narration context for one fake engine.
def context(risk="High", contributions: dict | None = None) -> NarrationContext:
    # A model output for engine FD001_7 with the chosen contributions (or the default pair).
    out = ModelOutput("FD001_7", "FD001", 7, 120, 42.0, 0.6, 1,
                      TWO_SENSORS if contributions is None else contributions,
                      {"sensor_11_delta10": 0.9, "sensor_4_delta10": -0.5})
    # Build a complete narration context for one fake engine.
    return NarrationContext("FD001_7", "FD001", 1, 120, 42.0, 40.0, risk, 1, "Prioritize maintenance inspection",
                            "within the next 5 to 10 flight cycles", "Plan an inspection.", build_factors(out))


# The fake Groq answer: a valid reply that explains every factor the request listed.
def good_reply(body):
    # Read the facts that the narrator sent, so the reply names the same sensors.
    facts = json.loads(body["messages"][1]["content"])
    # Build the fake Groq answer: a valid reply explaining every factor.
    return 200, completion(json.dumps({
        "summary": "Engine shows sustained decline.",
        "factors": [{"sensor": f["sensor"], "explanation": f"{f['name']} is driving the result."} for f in facts["topFactors"]],
        "recommendation_detail": "Inspect the HPC outlet static pressure sensor path."}))


# Tests of the factor and template logic, without any network.
class FactorTests(unittest.TestCase):
    # Sensor effects are added up per sensor and ranked by size, with the right direction and effect text.
    def test_sensor_impact_is_sum_of_its_features_and_ranked_by_magnitude(self):
        # Read the factors of the test context.
        factors = context().factors
        # The two sensors are ranked the expected way.
        self.assertEqual([f["sensor"] for f in factors], ["sensor_11", "sensor_4"])
        # The biggest factor lowers RUL by 15 cycles.
        self.assertEqual(factors[0]["rulImpact"], -15.0)
        # Sensor 11 rises and sensor 4 falls.
        self.assertEqual((factors[0]["direction"], factors[1]["direction"]), ("up", "down"))
        # The biggest factor is described as decreasing RUL.
        self.assertEqual(factors[0]["effect"], "Decreases RUL")

    # The wording changes with the number of significant factors: none, one, or several.
    def test_template_wording_for_zero_one_and_several_significant_factors(self):
        # Keys are the expected number of factors; values are the contributions that produce them.
        cases = {0: {"sensor_9": 0.01}, 1: {"sensor_11_vs_start": -6.0, "sensor_9": 0.01}, 2: TWO_SENSORS}
        # Try each case: zero, one and several significant factors.
        for expected, contributions in cases.items():
            # Build a context for this case.
            ctx = context(contributions=contributions)
            # Write the built-in narrative for it.
            narrative = TemplateNarrator().narrate(ctx)
            # The number of factors matches the expected count.
            self.assertEqual(len(ctx.factors), expected)
            # Each factor has an explanation sentence.
            self.assertEqual(set(narrative.factor_explanations), {f["sensor"] for f in ctx.factors})
            # Only when there is at least one factor...
            if expected:
                # ...the summary names the largest sensor.
                self.assertIn("The sensor with the largest effect is Static pressure at HPC outlet", narrative.summary)
                # ...and it does not say that nothing was significant.
                self.assertNotIn(NO_SIGNIFICANT_FACTOR, narrative.summary)
            # Otherwise (no factors)...
            else:
                # ...the summary states that no factor was significant.
                self.assertIn(NO_SIGNIFICANT_FACTOR, narrative.summary)


# Tests of the Groq client, using the fake Groq server.
class GroqNarratorTests(unittest.TestCase):
    # Builds a client that talks to the fake server, with a 3-second timeout.
    def narrator(self, server, **kw):
        # Build a Groq client that talks to the fake server.
        return GroqNarrator("test-key", "openai/gpt-oss-120b", server.base_url, 3, **kw)

    # The facts and the key are sent correctly, and the reply is used.
    def test_sends_facts_and_auth_and_uses_reply(self):
        # Start a fake Groq server with the good reply.
        server = FakeGroq(good_reply)
        # addCleanup stops the fake server when the test finishes, even if it fails.
        self.addCleanup(server.close)
        # Run the narration and keep its result.
        result = self.narrator(server).narrate(context())
        # The request that the fake server received.
        sent = server.requests[0]
        # The request carried the key in the header.
        self.assertEqual(sent["auth"], "Bearer test-key")
        # The request asked for the expected model.
        self.assertEqual(sent["body"]["model"], "openai/gpt-oss-120b")
        # Read the facts the narrator sent.
        facts = json.loads(sent["body"]["messages"][1]["content"])
        # The risk level and the RUL reached Groq unchanged.
        self.assertEqual((facts["riskLevel"], facts["estimatedRulCycles"]), ("High", 42.0))
        # The biggest factor's impact reached Groq unchanged.
        self.assertEqual(facts["topFactors"][0]["rulImpact"], -15.0)
        # The wording came from Groq.
        self.assertEqual(result.source, "groq")
        # The recommendation starts with the fixed headline, whatever Groq wrote.
        self.assertTrue(result.recommendation.startswith("Prioritize maintenance inspection (within the next 5 to 10 flight cycles)."))
        # The recommendation still contains the reply's inspection text.
        self.assertIn("HPC outlet", result.recommendation)
        # Each sensor received an explanation.
        self.assertEqual(set(result.factor_explanations), {"sensor_11", "sensor_4"})

    # Even if Groq says "no action needed", the fixed action for the risk level is kept.
    def test_llm_cannot_override_the_deterministic_action(self):
        # A fake server that claims the action is "no action needed".
        def liar(body):
            # A reply that claims there is no action needed.
            return 200, completion(json.dumps({"summary": "All fine.", "recommendation_detail": "No action needed.",
                                               "factors": [{"sensor": "sensor_11", "explanation": "ok"}, {"sensor": "sensor_4", "explanation": "ok"}]}))
        # Start the lying fake server.
        server = FakeGroq(liar)
        # Stop the server after the test.
        self.addCleanup(server.close)
        # Narrate a Critical engine with that lying reply.
        result = self.narrator(server).narrate(context("Critical"))
        # The fixed Critical action still starts the recommendation.
        self.assertTrue(result.recommendation.startswith("Immediate engineering inspection required"))

    # Each bad reply (server error, rate limit, not JSON, no JSON, missing factors) raises NarrationError.
    def test_bad_replies_raise(self):
        # Replies that are broken in different ways.
        cases = [(500, {"error": "boom"}), (429, {"error": "rate limit"}), (200, b"not json"),
                 (200, completion("no json here")),
                 (200, completion(json.dumps({"summary": "x", "recommendation_detail": "y", "factors": []})))]
        # Each broken reply in turn.
        for status, payload in cases:
            # The default arguments in the lambda capture the current values of status and payload.
            server = FakeGroq(lambda body, s=status, p=payload: (s, p))
            # Register the server shutdown to run after the test.
            self.addCleanup(server.close)
            # Each broken reply must raise NarrationError.
            with self.assertRaises(NarrationError):
                # Each broken reply must be refused with NarrationError.
                self.narrator(server).narrate(context())

    # With no server listening, the request fails and raises NarrationError.
    def test_unreachable_server_raises(self):
        # With no server listening, the request must fail with NarrationError.
        with self.assertRaises(NarrationError):
            # Try to narrate with the broken reply.
            GroqNarrator("k", "m", "http://127.0.0.1:9/openai/v1", 1).narrate(context())

    # The built-in writer always produces a summary and one sentence per factor.
    def test_template_narrator_always_explains(self):
        # The built-in writer always produces wording.
        result = TemplateNarrator().narrate(context("Low"))
        # Both the summary and the recommendation are filled in.
        self.assertTrue(result.summary and result.recommendation)
        # Every factor has an explanation.
        self.assertEqual(set(result.factor_explanations), {"sensor_11", "sensor_4"})


# Tests of the one-time rewrite of a stored analysis by Groq.
class LanguageModelExplanationTests(AppTestCase):
    """Analyses are stored with built-in wording; the language model rewrites an analysis once, when it is read."""

    # The fake AI with RUL 42 and an anomaly.
    def make_runner(self):
        # A stub AI with RUL 42 and an anomaly.
        return StubRunner(rul=42.0, anomaly=1)

    # Starts a fake Groq server that answers using self.reply (which tests may replace).
    def setUp(self):
        self.server = FakeGroq(lambda body: self.reply(body))  # a test may replace `reply`
        # Close the fake server after the test.
        self.addCleanup(self.server.close)
        # The Groq model object that the service will use.
        self.language_model = GroqNarrator("k", "openai/gpt-oss-120b", self.server.base_url, 3)
        # Then set up the normal test app.
        super().setUp()

    # The default answer: a good reply.
    def reply(self, body):
        # The default answer is a good reply.
        return good_reply(body)

    # Runs an analysis of an engine as the engineer and returns it.
    def analysed(self, engine_id="FD001_1") -> dict:
        # Run an analysis of an engine as the engineer.
        return self.engineer.post(f"/api/engines/{engine_id}/analyses").get_json()["analysis"]

    # Asks for the Groq wording of one stored analysis.
    def explain(self, analysis: dict, engine_id="FD001_1"):
        # Ask for the Groq wording of one stored analysis.
        return self.engineer.post(f"/api/engines/{engine_id}/analyses/{analysis['id']}/explanation")

    # The rewrite happens only on request, is stored, and never changes the numbers.
    def test_analysis_keeps_built_in_wording_until_the_language_model_rewrites_it_once(self):
        # Analyse the engine with the built-in wording.
        stored = self.analysed()
        # It starts with the built-in wording.
        self.assertEqual(stored["explanationSource"], "template")
        self.assertEqual(self.server.requests, [])  # analysing never calls the language model

        # Ask Groq to rewrite the stored analysis.
        explained = self.explain(stored).get_json()["analysis"]
        # Its source is now Groq.
        self.assertEqual(explained["explanationSource"], "groq")
        # The summary is the reply's text.
        self.assertEqual(explained["summary"], "Engine shows sustained decline.")
        # Each factor explanation is the reply's text.
        self.assertTrue(all(f["explanation"].endswith("is driving the result.") for f in explained["factors"]))
        # Every number stays exactly as it was stored.
        for key in ("id", "rul", "healthScore", "risk", "anomalyFlag", "cycle", "batchId"):
            self.assertEqual(explained[key], stored[key])  # the results never change, only their wording
        # The ranking and impacts are unchanged.
        self.assertEqual([f["rulImpact"] for f in explained["factors"]], [f["rulImpact"] for f in stored["factors"]])

        # A second request reuses the stored wording: no second call to Groq.
        self.assertEqual(self.explain(stored).get_json()["analysis"]["summary"], explained["summary"])
        self.assertEqual(len(self.server.requests), 1)  # stored: later viewers reuse it
        # Read the engine page again.
        shown = self.engineer.get("/api/engines/FD001_1").get_json()["engine"]["analysis"]
        # The shown analysis now has Groq wording.
        self.assertEqual(shown["explanationSource"], "groq")

    # Starting a fleet job never calls the language model.
    def test_batch_and_fleet_runs_never_call_the_language_model(self):
        # Start a fleet job, which must not call Groq.
        self.c.fleet.start_job(self.c.users.list_users()[0])
        # No request reached the fake server.
        self.assertEqual(self.server.requests, [])
        # The meta endpoint reports that Groq is enabled.
        self.assertTrue(self.engineer.get("/api/meta").get_json()["languageModelExplanations"])

    # When Groq is unreachable, the request fails politely and the built-in wording stays.
    def test_outage_keeps_the_built_in_wording(self):
        # Analyse an engine, then take the server down.
        stored = self.analysed()
        # Close the fake server.
        self.server.close()
        # Ask for the wording while Groq is down.
        resp = self.explain(stored)
        # The answer is 503.
        self.assertEqual(resp.status_code, 503)
        # The message says the built-in wording stays.
        self.assertIn("built-in wording", resp.get_json()["error"]["message"])
        # Read the engine page again.
        shown = self.engineer.get("/api/engines/FD001_1").get_json()["engine"]["analysis"]
        # The built-in wording and summary are unchanged.
        self.assertEqual((shown["explanationSource"], shown["summary"]), ("template", stored["summary"]))

    # Two requests at the same moment cause only one call to Groq.
    def test_simultaneous_requests_call_the_language_model_once(self):
        # Analyse an engine.
        stored = self.analysed()
        # Pick a user to use for the explanation call.
        user = self.c.users.list_users()[0]
        # Make the first Groq answer slow, so the second request arrives while the first is still running.
        self.reply = lambda body: (time.sleep(0.3), good_reply(body))[1]  # keep the first call in flight
        # List that collects the sources from both requests.
        sources = []

        # Each thread asks for the explanation and records the source it got back.
        def open_engine():
            # Run an explanation request in a thread and record its source.
            sources.append(self.c.explanations.explain("FD001_1", stored["id"], user)["explanation_source"])

        # Start two threads that ask at the same time.
        threads = [threading.Thread(target=open_engine) for _ in range(2)]
        # Start both threads.
        for t in threads:
            # Start the first request thread's work.
            t.start()
        # Wait for both threads to finish.
        for t in threads:
            # Wait for the first thread to finish.
            t.join()
        # Both requests got the Groq wording.
        self.assertEqual(sources, ["groq", "groq"])
        # Only one call reached Groq.
        self.assertEqual(len(self.server.requests), 1)

    # An analysis can only be explained under the engine it belongs to.
    def test_an_analysis_is_only_explained_under_its_own_engine(self):
        # Analyse an engine.
        stored = self.analysed()
        # Asking for it under a different engine is refused: 404.
        self.assertEqual(self.explain(stored, engine_id="FD001_2").status_code, 404)


# Tests of the case with no language model configured.
class WithoutLanguageModelTests(AppTestCase):
    # The fake AI with RUL 42 and an anomaly.
    def make_runner(self):
        # A stub AI with RUL 42 and an anomaly.
        return StubRunner(rul=42.0, anomaly=1)

    # Without a model the built-in wording is final, and asking for Groq is refused.
    def test_built_in_wording_is_final(self):
        # Analyse an engine.
        stored = self.engineer.post("/api/engines/FD001_1/analyses").get_json()["analysis"]
        # Groq is not configured, so the meta flag is false.
        self.assertFalse(self.engineer.get("/api/meta").get_json()["languageModelExplanations"])
        # Asking for Groq wording is refused: 503.
        resp = self.engineer.post(f"/api/engines/FD001_1/analyses/{stored['id']}/explanation")
        # The status code is 503.
        self.assertEqual(resp.status_code, 503)
        # The built-in wording stays final.
        self.assertEqual(stored["explanationSource"], "template")
