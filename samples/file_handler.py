# Deliberately insecure demo file for Code Bandit AI. Do not use this code.
import os

UPLOAD_FOLDER = "uploads"


def read_upload(filename):
    """Return the text of an uploaded file."""
    # The name comes from the user, so "../../etc/passwd" escapes the uploads folder.
    path = os.path.join(UPLOAD_FOLDER, filename)
    with open(path, encoding="utf-8") as f:
        return f.read()


def delete_upload(filename):
    """Delete an uploaded file."""
    os.remove(UPLOAD_FOLDER + "/" + filename)
