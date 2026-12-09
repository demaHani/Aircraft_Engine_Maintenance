# Checks an uploaded sensor CSV file completely before anything is stored, and produces the downloadable blank template.
# This file is the gate between a user's file and the database: a file with any problem is rejected as a whole. It is
# also the only place where a file's engineering column names (altitude, Mach, TRA, T2 ... W32) become the internal keys
# the database and the AI use (setting_1..3, sensor_1..21); domain/sensors.py explains both naming layers.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `csv` reads comma-separated text correctly, including quoted values.
import csv
# `defaultdict` is a dictionary that makes an empty list for a new key automatically.
from collections import defaultdict
# `dataclass` writes the constructor and comparison methods for the small record classes below.
from dataclasses import dataclass
# `PurePath` lets us read a file name's extension without touching the disk.
from pathlib import PurePath
# `Iterable` is the type hint for "anything that can be looped over".
from typing import Iterable

# `numpy` (imported as np) provides fast number functions such as isfinite and floor.
import numpy as np
# `pandas` (imported as pd) provides the DataFrame table used for validation.
import pandas as pd

# The supported fleet groups, and the function that builds an engine id such as "FD001_7".
from ..domain.engines import SUPPORTED_SUBSETS, engine_id
# The column names on both sides of the gate, the translation between them, and the column descriptions.
from ..domain.sensors import (FILE_COLUMNS, FILE_MEASUREMENT_COLUMNS, FILE_NAME_BY_KEY, FILE_TO_KEY, OPERATING_SETTINGS,
                              SENSOR_DATA_COLUMNS, SENSORS, Measurement)

# A message lists at most this many example row numbers.
MAX_LISTED_ROWS = 10   # a message names at most 10 example rows ("... and 340 more")
# A file produces at most this many separate messages; the rest are summarised in one line.
MAX_ISSUES = 50        # at most 50 messages per file; the rest are summarised in one line
# The supported subsets as one readable text, for example "FD001, FD002, FD003, FD004".
_SUBSETS = ", ".join(SUPPORTED_SUBSETS)
# The required column names in lower case, for comparing with the lower-cased names in a file.
_FILE_COLUMNS_LOWER = {name.lower() for name in FILE_COLUMNS}


# One problem found in the file. frozen=True: it cannot be changed after it is made.
@dataclass(frozen=True)
class Issue:
    """One problem found in a file: a machine code, a readable message, the column and example row numbers."""
    code: str                     # a short machine code such as "non_numeric"
    message: str                  # the readable sentence shown to the user
    column: str | None = None     # the column concerned, or None
    rows: tuple[int, ...] = ()    # up to MAX_LISTED_ROWS example row numbers
    count: int = 0                # how many rows have this problem in total

    # Converts the issue to a dictionary, so it can be stored as JSON on the batch.
    def to_dict(self) -> dict:
        # `list(self.rows)` turns the tuple into a list, which JSON understands.
        return {"code": self.code, "message": self.message, "column": self.column, "rows": list(self.rows),
                "count": self.count}


# The error raised when a file cannot be imported. It carries the list of issues.
class InvalidSensorFile(Exception):
    """The upload cannot be imported. Nothing from it may be stored."""

    # Stores the issues; the message of the exception is the first issue's text.
    def __init__(self, issues: list[Issue], total_rows: int = 0, valid_rows: int = 0):
        # Pass the first issue's message to the standard Exception class.
        super().__init__(issues[0].message)
        # Keep the list and the row counts for the batch record.
        self.issues, self.total_rows, self.valid_rows = issues, total_rows, valid_rows


# The result of a successful validation: a typed table and some facts about the file.
@dataclass(frozen=True)
class SensorTable:
    """A fully validated upload: one row per observation (engine_id, subset, unit, cycle, measurements, row)."""
    frame: pd.DataFrame           # the validated rows as a DataFrame
    total_rows: int               # how many data rows the file had
    ignored_columns: tuple[str, ...]  # extra columns that were skipped

    # @property: the list of distinct engine ids in the file, sorted.
    @property
    def engine_ids(self) -> list[str]:
        # frame["engine_id"].unique() gives each distinct value once; sorted() puts them in order.
        return sorted(self.frame["engine_id"].unique())


