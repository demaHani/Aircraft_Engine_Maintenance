# FILE PURPOSE: fake components for tests: a controllable fake AI runner, and a local fake of the Groq web service.
# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `json` reads and writes the fake service's messages.
import json
# `threading` runs the fake web server in its own thread.
import threading
# The standard library's small web server, used for the fake Groq service.
from http.server import BaseHTTPRequestHandler, HTTPServer

# pandas, used for the readings table the fake AI receives.
import pandas as pd

# The result shape the AI produces; the engine-id builder; and the error the real AI raises.
from app.ai.types import ModelOutput
# The engine-id builder and the error the real AI raises.
from app.domain.engines import engine_id
# The error type the real AI raises on failure.
from app.errors import AnalysisUnavailable


# A fake AI runner. It returns the RUL and anomaly values the test chooses, without loading any model.
class StubRunner:
    """Returns a fixed RUL/anomaly for every engine, so alert and risk rules can be driven exactly.

    `fail` makes the whole AI engine unavailable; `fail_engines` makes any model call that includes one of those
    engines fail, like a real model run hitting one engine's bad data.
    """
    # The version name stored with the analyses made by this fake.
    version = "stub"

    # Remembers the chosen values; every argument has a sensible default.
    def __init__(self, rul: float = 100.0, anomaly: int = 0, fail: bool = False, contributions: dict | None = None,
                 fail_engines: set[str] | None = None):
        # The predicted remaining life, the anomaly flag, and whether the whole AI fails.
        self.rul, self.anomaly, self.fail = rul, anomaly, fail
        # `or set()` gives an empty set when nothing is given.
        self.fail_engines = fail_engines or set()
        # The SHAP-like contributions: a default set is used unless the test gives its own.
        # `is not None` keeps an empty dictionary when the test passes one.
        self.contributions = contributions if contributions is not None else {
            "sensor_11_vs_start": -9.0, "sensor_11_delta10": 1.0, "sensor_4_mean10": -4.0, "sensor_9": 0.01}
        # The engines of every model call, in order.
        self.calls: list[list[str]] = []
        # The readings each call received.
        self.inputs: list[pd.DataFrame] = []

    # The fake is ready unless the test made it fail.
    def is_ready(self) -> bool:
        # Ready when it is not set to fail.
        return not self.fail

    # Produces one fake output per engine in the readings it receives.
    def run(self, readings: pd.DataFrame) -> list[ModelOutput]:
        # Build the engine id of every row, for example "FD001_1".
        ids = [engine_id(s, u) for s, u in zip(readings["subset"], readings["unit"], strict=True)]
        # The distinct engines in order (dict.fromkeys removes duplicates and keeps the order).
        engines = list(dict.fromkeys(ids))
        # Record the call, so tests can check which engines were analysed.
        self.calls.append(engines)
        # Record the readings the call received.
        self.inputs.append(readings)
        # Simulate a whole-model failure.
        if self.fail:
            # Simulate the whole AI engine being down.
            raise AnalysisUnavailable("Stub AI engine is down.")
        # Simulate a failure caused by one engine's data (the test chooses which engines).
        if self.fail_engines & set(engines):
            # Simulate one engine's data being rejected by the model.
            raise AnalysisUnavailable("Stub model rejected this engine's data.")
        # The list of outputs, one per engine.
        out = []
        # Group the rows by engine, and take each engine's latest cycle.
        for eid, part in readings.assign(engine_id=ids).groupby("engine_id", sort=False):
            # The row with the largest cycle number.
            last = part.sort_values("cycle").iloc[-1]
            # Build this engine's fake output with the chosen values.
            out.append(ModelOutput(
                engine_id=str(eid), subset=str(last["subset"]), unit=int(last["unit"]), cycle=int(last["cycle"]),
                predicted_rul=self.rul, anomaly_score=0.5, anomaly_flag=self.anomaly,
                contributions=dict(self.contributions),
                features={"sensor_11_delta10": 0.8, "sensor_4_delta10": -0.6}))
        # Return one output per engine.
        return out

    # All engines any call has analysed, used by tests to check what was analysed.
    def analysed_engines(self) -> set[str]:
        # Collect the engine ids from every call into one set.
        return {e for call in self.calls for e in call}


# A fake of the Groq web service. It runs on this PC and answers with whatever `handler` returns.
class FakeGroq:
    """Local HTTP server that imitates Groq's chat-completions endpoint."""

    # `handler` receives the request body and returns (status, reply).
    def __init__(self, handler):
        # Every request received is stored here, for the tests to inspect.
        self.requests: list[dict] = []
        # Keep a reference to this object, so the handler class below can reach the list.
        outer = self

        # A request handler class; each incoming request is handled by an instance of it.
        class Handler(BaseHTTPRequestHandler):
            # Called for every POST request.
            def do_POST(self):
                # Read the JSON body; its length is given in the Content-Length header.
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                # Store the body and the Authorization header for later checks.
                outer.requests.append({"body": body, "auth": self.headers.get("Authorization")})
                # Ask the test's handler what to answer.
                status, payload = handler(body)
                # Bytes are sent as they are; anything else is converted to JSON text.
                raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
                # Send the status line.
                self.send_response(status)
                # Declare the body as JSON.
                self.send_header("Content-Type", "application/json")
                # Declare the body length.
                self.send_header("Content-Length", str(len(raw)))
                # End the headers.
                self.end_headers()
                # Send the body.
                self.wfile.write(raw)

            # Overrides the default logging so nothing is printed.
            def log_message(self, *args):
                # Ignore the error body of a failed reply; nothing else to do.
                pass

        # Port 0 asks the system for any free port; the chosen port is read from the server.
        self._server = HTTPServer(("127.0.0.1", 0), Handler)
        # The web address tests give to the Groq client.
        self.base_url = f"http://127.0.0.1:{self._server.server_port}/openai/v1"
        # Serve requests in a background thread (daemon, so it never keeps the test run alive).
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    # Stops the server and frees its port.
    def close(self):
        # Stop the serving loop.
        self._server.shutdown()
        # Release the port.
        self._server.server_close()


# Builds the reply shape Groq uses: a choice whose message holds the text.
def completion(content: str) -> dict:
    # Wrap the text in the same structure the Groq service returns.
    return {"choices": [{"message": {"role": "assistant", "content": content}}]}
