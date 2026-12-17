# CI pipeline (Jenkins)


Every change can be tested automatically, so a later phase can't quietly break an earlier one. You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) running.

1. Start Jenkins (the first run downloads the Jenkins image):

   ```powershell
   docker compose up --build -d jenkins
   ```

2. Open http://localhost:60012. For the first-time password, run:

   ```powershell
   docker compose exec jenkins cat /var/jenkins_home/secrets/initialAdminPassword
   ```

3. Choose **Install suggested plugins**, and create your admin user.
4. Click **New Item**, then **Pipeline**. Under **Pipeline**, choose **Pipeline script from SCM**, then **Git**. Enter your GitHub repo URL and branch, and set **Script Path** to `Jenkinsfile`.
5. Click **Build Now**. All six stages should turn green:

   | Stage | What it checks |
   |---|---|
   | Install dependencies | A fresh venv with everything in `requirements.txt`, plus ruff |
   | Lint | `ruff check .` |
   | Unit tests | `pytest tests/`, with the fake AI client and a mocked sandbox, so no key, internet or Docker is needed |
   | Prompt check | `tests/test_prompts.py`: all five `*_SYSTEM_PROMPT` constants exist, each uses ICCO, and the analysis prompt lists every catalog ID |
   | Self security scan | `bandit -r . -x ./tests,./samples,./.venv,./sandbox_runs -ll`: Code Bandit checks its own code for Medium and High issues |
   | Smoke test | Starts Streamlit in the background and checks `http://localhost:8501/_stcore/health` returns `ok` |

**Showing a red build (regression test):** in `prescan.py`, change `_keyword_is_true(node, "shell")` to `False`, which deletes the `shell=True` rule. Commit, push and **Build Now**: **Unit tests** turns red, because `test_prescan.py` expects `shell=True` to be found. Undo the change, push and build again to turn it green.

To stop Jenkins, run `docker compose down`. Your jobs are kept in the `jenkins_home` volume.


## Run the tests yourself


```powershell
pytest tests
ruff check .
```

The tests use a fake AI client, so they need no key or internet. `ruff` is the linter used by the CI pipeline. Install it with `pip install ruff`.