# Builds the downloadable template: comment lines (starting with #) that explain every column, then the header line.
def template_csv() -> str:
    """Header-only template with the accepted columns, in order, after comment lines explaining each column."""
    # The explanation lines written at the top of the template. They avoid commas, double quotes and non-ASCII
    # characters, so a spreadsheet that opens the file shows each one whole in the first cell, whatever it assumes.
    notes = [
        "AeroGuard sensor-data batch template (CSV UTF-8 - comma separated).",
        "One row per engine per operating cycle (one flight). Lines starting with # are comments and are ignored.",
        "Every value is required and must be a finite number. Blank cells / NaN / infinity are rejected.",
        "Column order does not matter. Extra columns (for example RUL and RUL_CAPPED) are ignored.",
        "",
        "ENGINE AND CYCLE",
        f"  subset = the engine's fleet group: {' / '.join(SUPPORTED_SUBSETS)} (the groups the AI models were trained on).",
        "  unit = engine number inside its subset (whole number > 0). subset FD001 + unit 7 = engine FD001_7.",
        "  cycle = operating cycle number (whole number > 0). Each engine/cycle pair may appear only once.",
        "",
        "OPERATING SETTINGS - the flight condition of the cycle. They are inputs to the engine - not sensor readings.",
        *_describe(OPERATING_SETTINGS),
        "  The AI compares each sensor only with readings from the same flight condition and knows the flight",
        "  conditions of the NASA data only - so give the settings in its units (altitude 35 = 35000 ft).",
        "",
        "SENSOR READINGS - the engine's measured response.",
        *_describe(SENSORS),
        "  Units: deg R = degrees Rankine. psia = pounds per square inch absolute. rpm = revolutions per minute.",
        "  pps = pounds per second. lbm/s = pounds of mass per second.",
    ]
    # Each note gets "# " in front (an empty note becomes a lone "#"); then the header line of column names; all joined
    # with newlines, plus a final newline.
    return "\n".join([*(f"# {note}".rstrip() for note in notes), ",".join(FILE_COLUMNS)]) + "\n"


# One template line per column, for example "  T24 = Total temperature at LPC outlet [deg R]".
def _describe(columns: Iterable[Measurement]) -> list[str]:
    # The unit goes in square brackets, with the degree sign written as "deg "; a pure number has no brackets.
    return [f"  {m.symbol} = {m.name}" + (f" [{m.unit.replace('°', 'deg ')}]" if m.unit else "") for m in columns]


