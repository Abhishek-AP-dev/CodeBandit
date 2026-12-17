"""Tests for inputs.py: file types, UTF-8, limits, zip slip and the "is this code?" check (Phases 5 and 6)."""

import io
import zipfile

import pytest

from inputs import InputError, file_summary, load_inputs, looks_like_code, read_zip


def make_zip(entries: dict[str, bytes]) -> bytes:
    """Build a .zip in memory from {path: content}."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def test_empty_input_is_refused():
    """Nothing pasted or uploaded gives the "paste or upload" message."""
    with pytest.raises(InputError, match="Paste code or upload files first"):
        load_inputs()


def test_wrong_file_type_is_refused():
    """A .js upload gets the supported-types message."""
    with pytest.raises(InputError, match="Only .py, .cpp"):
        load_inputs(uploads=[("app.js", b"let x = 1;")])


def test_non_utf8_file_is_refused():
    """Binary bytes that aren't UTF-8 text are refused."""
    with pytest.raises(InputError, match="isn't UTF-8"):
        load_inputs(uploads=[("app.py", b"\xff\xfe\x00bad")])


def test_too_many_lines_is_refused():
    """Over 3,000 lines in total gets the limits message."""
    with pytest.raises(InputError, match="up to 50 files or 3,000 lines"):
        load_inputs("x = 1\n" * 3001, "big.py")


def test_plain_english_is_not_code():
    """A paragraph of English is refused as not code."""
    with pytest.raises(InputError, match="doesn't look like Python or C"):
        load_inputs("Hello, please could you review my essay about cats and dogs", "essay.py")


def test_looks_like_code_accepts_python_and_cpp():
    """Real Python and C++ snippets pass the code check."""
    assert looks_like_code("def f(x):\n    return x + 1\n")
    assert looks_like_code("#include <cstring>\nint main() { char b[4]; strcpy(b, argv[1]); }")


def test_zip_slip_is_refused():
    """A zip with ../evil.py is refused as a whole."""
    with pytest.raises(InputError, match="unsafe path"):
        read_zip(make_zip({"ok.py": b"x = 1", "../evil.py": b"x = 1"}))


def test_absolute_path_in_zip_is_refused():
    """A zip entry with an absolute path is refused."""
    with pytest.raises(InputError, match="unsafe path"):
        read_zip(make_zip({"/etc/evil.py": b"x = 1"}))


def test_zip_keeps_folders_and_skips_venv_and_other_types():
    """Subfolders are kept, .venv is skipped, and unsupported files are counted in a warning."""
    files, warnings = read_zip(make_zip({
        "app/login.py": b"import os\n", "app/util.hpp": b"int f();\n", "requirements.txt": b"flask==0.12\n",
        ".venv/lib/x.py": b"x = 1\n", "README.md": b"# hi\n"}))
    assert sorted(files) == ["app/login.py", "app/util.hpp", "requirements.txt"]
    assert "1 file(s) in the zip were ignored" in warnings[0]


def test_big_file_in_zip_is_skipped():
    """A file over 200 KB inside a zip is skipped with a warning."""
    files, warnings = read_zip(make_zip({"big.py": b"x = 1\n" * 40000, "small.py": b"y = 2\n"}))
    assert list(files) == ["small.py"] and "over 200 KB" in warnings[0]


def test_file_summary_lists_language_and_lines():
    """The file list shows each file's language and line count."""
    assert file_summary({"a.py": "x\ny\n", "b.cpp": "int x;\n"}) == [
        {"File": "a.py", "Language": "Python", "Lines": 2}, {"File": "b.cpp", "Language": "C++", "Lines": 1}]
