# Turns a password into a salted, deliberately slow hash for storage, and checks a typed password against that hash.
# Stored format: pbkdf2_sha256$<rounds>$<salt, base64>$<hash, base64>. Passwords themselves are never stored.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# base64 converts raw bytes to text and back, so they can be stored in a text field.
import base64
# hashlib provides the SHA-256 hash function and the PBKDF2 key-derivation function.
import hashlib
# hmac provides the safe comparison function compare_digest.
import hmac
# secrets provides cryptographically strong random bytes, used for the salt.
import secrets

# The name of the method, written at the start of every stored hash so the format can be recognised.
_ALGORITHM = "pbkdf2_sha256"
# The salt length in bytes: 16 bytes = 128 random bits.
_SALT_BYTES = 16


# Converts raw bytes to a plain text string using base64 (letters, digits, + and /).
def _b64(raw: bytes) -> str:
    # b64encode gives bytes; decode("ascii") turns those bytes into text.
    return base64.b64encode(raw).decode("ascii")


# Creates the stored hash text for a new password.
def hash_password(password: str, iterations: int) -> str:
    """A new salted hash of `password`, in the stored text format."""
    # Make 16 unpredictable random bytes: a new salt for every password.
    salt = secrets.token_bytes(_SALT_BYTES)
    # Run PBKDF2 with SHA-256. `password.encode("utf-8")` turns the text into bytes; the salt and the rounds make it slow.
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    # Build the stored text: algorithm $ rounds $ salt $ hash. The f-string fills in the four parts.
    return f"{_ALGORITHM}${iterations}${_b64(salt)}${_b64(digest)}"


# Checks a typed password against a stored hash. Returns True only when they match.
def verify_password(password: str, stored: str) -> bool:
    """True when `password` produces the stored hash (re-using the stored salt and rounds)."""
    # try: any broken stored value raises an error, which is caught below and treated as "no match".
    try:
        # Split the stored text at each "$" into its four parts.
        algorithm, iterations, salt_b64, hash_b64 = stored.split("$")
        # Refuse hashes made with any other method.
        if algorithm != _ALGORITHM:
            # Unknown method: not a match.
            return False
        # Convert the stored salt and the stored hash back from text to bytes.
        salt = base64.b64decode(salt_b64)
        # The expected hash, as bytes, to compare against.
        expected = base64.b64decode(hash_b64)
        # Compute the hash of the typed password with the SAME salt and rounds that were stored.
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(iterations))
    # ValueError or TypeError: the stored text was malformed, for example it had the wrong number of parts.
    except (ValueError, TypeError):  # a damaged stored value never counts as a match
        # Treat the broken value as "no match".
        return False
    # Compare the two hashes in constant time, so the timing does not reveal how many characters matched.
    return hmac.compare_digest(actual, expected)