# The main function: checks the whole file and returns a typed table, or raises InvalidSensorFile.
def parse_sensor_csv(filename: str, content: bytes, max_bytes: int) -> SensorTable:
    """Validate the whole file. Raises InvalidSensorFile listing every problem found; returns typed observations."""
    # Step 0: file-level checks, and decoding the bytes into text.
    text = _read_text(filename, content, max_bytes)
    # Keep each line with its real line number (1-based, like a spreadsheet), skipping comments and blank lines.
    # enumerate(..., start=1) numbers the lines from 1; _has_content filters out comments and empty lines.
    lines = [(number, line) for number, line in enumerate(text.splitlines(), start=1) if _has_content(line)]
    # Nothing left at all: the file was empty apart from comments.
    if not lines:
        # Refuse the file: there is no header and no data.
        raise _invalid("empty_file", "The file contains no header row and no data.")
    # The first remaining line is the header; check its columns.
    header = _header(lines[0][1])
    # Lower-case column names, so matching ignores capitals.
    columns = [name.lower() for name in header]
    # Every line after the header is data.
    body = lines[1:]
    # A header without any data rows is refused.
    if not body:
        # Refuse the file: nothing to import.
        raise _invalid("no_data", "The file has a header row but no data rows.")

    # The collector for problems; the checks add to it instead of stopping at the first error.
    problems = _Problems()
    # Where each required column sits in this file (files may order their columns differently).
    position = {name: columns.index(name.lower()) for name in FILE_COLUMNS}
    # Two lists filled in parallel: the cell values of each good line, and its line number.
    values, row_numbers = [], []
    # Step 1: split every line into values, keeping only the required columns, still as text.
    for number, line in body:
        # Try to split the line into fields using CSV rules (quoted commas stay inside one field).
        try:
            # Split the line into its fields using CSV rules.
            fields = next(csv.reader([line]))
        # The line is so broken that CSV rules cannot split it: record the problem and skip the line.
        except csv.Error:
            # Note the bad row number under the "malformed" problem.
            problems.add("malformed", None, [number])
            # Go on to the next line.
            continue
        # The number of values must equal the number of header columns, otherwise the line is misaligned.
        if len(fields) != len(columns):
            # Note the misaligned row and skip it.
            problems.add("wrong_field_count", None, [number])
            # Skip this line: its problem has already been recorded.
            continue
        # Keep only the required columns in FILE_COLUMNS order, removing spaces around each value.
        values.append([fields[position[name]].strip() for name in FILE_COLUMNS])
        # Remember this line's number, in the same position as its values.
        row_numbers.append(number)

    # Build the table of text values; dtype=object keeps every cell as text for now.
    raw = pd.DataFrame(values, columns=list(FILE_COLUMNS), dtype=object)
    # Add the line number of each row as an extra column, for the error messages.
    raw["row"] = row_numbers
    # Step 2: convert text to numbers column by column, recording every invalid cell.
    frame, identified = _typed(raw, problems)
    # Step 3: the same engine and cycle must not appear twice in one file.
    # Only rows whose engine id is valid are checked here (`frame[identified]` keeps those rows).
    _find_duplicates(frame[identified], problems)
    # Step 4: any problem at all rejects the whole file.
    if problems:
        # The valid row count is the total minus every row that had a problem.
        raise InvalidSensorFile(problems.issues(), total_rows=len(body),
                                valid_rows=len(body) - len(problems.bad_rows()))
    # Extra columns that were in the file but are not needed (for example RUL), reported to the user.
    ignored = tuple(name for name in header if name and name.lower() not in _FILE_COLUMNS_LOWER)
    # Return the typed table with only the wanted columns, in a fixed order, plus the facts about the file.
    # Rename every measurement column from its file name to its internal key (altitude -> setting_1, T24 -> sensor_2):
    # from here on, the database and the AI only ever see the internal keys.
    return SensorTable(frame.rename(columns=FILE_TO_KEY)[["engine_id", *SENSOR_DATA_COLUMNS, "row"]], len(body), ignored)


# ---------------------------------------------------------------------------------------------- file and header
# Builds an error object for a whole-file problem (one issue, no row details).
def _invalid(code: str, message: str) -> InvalidSensorFile:
    # Wrap a single Issue in an InvalidSensorFile, ready to be raised with `raise _invalid(...)`.
    return InvalidSensorFile([Issue(code, message)])


# Checks the file name and the bytes, and returns the text.
def _read_text(filename: str, content: bytes, max_bytes: int) -> str:
    # The extension must be .csv (compared in lower case, so "DATA.CSV" also works).
    if PurePath(filename).suffix.lower() != ".csv":
        # Refuse anything that is not a CSV file.
        raise _invalid("not_csv", "Only .csv files are accepted. Export the data as CSV (comma-separated values).")
    # An empty upload has no content to check.
    if not content:
        # Refuse the empty file.
        raise _invalid("empty_file", "The file is empty.")
    # Refuse files larger than the limit; `/ 1048576` converts bytes to megabytes (1024 * 1024 bytes).
    if len(content) > max_bytes:
        # Report the size and the limit.
        raise _invalid("too_large", f"The file is {len(content) / 1048576:.1f} MB; the upload limit is "
                                    f"{max_bytes // 1048576} MB.")
    # Zero bytes never occur in text files, but they do occur in .xlsx and other binary files.
    # `b"\x00"` is the byte with value zero; `in` checks whether it appears anywhere in the bytes.
    if b"\x00" in content:
        # Refuse binary content such as a spreadsheet.
        raise _invalid("not_csv", "The file is not plain text (it may be a spreadsheet). Export it as CSV and upload it "
                                  "again.")
    # Try to turn the bytes into text using UTF-8 encoding.
    try:
        # "-sig" also accepts the invisible marker that Excel puts at the start of a file.
        return content.decode("utf-8-sig")  # "-sig" also accepts the invisible marker Excel puts at the start
    # The bytes are not valid UTF-8 text (for example Windows-1252 from an old Excel export).
    except UnicodeDecodeError:
        # `from None` hides the technical error, so the user sees only the friendly message.
        raise _invalid("encoding", "The file could not be read as UTF-8 text. Save it as 'CSV UTF-8' and upload it "
                                   "again.") from None


