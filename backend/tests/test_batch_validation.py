# FILE PURPOSE: tests the CSV checker directly: every rule, every error message, and the template.
# The unit-test framework, numpy (number checks) and pandas (building test tables).
import unittest

# NumPy, for numeric checks.
import numpy as np
# pandas, for building and reading test tables.
import pandas as pd

# The measurement names and the full list of columns, as files write them and as the system stores them.
from app.domain.sensors import (FILE_COLUMNS, FILE_MEASUREMENT_COLUMNS, FILE_NAME_BY_KEY, MEASUREMENT_KEYS,
                                SENSOR_DATA_COLUMNS)
# The checker, its error type, and the blank-template function.
from app.ingestion import InvalidSensorFile, parse_sensor_csv, template_csv
# The path of the NASA sample file.
from tests.support.harness import NASA_CSV

# A 50 MB upload limit, used by most tests.
LIMIT = 50 * 1024 * 1024


# Builds valid observation rows: every measurement is 1.0.
def observations(subset="FD001", unit=1, cycles=range(1, 6)) -> list[dict]:
    """Valid observations, every measurement 1.0."""
    # Build one observation row per cycle, with every measurement set to 1.
    return [{"subset": subset, "unit": unit, "cycle": c, **{k: 1.0 for k in MEASUREMENT_KEYS}} for c in cycles]


# Turns rows into CSV bytes; `columns` chooses which columns to write, in order. The rows use the internal keys
# (setting_2, sensor_12); the file gets the engineering column names (Mach, phi), as a real upload would.
def as_csv(records: list[dict], columns: list[str] | None = None) -> bytes:
    # Turn a table into CSV bytes.
    return pd.DataFrame(records, columns=columns).rename(columns=FILE_NAME_BY_KEY).to_csv(index=False).encode()


