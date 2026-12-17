# A safe example for Code Bandit AI: the same jobs as vulnerable_login.py, done securely.
import hashlib
import os
import secrets
import sqlite3
from pathlib import Path

UPLOAD_FOLDER = Path("uploads").resolve()


def login(conn: sqlite3.Connection, username: str, password_hash: str):
    """Look up a user with a parameterised query, so input can't change the SQL."""
    query = "SELECT * FROM users WHERE name = ? AND pw = ?"
    return conn.execute(query, (username, password_hash)).fetchone()


def hash_password(password: str, salt: bytes) -> str:
    """Hash a password with a salt and many rounds of PBKDF2-SHA256."""
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600_000).hex()


def make_reset_token() -> str:
    """Make an unguessable reset token with the secrets module."""
    return secrets.token_urlsafe(32)


def read_upload(filename: str) -> str:
    """Read an uploaded file, refusing any name that leaves the uploads folder."""
    path = (UPLOAD_FOLDER / filename).resolve()
    if not path.is_relative_to(UPLOAD_FOLDER):
        raise ValueError("Invalid file name")
    return path.read_text(encoding="utf-8")


def get_api_key() -> str:
    """Read the API key from the environment instead of the code."""
    return os.environ["API_KEY"]
