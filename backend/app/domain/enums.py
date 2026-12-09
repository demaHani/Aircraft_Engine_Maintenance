# Fixed vocabularies used across the backend: roles, account statuses, risk levels and the reasons an analysis ran.
# Defining each word once prevents typos such as "Supervisor" versus "supervisor".

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# Enum is the base class for a fixed list of named values.
from enum import Enum


# The three roles. Inheriting from `str` makes Role.ADMIN == "admin" true, so the value is stored and sent as text.
class Role(str, Enum):
    ENGINEER = "engineer"      # Maintenance Engineer
    SUPERVISOR = "supervisor"  # Maintenance Supervisor (the only role that uploads data)
    ADMIN = "admin"            # Administrator


# The two account states.
class AccountStatus(str, Enum):
    # The account can sign in and use the system.
    ACTIVE = "Active"
    DISABLED = "Disabled"      # a disabled account cannot sign in and its existing token stops working


# The four risk levels, from least to most severe.
class RiskLevel(str, Enum):
    # The least severe level.
    LOW = "Low"
    # The second level.
    MEDIUM = "Medium"
    # The third level: needs attention soon.
    HIGH = "High"
    # The most severe level: immediate action.
    CRITICAL = "Critical"

    # @property: read as `level.rank`, without brackets. It returns the severity number.
    @property
    def rank(self) -> int:
        """Higher means more severe."""
        # Looks the number up in the table defined just below this class.
        return _RISK_RANK[self]


# Severity numbers: Low 0, Medium 1, High 2, Critical 3. Used to compare levels, for example "at least High".
_RISK_RANK = {RiskLevel.LOW: 0, RiskLevel.MEDIUM: 1, RiskLevel.HIGH: 2, RiskLevel.CRITICAL: 3}

# Plain tuples of the text values, for example ("Low", "Medium", "High", "Critical"), used for validation and the frontend.
# A generator expression: for each member r of RiskLevel, take its text .value; tuple() collects them into a tuple.
RISK_VALUES = tuple(r.value for r in RiskLevel)
# The same for the roles: ("engineer", "supervisor", "admin").
ROLE_VALUES = tuple(r.value for r in Role)

# Why an analysis ran. Stored with every analysis and shown in the engine's history.
TRIGGER_MANUAL = "Manual Analysis"   # someone pressed "Re-run analysis" on an engine page
TRIGGER_FLEET = "Fleet Analysis"     # a supervisor re-analysed the whole fleet
TRIGGER_BATCH = "Batch Analysis"     # automatic, after a CSV batch was imported
