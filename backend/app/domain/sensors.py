# The data dictionary of one engine observation: 3 operating settings (the flight condition) and 21 sensor readings.
# Every column is named here once. The CSV gate (ingestion/sensor_csv.py), the template, the database layer, the AI input
# and /api/meta all read these lists, so a column can never mean one thing in a file and another thing in a model.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `dataclass` writes the constructor for Measurement below.
from dataclasses import dataclass

# ------------------------------------------------------------------------------------------- what one row describes
# One row = one engine during one operating cycle (one flight), as simulated by NASA's C-MAPSS model of a
# 90,000-lb-thrust, two-shaft, high-bypass turbofan. It holds two kinds of numbers that must not be confused:
#   * 3 OPERATING SETTINGS describe the flight condition: how high the aircraft flew (altitude), how fast (Mach number)
#     and how much thrust the pilot asked for (TRA). They are inputs to the engine, not measurements of its health.
#   * 21 SENSOR READINGS are the engine's response: temperatures, pressures, shaft speeds, flows and ratios.
# A sensor reading depends on the flight condition as much as on the engine's health. In the demonstration data the
# fan-inlet temperature T2 is 518.67 deg R at sea level and 445.00 deg R at 42,000 ft and Mach 0.84, for new and worn
# engines alike. Two readings can only be compared when they come from the same flight condition, so the AI never uses
# the settings as predictors: it uses altitude and Mach to recognise each row's flight condition, then measures every
# sensor against its normal value in that condition (ai/__init__.py describes the steps).
#
# The NASA data contains six flight conditions (altitude in thousands of feet, Mach number, TRA):
#   (0, 0.00, 100)  (10, 0.25, 100)  (20, 0.70, 100)  (25, 0.62, 60)  (35, 0.84, 100)  (42, 0.84, 100)
# FD002 and FD004 engines move between all six from one cycle to the next. FD001 and FD003 engines always run in the
# first one (sea level, Mach 0, TRA 100); their altitude and Mach are recorded as tiny noise around zero, e.g. -0.0027.
#
# Where the meanings come from: NASA's C-MAPSS data description (three operational settings; FD001 and FD003 at sea
# level, FD002 and FD004 in six conditions), NASA's PHM08 data description (altitude 0-42K ft, Mach 0-0.84, TRA 20-100),
# the C-MAPSS engine report NASA/TM-2008-215303, and the sensor table of Saxena et al. (2008), "Damage Propagation
# Modeling for Aircraft Engine Run-to-Failure Simulation". The data confirms the order of the settings: in every
# condition, T2 equals the standard-atmosphere total temperature for that altitude and Mach number.

# ------------------------------------------------------------------------------------------- reading a sensor symbol
# The air passes through the engine in this order; the numbers are the station numbers used inside the symbols:
#   2 fan inlet -> fan -> 15 bypass duct (the outer stream that flows around the core and gives most of the thrust)
#              -> LPC (low-pressure compressor) -> 24 LPC outlet -> HPC (high-pressure compressor) -> 30 HPC outlet
#              -> combustor (fuel is burned) -> HPT (high-pressure turbine) -> LPT (low-pressure turbine) -> 50 LPT outlet
# The turbines take energy from the hot gas to turn the compressors: the HPT drives the HPC on the core shaft, and the
# LPT drives the fan and the LPC on the fan shaft.
# The letters give the quantity: T = total temperature, P = total pressure, Ps = static pressure, N = shaft speed
# (Nf fan shaft, Nc core shaft), W = mass flow. The other symbols are ratios or values of the engine control.
#   * Total or static: a total value includes the energy of the moving gas (what a probe facing the flow reads); a
#     static value leaves it out. P30 and Ps30 are both HPC-outlet pressures, but they are different quantities.
#   * Physical or corrected speed: Nf and Nc are the real shaft speeds. NRf and NRc are scaled to a standard sea-level
#     temperature (in the data, NRf = Nf / sqrt(T2 / 518.67) and NRc = Nc / sqrt(T24 / 518.67)), so speeds from
#     different flight conditions can be compared.
#   * Measured or demanded: Nf_dmd and PCNfR_dmd are what the engine control asks for, set from the pilot's TRA; Nf and
#     NRf are what the fan actually does. A gap between them is not a fault by itself: the engine needs time to respond.
# Units: deg R = degrees Rankine (deg F + 459.67, so 518.67 deg R = 59 deg F, a standard day at sea level); psia =
# pounds per square inch, absolute; rpm = revolutions per minute; pps = pounds per second; lbm/s = pounds of mass per
# second.
# No single reading proves a fault. As the NASA engines wear, T24, T30, T50 and Ps30 drift up while phi, P30, W31 and
# W32 drift down; the AI judges such drifts against the same engine's earlier cycles in the same flight condition.

