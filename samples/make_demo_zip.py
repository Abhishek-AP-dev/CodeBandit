"""Rebuild samples/demo_project.zip from the sample files. Run from the project folder: python samples/make_demo_zip.py"""

import zipfile
from pathlib import Path

SAMPLES = Path(__file__).resolve().parent
FILES = ["vulnerable_login.py", "file_handler.py", "safe_example.py", "buffer.cpp", "buffer.hpp", "requirements.txt"]

with zipfile.ZipFile(SAMPLES / "demo_project.zip", "w", zipfile.ZIP_DEFLATED) as demo:
    for name in FILES:
        demo.write(SAMPLES / name, arcname=name)
print(f"Wrote samples/demo_project.zip with {len(FILES)} files.")
