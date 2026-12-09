# FILE PURPOSE: makes the tests folder a package, and turns off log output so test results stay readable.
# `logging` writes the messages of the running program; here we only configure it.
import logging

# Tests assert behaviour, not log lines: keep the output readable (the app configures logging only if unset).
# CRITICAL is the highest level, so almost nothing is printed while the tests run.
logging.basicConfig(level=logging.CRITICAL)