# ------------------------------------------------------------------------------------------- one column, four names
# Each column has a file name, an internal key, a readable name and a unit, for example:
#   file column "T24"  -> internal key "sensor_2"  -> "Total temperature at LPC outlet" -> deg R
#   file column "Mach" -> internal key "setting_2" -> "Flight Mach number (...)"        -> no unit (a ratio)
# Files use the engineering names, so an engineer can check every column at a glance. The database and the AI keep
# NASA's generic names (setting_1..3, sensor_1..21), because the AI team's preprocessing and trained models expect
# exactly those. A file name becomes an internal key in one place only, the upload gate (ingestion/sensor_csv.py, with
# FILE_TO_KEY below), and a file that still uses NASA's generic names is refused with the correct name for each column.
# A misnamed column therefore cannot reach the models unnoticed, and tests/test_ai_parity.py proves the whole chain:
# every NASA engine uploaded through the gate gets exactly the AI team's own result.


# One column of an observation, described four ways. frozen=True: a description cannot change once it is created.
@dataclass(frozen=True)
class Measurement:
    key: str     # internal name in the database and the AI input: "setting_1".."setting_3", "sensor_1".."sensor_21"
    symbol: str  # column name in uploaded files and the template: the engineering symbol, e.g. "Mach" or "T24"
    name: str    # readable name shown to people, e.g. "Total temperature at LPC outlet"
    unit: str    # measurement unit ("" when the value is a pure number, such as a ratio)


# The three operating settings: (NASA column number, file column name, readable name, unit), in NASA's column order.
_SETTINGS_RAW = [
    # Aircraft altitude in THOUSANDS of feet: 0 = sea level, 42 = 42,000 ft. Higher means thinner, colder air at the
    # inlet (lower T2 and P2). The AI rounds it to a whole number to recognise the flight condition, so a file giving
    # the altitude in feet (35000 instead of 35) would match none of the conditions the models know.
    (1, "altitude", "Altitude", "thousand ft"),
    # Flight Mach number = true airspeed / local speed of sound (a ratio; 0.84 is 84 % of the speed of sound). Engineers
    # use Mach rather than km/h or knots because the speed of sound changes with the air temperature, and with it the
    # airflow the inlet receives. Faster flight rams the air harder into the inlet, raising T2 and P2.
    (2, "Mach", "Flight Mach number (true airspeed / local speed of sound)", ""),
    # Throttle resolver angle: the pilot's thrust-lever position as the engine control reads it. The control turns it
    # into the demanded corrected fan speed (PCNfR_dmd). NASA gives its range as 20-100 without a unit; the data holds
    # 100 and 60. It is a demand, not a measurement: 100 does not mean "100 % thrust" and says nothing about health.
    (3, "TRA", "Throttle resolver angle (the pilot's thrust-lever demand)", ""),
]

