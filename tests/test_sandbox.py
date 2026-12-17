"""Tests for sandbox.py: the docker run rules, and what happens without Docker or when a run is too slow."""

import subprocess
from types import SimpleNamespace

import sandbox

REQUIRED_RULES = ["--rm", "--network none", "--read-only", "--cap-drop ALL", "--security-opt no-new-privileges",
                  "--pids-limit 64", "--memory 512m", "--cpus 1", "--user 1000:1000"]


def test_docker_command_has_every_sandbox_rule():
    """The docker run command contains every lock-down flag, a read-only /src mount and the image."""
    command = sandbox.build_docker_command("C:/code", ["sh", "-c", "true"], {"A": "1"}, "box")
    joined = " ".join(command)
    for rule in REQUIRED_RULES:
        assert rule in joined, rule
    assert "--tmpfs /work:" in joined
    assert "C:/code:/src:ro" in command
    assert "A=1" in command
    assert command[-4:] == [sandbox.IMAGE, "sh", "-c", "true"]


def test_no_docker_gives_skipped_result(monkeypatch):
    """Without Docker the result says dynamic tests were skipped, and nothing is run."""
    monkeypatch.setattr(sandbox.shutil, "which", lambda name: None)
    result = sandbox.run_in_sandbox("C:/code", ["true"])
    assert result["skipped"] and result["message"] == "Dynamic tests skipped: Docker isn't available."


def test_missing_image_says_how_to_build_it(monkeypatch):
    """With Docker running but no image, the message gives the docker build command."""
    monkeypatch.setattr(sandbox.shutil, "which", lambda name: "docker")
    monkeypatch.setattr(sandbox, "_docker", lambda args, timeout=15: SimpleNamespace(
        returncode=0 if args[0] == "info" else 1))
    assert "docker build -t codebandit-sandbox sandbox" in sandbox.sandbox_problem()


def test_slow_run_is_killed(monkeypatch):
    """A run past the time limit kills the container by name and reports the timeout."""
    killed = []
    monkeypatch.setattr(sandbox, "sandbox_problem", lambda: None)
    monkeypatch.setattr(sandbox, "_docker", lambda args, timeout=15: killed.append(args))

    def too_slow(*args, **kwargs):
        """Pretend docker run took longer than the limit."""
        raise subprocess.TimeoutExpired(args[0], kwargs["timeout"])
    monkeypatch.setattr(sandbox.subprocess, "run", too_slow)

    result = sandbox.run_in_sandbox("C:/code", ["sleep", "60"])
    assert result["timed_out"] and result["message"] == "Test run timed out after 30 seconds."
    assert killed[0][0] == "kill" and killed[0][1].startswith("codebandit-")
