# Dynamic tests (Docker sandbox)

Tick **Run dynamic tests** before clicking **Scan**. This actually runs code, so it's off by default and only ever happens inside the sandbox.

- **C++:** the AI writes a test driver `main()` that calls your functions with empty, very long and boundary inputs, one numbered case each. It's syntax-checked first, then compiled with `-fsanitize=address,undefined` and each case is run as its own process. That matters because the sanitizers stop at the first error, so separate runs let one crash not hide the others. If your code already has a `main()`, it's run as it is.
- **Python:** upload your `test_*.py` files (for example the filled-in `test_security.py`) together with your code. A failing test from the test-plan template becomes a finding at its finding's line.
- The results table shows every case or test, and the AI-written C++ driver is shown in an expander.

To try it: upload `samples/buffer.cpp`, `samples/buffer.hpp` and `samples/test_network.py`. You should see AddressSanitizer's `stack-buffer-overflow` at `buffer.cpp` line 10, `heap-use-after-free` at line 17, UBSan's signed overflow at line 21, and the network test failing with "Temporary failure in name resolution".

## First-time setup

Docker Desktop must be running, and the sandbox image must be built once (it downloads the gcc image, about 2 GB):

```powershell
docker build -t codebandit-sandbox sandbox
```

## The sandbox rules

They're in `SANDBOX_FLAGS` in `sandbox.py`. Every run uses `docker run` with:

| Flag | What it does |
|---|---|
| `--rm` | Deletes the container when it stops |
| `--network none` | No internet and no local network |
| `--read-only` | The container's own files can't be changed |
| `--tmpfs /work:exec,mode=1777,size=64m` | The only writable folder, 64 MB in memory, gone afterwards. `exec` lets the compiled test run there; `mode=1777` lets the non-root user write to it |
| `--cap-drop ALL` | No special Linux powers |
| `--security-opt no-new-privileges` | Nothing inside can gain more rights |
| `--pids-limit 64`, `--memory 512m`, `--cpus 1` | Limits on processes, memory and CPU |
| `--user 1000:1000` | Runs as an ordinary user, never root |
| `-v <folder>:/src:ro` | Your code, mounted read-only |

Each run has a 30-second limit; after that the container is killed and the page says "Test run timed out after 30 seconds."

## Limitations

- Docker isolation is strong but not perfect, so only run code you own and trust.
- Sanitizers only catch bugs on code paths the generated driver actually runs.
- Leak detection is off (`ASAN_OPTIONS=detect_leaks=0`), because LeakSanitizer often fails inside containers.
- The sandbox has no network, so Python tests can only use the standard library and pytest, not packages like Flask.

If Gemini is busy (error 503) or you've hit the free-tier limit (error 429), the app retries once, then switches to the local model in `auto` mode, or shows a clear message. The page always says which model answered.

## Why the sandbox doesn't run inside the app container

The sandbox needs to start Docker containers, and giving a container control of Docker is itself a security risk: it could then start any container with full access to your laptop. So when the app runs in Docker (Option B in the README), the checkbox shows "Dynamic tests skipped: Docker isn't available." Run `streamlit run app.py` on your laptop to use the sandbox.