# Each test feeds the checker one kind of bad file and checks the message it gives.
class ValidationTests(unittest.TestCase):
    # Runs the checker with the standard limit.
    def parse(self, content: bytes, filename: str = "batch.csv"):
        # Run the real CSV checker with the test size limit.
        return parse_sensor_csv(filename, content, LIMIT)

    # Runs the checker expecting it to refuse the file, and returns the list of problems.
    def issues(self, content: bytes, filename: str = "batch.csv"):
        # assertRaises checks that the block raises the given error; `raised` keeps the error for inspection.
        with self.assertRaises(InvalidSensorFile) as raised:
            # Parse the file and keep the exception it raises.
            self.parse(content, filename)
        # Return the list of issues it reported.
        return raised.exception.issues

    # All problem messages joined into one text, for simple comparisons.
    def messages(self, content: bytes, filename: str = "batch.csv") -> str:
        # Join every problem message into one text for checking.
        return " | ".join(issue.message for issue in self.issues(content, filename))

    # The real NASA file is accepted, with its extra RUL columns listed as ignored.
    def test_the_nasa_file_is_accepted_and_its_rul_columns_ignored(self):
        # Parse the whole NASA file, which must be valid.
        table = self.parse(NASA_CSV.read_bytes(), NASA_CSV.name)
        # The file has 707 engines.
        self.assertEqual(len(table.engine_ids), 707)
        # Every data row is counted.
        self.assertEqual(table.total_rows, len(pd.read_csv(NASA_CSV)))
        # The two extra columns are reported as ignored.
        self.assertEqual(table.ignored_columns, ("RUL", "RUL_CAPPED"))
        # The output has the engine id first, then the 27 columns, then the row number.
        self.assertEqual(list(table.frame.columns), ["engine_id", *SENSOR_DATA_COLUMNS, "row"])
        # The first engine is FD001_1.
        self.assertEqual(table.frame.iloc[0]["engine_id"], "FD001_1")

    # Column order and capital letters do not matter, and stray spaces around a name are ignored.
    def test_columns_are_matched_by_name_whatever_their_order_and_case(self):
        # Build a valid file with five cycles.
        records = observations()
        columns = list(reversed(SENSOR_DATA_COLUMNS))  # the columns written in reverse order
        # Rename a column with extra spaces and capitals, which must still be accepted.
        content = as_csv(records, columns).replace(b"P30", b" p30 ")
        # Parse the renamed file.
        table = self.parse(content)
        # One engine, FD001_1.
        self.assertEqual(table.engine_ids, ["FD001_1"])
        # All five cycles are kept, in order.
        self.assertEqual(list(table.frame["cycle"]), [1, 2, 3, 4, 5])

    # Columns written with NASA's generic names are reported once, with the correct names, not as missing.
    def test_generic_nasa_names_are_reported_with_the_correct_ones(self):
        # Write the altitude column as setting_1 and the phi column as sensor_12, as NASA's own files name them.
        content = as_csv(observations()).replace(b"altitude,", b"setting_1,", 1).replace(b"phi,", b"sensor_12,", 1)
        # The only message gives both correct names; altitude and phi are not also reported as missing.
        self.assertEqual(self.messages(content), "Wrong column names: setting_1 should be altitude, sensor_12 should be "
                                                 "phi. Use the column names of the template.")

    # A file in NASA's raw naming (setting_1..3, sensor_1..21) cannot slip in: one message names every correct column.
    def test_a_file_in_nasa_raw_naming_is_refused_with_every_correct_name(self):
        # Write the observations with the internal keys as column names, exactly like NASA's raw files.
        content = pd.DataFrame(observations()).to_csv(index=False).encode()
        # There is exactly one problem (the comma unpacks a one-item list).
        issue, = self.issues(content)
        # It starts with the three operating settings, then the sensors in their order.
        self.assertTrue(issue.message.startswith("Wrong column names: setting_1 should be altitude, setting_2 should "
                                                 "be Mach, setting_3 should be TRA, sensor_1 should be T2, "))
        # And it ends with the last sensor.
        self.assertIn("sensor_21 should be W32.", issue.message)

    # A generic column next to its correct column is simply an extra column: it is ignored, not reported.
    def test_a_generic_column_beside_its_correct_one_is_ignored(self):
        # Copy the altitude values into an extra column, then name that column setting_1.
        records = [{**record, "copy": record["setting_1"]} for record in observations()]
        # The file has both altitude and setting_1.
        content = as_csv(records).replace(b",copy", b",setting_1", 1)
        # The file is accepted and setting_1 is listed as ignored.
        self.assertEqual(self.parse(content).ignored_columns, ("setting_1",))

    # A missing column is reported by its file name.
    def test_missing_required_column(self):
        # Remove the sensor_7 column from the file.
        content = as_csv(observations(), [c for c in SENSOR_DATA_COLUMNS if c != "sensor_7"])
        # The missing column is reported by name.
        self.assertEqual(self.messages(content), "P30 is missing from the uploaded file.")

    # A repeated column is reported.
    def test_duplicate_header(self):
        # Duplicate the sensor_3 column name, as a second sensor_2.
        content = as_csv(observations()).replace(b"T30,", b"T24,", 1)
        # The duplicate column is reported.
        self.assertIn("Column T24 appears more than once.", self.messages(content))

    # A text value in a measurement column is reported with the column and the row.
    def test_non_numeric_value_names_the_column_and_row(self):
        # Put a word in a numeric column of one row.
        records = observations()
        # Put the text 'high' into a numeric sensor cell.
        records[2]["sensor_12"] = "high"
        # The bad value is reported with its row number.
        self.assertEqual(self.messages(as_csv(records)), "phi contains non-numeric data at row 4.")

    # An empty measurement cell is reported as missing.
    def test_missing_value(self):
        # Blank one setting value.
        records = observations()
        # Blank out the throttle resolver angle (internal key setting_3, file column TRA).
        records[0]["setting_3"] = ""
        # The blank cell is reported with its file column name and its row number.
        self.assertEqual(self.messages(as_csv(records)), "TRA is missing a value at row 2.")

    # Cycles must be whole numbers of at least 1; the messages group the bad rows together.
    def test_invalid_cycles(self):
        records = observations(cycles=range(1, 6))  # the fifth row keeps a valid cycle
        # Replace the first four cycles with bad values: zero, negative, fractional, and text.
        for record, bad in zip(records[:4], ["0", "-3", "2.5", "abc"], strict=True):
            # Use a bad cycle number.
            record["cycle"] = bad
        # Each bad cycle is reported with the cycle message.
        self.assertEqual(self.messages(as_csv(records)),
                         "Cycle is invalid at rows 2, 3, 4 and 5: it must be a whole number greater than 0.")

    # NaN and infinity are refused in measurement columns.
    def test_nan_and_infinity_are_rejected(self):
        # Put NaN and infinity in sensor cells.
        records = observations()
        # Put NaN and infinity text into sensor cells.
        records[0]["sensor_1"], records[1]["sensor_1"], records[2]["sensor_2"] = "NaN", "inf", "-Infinity"
        # Read the messages.
        text = self.messages(as_csv(records))
        # The NaN problem is reported with its rows.
        self.assertIn("T2 contains NaN or infinity at rows 2 and 3.", text)
        # The infinity problem is reported too.
        self.assertIn("T24 contains NaN or infinity at row 4.", text)

    # The same engine and cycle appearing twice in one file is reported with both row numbers.
    def test_duplicate_engine_cycle_rows_within_the_file(self):
        # Add duplicate engine and cycle rows.
        records = observations() + observations(cycles=[3])
        # The duplicate is reported.
        self.assertEqual(self.messages(as_csv(records)),
                         "Duplicate engine/cycle combination FD001_1 cycle 3 at rows 4 and 7.")

    # An empty subset or unit, an unknown subset, and a non-number unit are each reported.
    def test_engine_identity_is_required_and_must_be_a_supported_subset(self):
        # Build a small file with three bad identity cells.
        records = observations(cycles=range(1, 4))
        # Blank the subset of one row, make another subset unsupported, and set a bad unit.
        records[0]["subset"], records[1]["subset"], records[2]["unit"] = "", "FD009", "x"
        # Read all messages.
        text = self.messages(as_csv(records))
        # The missing identity is reported.
        self.assertIn("Engine ID is missing at row 2", text)
        # The unsupported subset is reported.
        self.assertIn("subset is not one of FD001, FD002, FD003, FD004 at row 3", text)
        # The bad unit is reported.
        self.assertIn("unit is not a whole number greater than 0 at row 4", text)

    # A line with the wrong number of values is refused.
    def test_row_with_the_wrong_number_of_values(self):
        # Add a row with too few values.
        content = as_csv(observations()) + b"FD001,1,99,1.0\n"
        # The wrong field count is reported at row 7.
        self.assertEqual(self.messages(content), "The number of values differs from the header row at row 7.")

    # File-level problems: wrong extension, empty file, binary file, bad encoding, no data, semicolons, and size.
    def test_file_level_checks(self):
        # A valid file used as the base for the size and format checks.
        valid = as_csv(observations())
        # Each case: (file bytes, file name, a phrase the message must contain).
        cases = [
            (valid, "batch.xlsx", "Only .csv files are accepted"),
            (b"", "batch.csv", "The file is empty."),
            (b"PK\x03\x04\x00\x00binary", "batch.csv", "not plain text"),
            ("subset,unit\nFD001,é".encode("latin-1"), "batch.csv", "could not be read as UTF-8"),
            (",".join(FILE_COLUMNS).encode() + b"\n", "batch.csv", "header row but no data rows"),
            (valid.replace(b",", b";"), "batch.csv", "appears to use semicolons"),
        ]
        # Each (content, filename, message) case in turn.
        for content, filename, expected in cases:
            # The expected message must appear.
            self.assertIn(expected, self.messages(content, filename), filename)
        # A file larger than the limit (a 10-byte limit here) is refused.
        with self.assertRaises(InvalidSensorFile) as raised:
            # Check the upload size limit with a tiny limit.
            parse_sensor_csv("batch.csv", valid, max_bytes=10)
        # The size problem is named.
        self.assertIn("upload limit", raised.exception.issues[0].message)

    # The template has exactly the required columns, explains each of them, and still reads once rows are added.
    def test_template_has_the_exact_columns_and_round_trips_once_rows_are_added(self):
        # Build the template text.
        template = template_csv()
        # Keep only the non-comment lines (the header).
        header = [line for line in template.splitlines() if not line.startswith("#")]
        # The template header is exactly the column list.
        self.assertEqual(header, [",".join(FILE_COLUMNS)])
        # Every setting and sensor column has its own explanation line, for example "#   Mach = Flight Mach number".
        for column in FILE_MEASUREMENT_COLUMNS:
            # The line starts with the column name followed by " = ".
            self.assertIn(f"\n#   {column} = ", template, column)
        # The comment lines stay plain ASCII without commas or double quotes, so a spreadsheet shows each one whole.
        comments = [line for line in template.splitlines() if line.startswith("#")]
        # No comment line breaks that rule.
        self.assertEqual([line for line in comments if not line.isascii() or "," in line or '"' in line], [])
        # Take the data rows of an example, and put them under the template's header.
        rows = as_csv(observations()).decode().splitlines()[1:]
        # A template with data rows and blank lines still parses.
        table = self.parse((template + "\n".join(rows) + "\n\n,,,\n").encode())
        self.assertEqual(table.total_rows, 5)  # the empty line and ",,," line are skipped
        # The first data row's number counts every template line before it (comments and header; lines start at 1).
        self.assertEqual(int(table.frame.iloc[0]["row"]), len(template.splitlines()) + 1)

    # Full precision is kept, and "-0.0" keeps its negative sign.
    def test_values_keep_full_precision_and_the_sign_of_negative_zero(self):
        # One reading with a negative-zero setting and a sensor value.
        records = observations(cycles=[1])
        # Set the Mach number (setting_2) to negative zero, as the NASA sea-level rows have it, and Nc to a number.
        records[0]["setting_2"], records[0]["sensor_9"] = "-0.0", "9050.17"
        # Parse it and keep the table.
        frame = self.parse(as_csv(records)).frame
        # The sign of zero is kept.
        self.assertTrue(np.signbit(frame.iloc[0]["setting_2"]))
        # The sensor value is kept exactly.
        self.assertEqual(frame.iloc[0]["sensor_9"], 9050.17)

    # Many bad cells in one column give one message with a count and ten example rows.
    def test_a_bad_column_is_one_message_and_valid_rows_are_counted(self):
        # Thirty cycles, of which the first 25 get a bad sensor value.
        records = observations(cycles=range(1, 31))
        # Mark those 25 rows as non-numeric.
        for record in records[:25]:
            # Put a question mark into a sensor cell of 25 rows.
            record["sensor_4"] = "?"
        # The whole file must be refused.
        with self.assertRaises(InvalidSensorFile) as raised:
            # Parse the file.
            self.parse(as_csv(records))
        # Exactly one issue: it names the column, counts 25 rows, and lists 10 examples.
        issue, = raised.exception.issues
        # One message: 25 bad rows, 10 listed as examples.
        self.assertEqual((issue.code, issue.column, issue.count, len(issue.rows)), ("non_numeric", "T50", 25, 10))
        # The message says 15 more are not listed.
        self.assertIn("(and 15 more)", issue.message)
        # 5 valid rows out of 30.
        self.assertEqual((raised.exception.total_rows, raised.exception.valid_rows), (30, 5))
