# Command-line tool for the server operator. Today it has one command, create-admin, which creates the first Administrator.
# Run from the backend folder: .venv\Scripts\python.exe manage.py create-admin  (there is deliberately no web page for this).

# Lets the hints in this file use modern syntax on any Python 3 version.
from __future__ import annotations

# `argparse` reads options typed after the command, such as --username.
import argparse
# `getpass` reads a password without showing the typed characters.
import getpass
# `sys` gives access to the standard input stream, used by --password-stdin.
import sys

# `create_app` builds the whole backend, the same way the web server does.
from app import create_app
# `AppError` is the base class of errors meant for users; they are shown here as friendly messages.
from app.errors import AppError
# The message used when an administrator already exists.
from app.services.user_service import ACCOUNTS_EXIST

# The name given to the administrator when none is typed.
DEFAULT_ADMIN_NAME = "System Administrator"


# Gets the password, either from standard input (for scripts) or by asking the operator, who types it twice.
def _read_password(from_stdin: bool) -> str:
    """Ask for the password twice (to catch typos), or read it from a pipe when a script runs the command."""
    # Script mode: read one line from standard input.
    if from_stdin:
        # rstrip removes the trailing newline characters from the line.
        return sys.stdin.readline().rstrip("\r\n")
    # Interactive mode: ask for the password without showing the characters.
    password = getpass.getpass("Password: ")
    # Ask again to catch typing mistakes.
    if password != getpass.getpass("Repeat password: "):
        # SystemExit with a message stops the program and prints the message.
        raise SystemExit("The passwords do not match. Nothing was created.")
    # Both entries match: return the password.
    return password


# Runs the create-admin command. `args` holds the options that argparse read.
def create_admin(args: argparse.Namespace) -> None:
    """Create the first administrator. Refused once any account exists, so it cannot be used to add more."""
    # `extensions["aeroguard"]` is the service container that create_app() stores on the Flask app.
    # `.users` picks the UserService out of that container.
    users = create_app().extensions["aeroguard"].users
    # Check first, so the operator is not asked for details that would be refused anyway.
    if users.has_accounts():  # say so before asking for anything (the service enforces it again atomically)
        # Stop with the standard message.
        raise SystemExit(f"Not created: {ACCOUNTS_EXIST}")
    # Values given as options are used; missing ones are asked for interactively.
    # `or` picks the first non-empty value: the option, or the typed answer.
    username = args.username or input("Username: ").strip()
    # The name: the option, or the typed answer, or the default when the answer is empty.
    name = args.name or input(f"Full name [{DEFAULT_ADMIN_NAME}]: ").strip() or DEFAULT_ADMIN_NAME
    # Try to create the account; the service's refusals are handled below.
    try:
        # The service applies the same password policy and hashing as accounts created on the website.
        user = users.create_initial_admin(name=name, username=username,
                                          password=_read_password(args.password_stdin))
    # If the service refuses (for example a weak password), show its message and stop.
    except AppError as err:
        # `from None` hides the original error, so only the friendly message is shown.
        raise SystemExit(f"Not created: {err.message}") from None
    # Confirm success. user['username'] reads the username from the returned dictionary.
    print(f"Administrator '{user['username']}' created. Sign in and create the supervisor and engineer accounts.")


# Defines the command-line options and runs the matching command.
def main() -> None:
    """Describe the available commands and options, then run the chosen one."""
    # The top-level parser: it holds the program's description shown in the help text.
    parser = argparse.ArgumentParser(description="AeroGuard management commands")
    # Sub-commands: `python manage.py <command>`. dest="command" stores the chosen name; required=True forces one.
    commands = parser.add_subparsers(dest="command", required=True)
    # Register the create-admin command with its help text.
    admin = commands.add_parser("create-admin", help="create the first administrator of a new installation")
    # --username is optional; when it is missing, the program asks for it.
    admin.add_argument("--username", help="sign-in name (prompted for when omitted)")
    # --name is an optional full name.
    admin.add_argument("--name", help=f"full name (default: {DEFAULT_ADMIN_NAME})")
    # --password-stdin is a flag with no value. action="store_true" means: present is True, absent is False.
    admin.add_argument("--password-stdin", action="store_true",
                       help="read the password from standard input instead of prompting (for scripts)")
    # Read the command line, check it, and call create_admin with the result.
    create_admin(parser.parse_args())


# This block runs only when the file is started directly (python manage.py ...), not when it is imported.
if __name__ == "__main__":
    # Start the command-line tool.
    main()
