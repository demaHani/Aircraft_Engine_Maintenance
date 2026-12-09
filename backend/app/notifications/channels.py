# Sends alert e-mails through an SMTP mail server, when one is configured. In-app delivery is a database row written elsewhere.
# E-mail is switched off unless SMTP_HOST is set; then AeroGuard simply skips it and keeps the in-app notifications.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `smtplib` talks to the mail server; `EmailMessage` builds the message (headers and body).
import smtplib
# The EmailMessage class builds the message.
from email.message import EmailMessage
# `Protocol` declares the contract that the alert service depends on.
from typing import Protocol

# The settings holding the mail server address, port, sender and login.
from ..config import Settings


# The contract: anything with an `enabled` flag and a send method can deliver alert e-mails.
class EmailChannel(Protocol):
    # True when e-mail is switched on. `@property` lets it be read like a field.
    @property
    def enabled(self) -> bool: ...

    # Sends one message; raises an error if the delivery fails.
    def send(self, to_address: str, subject: str, body: str) -> None:
        """Deliver one message; raise on any delivery problem."""


# The real e-mail sender, using the SMTP settings.
class SmtpEmailChannel:
    # A short name for this channel, used in the delivery records.
    name = "email"

    # Keeps the settings for later use.
    def __init__(self, settings: Settings):
        # Store the settings object for the methods below.
        self._s = settings

    # E-mail is on only when a mail server has been named.
    @property
    def enabled(self) -> bool:
        # A non-empty server address means e-mail is switched on.
        return bool(self._s.smtp_host)

    # Builds the message and sends it through the server.
    def send(self, to_address: str, subject: str, body: str) -> None:
        """Raises on any delivery problem; the caller records the failure."""
        # Create an empty message, then fill in the sender, the recipient and the subject.
        msg = EmailMessage()
        # Build the message: sender, recipient and subject. The fields are set in one statement.
        msg["From"], msg["To"], msg["Subject"] = self._s.smtp_sender, to_address, subject
        # The text of the message.
        msg.set_content(body)
        # Connect to the server with a 15-second timeout; `with` closes the connection afterwards, even on error.
        with smtplib.SMTP(self._s.smtp_host, self._s.smtp_port, timeout=15) as smtp:
            # Encrypt the connection (STARTTLS) before logging in and sending anything.
            if self._s.smtp_use_tls:
                # Switch the connection to encrypted.
                smtp.starttls()
            # Log in only when a username is configured.
            if self._s.smtp_username:
                # Send the login name and password.
                smtp.login(self._s.smtp_username, self._s.smtp_password)
            # Hand the message to the server, which delivers it.
            smtp.send_message(msg)