# Decides whether a line matters: it must have some text, and it must not be a comment (a line starting with #).
def _has_content(line: str) -> bool:
    # Remove spaces around the line.
    stripped = line.strip()
    # `stripped.strip(",")` removes commas too, so a line of only commas counts as empty.
    # The result is True when there is text left and the line is not a comment.
    return bool(stripped.strip(",").strip()) and not stripped.startswith("#")


# Reads the header line and checks that every required column appears exactly once.
def _header(line: str) -> list[str]:
    """The column names as written in the file (trimmed), once the required ones are known to be present."""
    # Split the header into names, removing the spaces around each one.
    try:
        # Split the header row into column names, removing the spaces around each name.
        header = [name.strip() for name in next(csv.reader([line]))]
    # The header itself could not be read as CSV.
    except csv.Error:
        # Refuse the file with a readable message.
        raise _invalid("malformed_header", "The header row could not be read as CSV.") from None
    # A single column that contains semicolons means the file uses ; as separator, which is not accepted.
    if len(header) == 1 and ";" in header[0]:
        # Refuse the file and explain the separator.
        raise _invalid("wrong_delimiter", "The file appears to use semicolons. AeroGuard expects commas between "
                                          "values (CSV UTF-8, comma separated).")
    # Lower-case versions of the names, for comparison.
    names = [name.lower() for name in header]
    # A column still written with NASA's generic name (setting_1 instead of altitude, sensor_12 instead of phi) gets one
    # message naming the correct column, unless the file also has the correct column (then the generic one is extra).
    wrong = {name: FILE_NAME_BY_KEY[name] for name in names
             if name in FILE_NAME_BY_KEY and FILE_NAME_BY_KEY[name].lower() not in names}
    # The header problems found, filled in below.
    issues = []
    # Every wrong name is reported in one message.
    if wrong:
        # The message pairs each written name with the correct one.
        issues.append(Issue("wrong_column_names", "Wrong column names: "
                            + ", ".join(f"{written} should be {correct}" for written, correct in wrong.items())
                            + ". Use the column names of the template."))
    # Columns already covered by a wrong name are not reported again as missing.
    covered = set(wrong.values())
    # A required column that appears more than once is a problem (its count is more than 1).
    issues += [Issue("duplicate_column", f"Column {name} appears more than once.", column=name)
              for name in FILE_COLUMNS if names.count(name.lower()) > 1]
    # A required column that is missing altogether is a problem; `+=` adds these to the same list.
    issues += [Issue("missing_column", f"{name} is missing from the uploaded file.", column=name)
               for name in FILE_COLUMNS if name.lower() not in names and name not in covered]
    # Any header problem stops the import at once, because the data cannot be read without the right columns.
    if issues:
        # Refuse the file, listing every header problem.
        raise InvalidSensorFile(issues)
    # Return the names as the user wrote them (used later to find extra columns).
    return header


