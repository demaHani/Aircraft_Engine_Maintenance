# Makes the repositories folder a package. Repositories are the only place where SQL is written.
# Each class handles one kind of record and receives the Database object; services call its methods instead of writing SQL.

# (Without this file, `from ..repositories.users import ...` from other folders would not find the modules.)
