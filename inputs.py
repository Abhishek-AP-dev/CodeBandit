"""Checks and loads what the user gives the app: pasted code, uploaded files or a .zip, with safety limits."""

import io
import re
import zipfile
from pathlib import PurePosixPath

LANGUAGES = {".py": "Python", ".cpp": "C++", ".h": "C++", ".hpp": "C++"}
MAX_FILE_BYTES = 200 * 1024
MAX_FILES = 50
MAX_TOTAL_LINES = 3000
SKIP_FOLDERS = {".venv", "venv", "env", "__pycache__", ".git", "node_modules", "site-packages"}

TYPE_MESSAGE = "Only .py, .cpp, .h, .hpp, requirements.txt and .zip are supported."
LIMIT_MESSAGE = f"Please scan up to {MAX_FILES} files or {MAX_TOTAL_LINES:,} lines at a time."
UNSAFE_ZIP_MESSAGE = "This zip contains an unsafe path and was refused."
NOT_CODE_MESSAGE = "This doesn't look like Python or C++ code."

# A line "looks like code" if it has code punctuation or starts with a common keyword.
CODE_LINE = re.compile(
    r"[=(){}\[\];]|^\s*(//|#)|^\s*(import|from|def|class|return|if|elif|else|for|while|try|except|with|"
    r"int|void|char|auto|const|struct|template|namespace|using)\b"
)


class InputError(Exception):
    """The input can't be scanned; the message says why, in words the user can act on."""


def is_requirements(path: str) -> bool:
    """Return True if the file is a requirements.txt, in any folder."""
    return PurePosixPath(path).name.lower() == "requirements.txt"


def language_of(path: str) -> str | None:
    """Return "Python", "C++" or "Requirements" for a supported file, or None for anything else."""
    if is_requirements(path):
        return "Requirements"
    return LANGUAGES.get(PurePosixPath(path).suffix.lower())


def is_unsafe_path(name: str) -> bool:
    """Return True if a path is absolute or climbs up with "..", which could write outside the scan folder (zip slip)."""
    clean = name.replace("\\", "/")
    return (clean.startswith("/") or re.match(r"^[A-Za-z]:", clean) is not None
            or ".." in PurePosixPath(clean).parts)


def normalize_newlines(text: str) -> str:
    """Turn Windows (\r\n) and old Mac (\r) line endings into \n, so every tool counts lines the same way."""
    # Without this, a Windows file written back to disk gets \r\r\n, and Bandit counts each line twice.
    return text.replace("\r\n", "\n").replace("\r", "\n")


def decode_text(name: str, data: bytes) -> str:
    """Turn file bytes into text with \n line endings, refusing files that aren't UTF-8 text."""
    try:
        return normalize_newlines(data.decode("utf-8"))
    except UnicodeDecodeError as err:
        raise InputError(f"{name} isn't UTF-8 text. {TYPE_MESSAGE}") from err


def looks_like_code(text: str) -> bool:
    """Guess whether text is source code: at least a third of its non-blank lines must look like code."""
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return False
    code_lines = sum(1 for line in lines if CODE_LINE.search(line))
    return code_lines / len(lines) >= 0.34


def read_zip(data: bytes) -> tuple[dict[str, str], list[str]]:
    """Read the supported files from a .zip in memory, refusing the whole zip if any entry has an unsafe path."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as err:
        raise InputError("This .zip file is damaged or isn't really a zip.") from err
    entries = archive.infolist()
    if any(is_unsafe_path(entry.filename) for entry in entries):
        raise InputError(UNSAFE_ZIP_MESSAGE)

    files, warnings, ignored = {}, [], 0
    for entry in entries:
        path = entry.filename.replace("\\", "/")
        if entry.is_dir() or SKIP_FOLDERS & set(PurePosixPath(path).parts):
            continue
        if language_of(path) is None:
            ignored += 1
            continue
        # Check the size before reading, so a "zip bomb" can't fill the memory.
        if entry.file_size > MAX_FILE_BYTES:
            warnings.append(f"{path} was skipped: it is over {MAX_FILE_BYTES // 1024} KB.")
            continue
        files[path] = decode_text(path, archive.read(entry))
    if ignored:
        warnings.append(f"{ignored} file(s) in the zip were ignored because their type isn't supported.")
    return files, warnings


def load_inputs(pasted_code: str = "", pasted_name: str = "snippet.py", pasted_requirements: str = "",
                uploads: list[tuple[str, bytes]] | None = None) -> tuple[dict[str, str], list[str]]:
    """Collect pasted code and uploaded files into {path: text}, applying every input check; raises InputError."""
    files, warnings = {}, []

    if pasted_code.strip():
        name = PurePosixPath(pasted_name.strip().replace("\\", "/")).name or "snippet.py"
        if language_of(name) in (None, "Requirements"):
            raise InputError(f"{name}: {TYPE_MESSAGE}")
        files[name] = normalize_newlines(pasted_code)
    if pasted_requirements.strip():
        files["requirements.txt"] = normalize_newlines(pasted_requirements)

    for name, data in uploads or []:
        if name.lower().endswith(".zip"):
            found, warned = read_zip(data)
            files.update(found)
            warnings += warned
        elif language_of(name) is None:
            raise InputError(f"{name}: {TYPE_MESSAGE}")
        elif len(data) > MAX_FILE_BYTES:
            warnings.append(f"{name} was skipped: it is over {MAX_FILE_BYTES // 1024} KB.")
        else:
            files[PurePosixPath(name).name] = decode_text(name, data)

    if not files:
        raise InputError("Paste code or upload files first.")
    check_limits(files)

    # Drop files that aren't really code, and stop if nothing is left.
    code_files = [name for name in files if not is_requirements(name)]
    not_code = [name for name in code_files if not looks_like_code(files[name])]
    if code_files and len(not_code) == len(code_files):
        raise InputError(NOT_CODE_MESSAGE)
    for name in not_code:
        warnings.append(f"{name} was skipped: {NOT_CODE_MESSAGE}")
        del files[name]
    return files, warnings


def check_limits(files: dict[str, str]) -> None:
    """Raise InputError if there are too many files or lines to scan at once."""
    total_lines = sum(len(text.splitlines()) for text in files.values())
    if len(files) > MAX_FILES or total_lines > MAX_TOTAL_LINES:
        raise InputError(f"{LIMIT_MESSAGE} This has {len(files)} files and {total_lines:,} lines.")


def file_summary(files: dict[str, str]) -> list[dict]:
    """Return one row per file with its language and line count, for the file list on the page."""
    return [{"File": name, "Language": language_of(name), "Lines": len(text.splitlines())}
            for name, text in sorted(files.items())]
