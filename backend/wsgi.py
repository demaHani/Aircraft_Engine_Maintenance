# Web server entry point. Running `flask --app wsgi run --port 8000` makes Flask import this file and use its `app` object.
# Starting the app prepares the database schema and default alert rules only; it never imports or analyses data.

# Imports the factory that builds the whole backend (app/__init__.py).
from app import create_app

# Build the whole backend once, when the server starts. Every request is then answered by this one object.
app = create_app()
