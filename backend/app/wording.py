# Small helpers that write numbers into sentences. Every message the backend composes uses them (assessment wording,
# alerts, batch and fleet summaries, sign-in lockouts, PDF reports), so "1 cycle" and "3 cycles" read right everywhere,
# and a whole number is rounded the same way as on screen.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `math.floor` rounds down; adding a half first gives the nearest whole number with halves rounded up.
import math


# The nearest whole number with a half rounded up (82.5 -> 83), exactly as the browser's Math.round shows numbers, so a
# PDF report, an alert and the page always show the same whole number. Python's own round() would give 82 (it rounds a
# half to the even neighbour).
def whole(value: float) -> int:
    """The nearest whole number, a half rounded up (towards the larger number, like JavaScript's Math.round)."""
    # Add a half, then drop everything after the decimal point by rounding down.
    return math.floor(value + 0.5)


# "1 engine", "3 engines", "19.6 cycles": the number as written, followed by the noun in the form that number takes.
def plural(count: int | str, singular: str, plural_form: str | None = None) -> str:
    """Only a number written exactly "1" takes the singular. Pass the plural when it is not the singular plus "s"
    (analysis -> analyses)."""
    # str(count) is how the number appears in the sentence: 1 and "1" take the singular; 0, 2, "1.5" and "19.6" do not.
    return f"{count} {singular if str(count) == '1' else plural_form or singular + 's'}"


# Flight cycles in a sentence that gives an estimate: "about 42 cycles", "about 1 cycle", "less than 1 cycle".
def about_cycles(value: float, noun: str = "cycle") -> str:
    """A rounded number of cycles without its sign (the sentence's verb says whether it adds or removes life)."""
    # The size of the number in whole cycles: abs() drops the sign, whole() goes to the nearest whole cycle.
    cycles = whole(abs(value))
    # "About 0 cycles" would read as nothing at all, so an amount below half a cycle is called less than one cycle.
    return f"less than 1 {noun}" if cycles == 0 else f"about {plural(cycles, noun)}"