# ---------------------------------------------------------------------------------------------- values
# Converts a column that must hold whole numbers of 1 or more. Returns the numbers and a mask of the bad cells.
def _whole_numbers(text: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Parse a column that must hold whole numbers >= 1. Returns (the numbers, a mask of the invalid cells)."""
    # Convert each text cell to a number; cells that are not numbers become NaN.
    number = pd.to_numeric(text, errors="coerce")
    # A cell is valid when: it is a number, it is finite, it is at least 1, and it equals its own floor (no decimals).
    valid = number.notna() & np.isfinite(number) & (number >= 1) & (number == np.floor(number))
    # Keep the valid numbers and replace the invalid ones with 0; convert the column to 64-bit whole numbers.
    # Also return `~valid`: True for every invalid cell (~ means "not").
    return number.where(valid, 0).astype(np.int64), ~valid


# Converts every column to numbers, recording each invalid cell as a problem. Also builds the engine ids.
def _typed(raw: pd.DataFrame, problems: "_Problems") -> tuple[pd.DataFrame, pd.Series]:
    """Convert the text columns, reporting every invalid cell. Returns the frame and the rows with a valid
    engine identity and cycle."""
    # The line numbers of the rows, used in every message.
    rows = raw["row"]
    # Upper-case subset names, so "fd001" is accepted as "FD001".
    subset = raw["subset"].str.upper()
    # A row has no identity when its subset or its unit is empty.
    no_identity = (subset == "") | (raw["unit"] == "")
    # Record every row that has no identity.
    problems.add("missing_identity", None, rows[no_identity])
    # A subset that is not one of the four supported names (and is not empty) is unknown.
    unknown_subset = ~no_identity & ~subset.isin(SUPPORTED_SUBSETS)
    # Record every row with an unknown subset, under the "subset" column.
    problems.add("unsupported_subset", "subset", rows[unknown_subset])
    # Parse the unit column as whole numbers; `bad_unit &= ...` ignores the rows already reported as missing identity.
    unit, bad_unit = _whole_numbers(raw["unit"])
    # Remove the rows that already have a missing-identity problem from the bad-unit list.
    bad_unit &= ~no_identity
    # Record the rows whose unit is not a whole number.
    problems.add("invalid_unit", "unit", rows[bad_unit])
    # Parse the cycle column the same way.
    cycle, bad_cycle = _whole_numbers(raw["cycle"])
    # Record the rows whose cycle is not a whole number.
    problems.add("invalid_cycle", "cycle", rows[bad_cycle])

    # Start the typed table with the identity columns.
    frame = pd.DataFrame({"subset": subset, "unit": unit, "cycle": cycle, "row": rows})
    # Process each measurement column (3 settings and 21 sensors).
    for column in FILE_MEASUREMENT_COLUMNS:
        # The text values of this column.
        text = raw[column]
        # Convert to numbers; text that is not a number becomes NaN.
        number = pd.to_numeric(text, errors="coerce")
        # An empty cell.
        missing = text == ""
        # The text "nan" (in any letter case, with an optional sign) is an explicit NaN, reported separately.
        nan_text = text.str.lower().str.lstrip("+-") == "nan"
        # Not empty, not NaN text, and still not a number: a plain non-numeric value.
        non_numeric = number.isna() & ~missing & ~nan_text
        # A number that is infinity (the only non-finite value left after the checks above).
        not_finite = ~missing & ~non_numeric & ~np.isfinite(number)
        # Record each kind of bad cell for this column.
        problems.add("missing_value", column, rows[missing])
        # Non-numeric cells are recorded under this column.
        problems.add("non_numeric", column, rows[non_numeric])
        # Infinite cells are recorded under this column.
        problems.add("not_finite", column, rows[not_finite])
        # Store the numbers. Bad cells stay as NaN; the file is rejected anyway if there are any problems.
        frame[column] = number

    # The rows whose engine and cycle are both usable (needed for the duplicate check and the engine id).
    identified = ~(no_identity | unknown_subset | bad_unit | bad_cycle)
    # Build the engine id, for example "FD001_7", for each identified row; "" for the others.
    # zip(..., strict=True) pairs the three lists element by element, and fails if their lengths differ.
    frame["engine_id"] = [engine_id(s, u) if ok else "" for s, u, ok in zip(subset, unit, identified, strict=True)]
    # Return the typed table and the mask of identified rows.
    return frame, identified


# Finds every engine and cycle pair that appears on more than one row.
def _find_duplicates(frame: pd.DataFrame, problems: "_Problems") -> None:
    """Report every engine/cycle pair that occurs on more than one row (keep=False marks all copies)."""
    # duplicated(..., keep=False) marks EVERY copy of a repeated pair, not only the second one.
    repeated = frame[frame.duplicated(["engine_id", "cycle"], keep=False)]
    # Group the repeated rows by engine and cycle; each group is one pair with its copies.
    for (engine, cycle), group in repeated.groupby(["engine_id", "cycle"], sort=False):
        # Record the pair with the line numbers of all its copies.
        problems.add_duplicate(engine, int(cycle), group["row"].tolist())


# ---------------------------------------------------------------------------------------------- reporting
# Turns a list of row numbers into readable text, for example "at rows 4, 9 and 12".
def _where(rows: list[int]) -> str:
    """Readable row list: "at row 4", "at rows 4, 9 and 12", "at rows 1, ..., 10 (and 340 more)"."""
    # Keep only the first MAX_LISTED_ROWS numbers for display.
    shown = rows[:MAX_LISTED_ROWS]
    # One row gives "row 4"; several rows give "rows 4, 9 and 12" (the last one joined with "and").
    text = f"row {shown[0]}" if len(shown) == 1 else "rows " + ", ".join(map(str, shown[:-1])) + f" and {shown[-1]}"
    # If there were more rows than are shown, add how many more exist.
    if len(rows) > len(shown):
        # Append the count of hidden rows.
        text += f" (and {len(rows) - len(shown)} more)"
    # Prefix the text with "at ".
    return f"at {text}"


# One message template per problem code; `where` is the text built by _where().
# Each value is a small function (lambda) that takes the column name and the row text and returns the sentence.
_MESSAGES = {
    "malformed": lambda column, where: f"The row could not be read as CSV {where}.",
    "wrong_field_count": lambda column, where: f"The number of values differs from the header row {where}.",
    "missing_identity": lambda column, where: f"Engine ID is missing {where} (subset and unit are required).",
    "unsupported_subset": lambda column, where: (
        f"subset is not one of {_SUBSETS} {where}. The AI models only cover these fleet groups."),
    "invalid_unit": lambda column, where: f"unit is not a whole number greater than 0 {where}.",
    "invalid_cycle": lambda column, where: f"Cycle is invalid {where}: it must be a whole number greater than 0.",
    "missing_value": lambda column, where: f"{column} is missing a value {where}.",
    "non_numeric": lambda column, where: f"{column} contains non-numeric data {where}.",
    "not_finite": lambda column, where: f"{column} contains NaN or infinity {where}.",
}


# The collector of problems: records every bad cell, then turns them into readable messages.
class _Problems:
    """Collects invalid cells per (problem, column), so a bad column is one message, not thousands."""

    # Creates the empty storage for the problems.
    def __init__(self):
        # Key: (problem code, column); value: the list of row numbers that have that problem.
        self._rows: dict[tuple[str, str | None], list[int]] = defaultdict(list)
        # The list of duplicate engine and cycle pairs: (engine, cycle, row numbers).
        self._duplicates: list[tuple[str, int, list[int]]] = []

    # Makes `if problems:` work: True when at least one problem was recorded.
    def __bool__(self) -> bool:
        # True when either list holds something.
        return bool(self._rows) or bool(self._duplicates)

    # Records the problem rows for one (code, column) pair. Empty lists are ignored.
    def add(self, code: str, column: str | None, rows: Iterable[int]) -> None:
        # Convert the row numbers (which may be numpy numbers) to plain Python integers.
        rows = [int(r) for r in rows]
        # Only record something when there is at least one row.
        if rows:
            # Append the rows to the list for this (code, column) key.
            self._rows[(code, column)].extend(rows)

    # Records one duplicate engine and cycle pair.
    def add_duplicate(self, engine: str, cycle: int, rows: list[int]) -> None:
        # Keep the engine, the cycle and all the row numbers where the pair appears.
        self._duplicates.append((engine, cycle, rows))

    # The set of all row numbers that have at least one problem.
    def bad_rows(self) -> set[int]:
        # A set comprehension: every row number from every problem list (a set removes duplicates).
        bad = {row for rows in self._rows.values() for row in rows}
        # The same for the duplicate pairs; `|` joins two sets together.
        return bad | {row for _, _, rows in self._duplicates for row in rows}

    # Builds the list of Issue objects that are shown to the user.
    def issues(self) -> list[Issue]:
        # One Issue per (code, column): its message, the column, up to 10 example rows, and the total count.
        issues = [Issue(code, _MESSAGES[code](column, _where(sorted(rows))), column,
                        tuple(sorted(rows)[:MAX_LISTED_ROWS]), len(rows))
                  for (code, column), rows in self._rows.items()]
        # One Issue per duplicate engine and cycle pair, appended after the others.
        issues += [Issue("duplicate_engine_cycle",
                         f"Duplicate engine/cycle combination {engine} cycle {cycle} {_where(rows)}.",
                         None, tuple(rows[:MAX_LISTED_ROWS]), len(rows))
                   for engine, cycle, rows in self._duplicates]
        # Too many messages: keep the first 49 and replace the rest with one summary message.
        if len(issues) > MAX_ISSUES:
            # Number of messages hidden in the summary.
            hidden = len(issues) - MAX_ISSUES + 1
            # Keep the first 49 messages and add the summary as the 50th.
            issues = issues[:MAX_ISSUES - 1] + [Issue("more", f"{hidden} more problems were found. "
                                                               "Correct the ones listed and upload the file again.")]
        # Return the list of messages.
        return issues
