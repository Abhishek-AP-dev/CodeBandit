"""Runs commands inside a locked-down Docker container, so the user's code never runs directly on this computer."""

import shutil
import subprocess
import uuid

IMAGE = "codebandit-sandbox"
TIMEOUT_SECONDS = 30
NOT_AVAILABLE = "Dynamic tests skipped: Docker isn't available."
NO_IMAGE = ("Dynamic tests skipped: the sandbox image isn't built yet. "
            "Run: docker build -t codebandit-sandbox sandbox")
TIMED_OUT = f"Test run timed out after {TIMEOUT_SECONDS} seconds."

# Every rule that locks the container down. Each line is explained in the README.
SANDBOX_FLAGS = [
    "--rm",                                   # delete the container when it stops
    "--network", "none",                      # no internet and no local network
    "--read-only",                            # the container's own files can't be changed
    "--tmpfs", "/work:exec,mode=1777,size=64m",  # the only writable place: 64 MB in memory, gone afterwards
    "--cap-drop", "ALL",                      # no special Linux powers (capabilities)
    "--security-opt", "no-new-privileges",    # nothing inside can gain more rights (no sudo, no setuid)
    "--pids-limit", "64",                     # at most 64 processes, so a fork bomb can't spread
    "--memory", "512m",                       # at most 512 MB of memory
    "--cpus", "1",                            # at most one CPU core
    "--user", "1000:1000",                    # an ordinary user, never root
]


def _docker(args: list[str], timeout: int = 15) -> subprocess.CompletedProcess | None:
    """Run a docker command and return its result, or None if docker can't be started."""
    try:
        return subprocess.run(["docker", *args], capture_output=True, text=True,
                              timeout=timeout, check=False)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None


def sandbox_problem() -> str | None:
    """Return why the sandbox can't run (no Docker, Docker stopped, image not built), or None if it's ready."""
    if not shutil.which("docker"):
        return NOT_AVAILABLE
    info = _docker(["info", "--format", "{{.ServerVersion}}"])
    if info is None or info.returncode != 0:
        return NOT_AVAILABLE  # Docker is installed but its engine isn't running.
    image = _docker(["image", "inspect", IMAGE])
    if image is None or image.returncode != 0:
        return NO_IMAGE
    return None


def build_docker_command(folder: str, command: list[str], env: dict | None, name: str) -> list[str]:
    """Build the full docker run command: the sandbox rules, the read-only code mount and the command."""
    env_flags = []
    for key, value in {"HOME": "/work", "TMPDIR": "/work", **(env or {})}.items():
        env_flags += ["-e", f"{key}={value}"]
    return ["docker", "run", "--name", name, *SANDBOX_FLAGS,
            "-v", f"{folder}:/src:ro",                # the code, mounted read-only
            "-w", "/work", *env_flags, IMAGE, *command]


def run_in_sandbox(folder: str, command: list[str], env: dict | None = None) -> dict:
    """Run a command in the sandbox with the folder mounted at /src and return stdout, stderr and exit code."""
    result = {"stdout": "", "stderr": "", "exit_code": None, "timed_out": False, "skipped": False, "message": ""}
    problem = sandbox_problem()
    if problem:
        return dict(result, skipped=True, message=problem)

    # A unique name, so the container can be found and killed if it runs too long.
    name = f"codebandit-{uuid.uuid4().hex[:12]}"
    try:
        done = subprocess.run(build_docker_command(folder, command, env, name), capture_output=True,
                              text=True, timeout=TIMEOUT_SECONDS, check=False, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        # Stopping the docker client doesn't stop the container, so kill it by name.
        _docker(["kill", name])
        return dict(result, timed_out=True, message=TIMED_OUT)
    except FileNotFoundError:
        return dict(result, skipped=True, message=NOT_AVAILABLE)
    return dict(result, stdout=done.stdout, stderr=done.stderr, exit_code=done.returncode)