# The 21 sensors: (NASA column number, engineering symbol, readable name, unit), in NASA's column order.
_SENSORS_RAW = [
    # Air arriving at the fan. Set by the flight condition alone (the standard-atmosphere value for the altitude and
    # Mach), so it carries no wear information.
    (1, "T2", "Total temperature at fan inlet", "°R"),
    # Air leaving the low-pressure compressor, which is also the air entering the HPC. Rises as the engine wears.
    (2, "T24", "Total temperature at LPC outlet", "°R"),
    # Air leaving the high-pressure compressor into the combustor: the hottest air before fuel is burned. Rises with wear.
    (3, "T30", "Total temperature at HPC outlet", "°R"),
    # Gas leaving the low-pressure turbine on its way to the exhaust nozzle. Rises with wear.
    (4, "T50", "Total temperature at LPT outlet", "°R"),
    # Air pressure arriving at the fan. Set by the flight condition.
    (5, "P2", "Pressure at fan inlet", "psia"),
    # Total pressure of the bypass stream behind the fan.
    (6, "P15", "Total pressure in bypass duct", "psia"),
    # Total pressure leaving the HPC: the highest pressure in the engine. Falls slightly with wear.
    (7, "P30", "Total pressure at HPC outlet", "psia"),
    # Real speed of the fan shaft (fan, LPC and LPT turn together).
    (8, "Nf", "Physical fan speed", "rpm"),
    # Real speed of the core shaft (HPC and HPT turn together).
    (9, "Nc", "Physical core speed", "rpm"),
    # Engine pressure ratio: a pressure ratio across the engine that many cockpits use to set and show thrust (a ratio).
    (10, "epr", "Engine pressure ratio", ""),
    # Static pressure at the HPC outlet, i.e. at the combustor inlet. The engine control limits it on both sides: too
    # high would overload the high-pressure parts, too low could blow out the combustor flame. Rises with wear.
    (11, "Ps30", "Static pressure at HPC outlet", "psia"),
    # Fuel flow divided by Ps30 (pounds of fuel per second, per psi). The control limits this ratio to keep the
    # compressors from stalling while the engine speeds up or slows down. Falls with wear.
    (12, "phi", "Ratio of fuel flow to Ps30", "pps/psi"),
    # Fan speed corrected to standard sea-level temperature, Nf / sqrt(T2 / 518.67). Comparable across flight
    # conditions; the control holds it at the value TRA demands (2388 rpm at TRA 100 in the data).
    (13, "NRf", "Corrected fan speed", "rpm"),
    # Core speed corrected with the HPC inlet temperature, Nc / sqrt(T24 / 518.67).
    (14, "NRc", "Corrected core speed", "rpm"),
    # Bypass ratio: airflow through the bypass duct divided by airflow through the core (8.4 at the design point).
    (15, "BPR", "Bypass ratio", ""),
    # Fuel-to-air ratio in the burner (the combustor), a ratio around 0.02 to 0.03.
    (16, "farB", "Burner fuel-air ratio", ""),
    # Enthalpy (energy content) of the air bled off the compressor. NASA gives no unit.
    (17, "htBleed", "Bleed enthalpy", ""),
    # Fan speed the engine control asks for: a demand, not a measurement.
    (18, "Nf_dmd", "Demanded fan speed", "rpm"),
    # Corrected fan speed the control asks for, set from TRA, in PERCENT of 2388 rpm. The data shows it: 100 at TRA 100,
    # and 84.93 at TRA 60, where the measured NRf is 2028 rpm (84.93 % of 2388). NASA's sensor table lists rpm, but the
    # recorded values are percentages, so the unit here is %.
    (19, "PCNfR_dmd", "Demanded corrected fan speed", "%"),
    # Cooling air bled from the compressor to cool the high-pressure turbine, which sits right behind the combustor.
    # Falls with wear.
    (20, "W31", "HPT coolant bleed", "lbm/s"),
    # Cooling air bled from the compressor to cool the low-pressure turbine. Falls with wear.
    (21, "W32", "LPT coolant bleed", "lbm/s"),
]

# Builds one Measurement per tuple. `n, s, name, u` unpacks each tuple into four variables, and f"setting_{n}" builds
# the internal key, for example "setting_2". tuple(...) collects the results in their order.
OPERATING_SETTINGS: tuple[Measurement, ...] = tuple(
    Measurement(f"setting_{n}", s, name, u) for n, s, name, u in _SETTINGS_RAW)
# The same for the sensors; their internal keys run from "sensor_1" to "sensor_21".
SENSORS: tuple[Measurement, ...] = tuple(Measurement(f"sensor_{n}", s, name, u) for n, s, name, u in _SENSORS_RAW)
# A lookup table from sensor key to its description, so code can find a sensor by its key.
SENSOR_BY_KEY = {s.key: s for s in SENSORS}
# Just the setting keys, in order: ("setting_1", "setting_2", "setting_3").
SETTING_KEYS = tuple(s.key for s in OPERATING_SETTINGS)
# Just the sensor keys, in order.
SENSOR_KEYS = tuple(s.key for s in SENSORS)
# Every recorded value of one observation, settings first: the storage and model-input order. `+` joins two tuples.
MEASUREMENTS = OPERATING_SETTINGS + SENSORS
# The internal keys of those values, in the same order.
MEASUREMENT_KEYS = SETTING_KEYS + SENSOR_KEYS
# The columns that identify an observation: the engine (subset + unit, e.g. FD001 + 7 = FD001_7) and the cycle.
_IDENTITY = ("subset", "unit", "cycle")
# One observation as the database stores it and the AI preprocessing receives it: 3 + 3 + 21 = 27 internal columns.
SENSOR_DATA_COLUMNS = _IDENTITY + MEASUREMENT_KEYS
# The measurement columns as written in a file (altitude, Mach, TRA, T2 ... W32), in the order of MEASUREMENT_KEYS.
FILE_MEASUREMENT_COLUMNS = tuple(m.symbol for m in MEASUREMENTS)
# The full list of columns a file must contain, as written in the file.
FILE_COLUMNS = _IDENTITY + FILE_MEASUREMENT_COLUMNS
# The translation the upload gate applies: file column name -> internal key, for example "Mach" -> "setting_2".
FILE_TO_KEY = {m.symbol: m.key for m in MEASUREMENTS}
# The reverse: internal key -> file column name. The gate uses it to name the correct column when a file uses NASA's
# generic names (setting_1 should be altitude); tests and tools use it to write files from internal keys.
FILE_NAME_BY_KEY = {m.key: m.symbol for m in MEASUREMENTS}
