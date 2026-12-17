// CI pipeline for Code Bandit AI: install, lint, unit tests, prompt check, Bandit self-scan, smoke test.
// The tests use a fake AI client and a mocked sandbox, so no API key, internet or Docker is needed.
pipeline {
    agent any

    stages {
        stage('Install dependencies') {
            steps {
                sh '''
                    python3 -m venv .venv
                    . .venv/bin/activate
                    pip install --upgrade pip
                    pip install -r requirements.txt ruff
                '''
            }
        }
        stage('Lint') {
            steps {
                sh '. .venv/bin/activate && ruff check .'
            }
        }
        stage('Unit tests') {
            steps {
                sh '. .venv/bin/activate && pytest tests/ -v --ignore=tests/test_prompts.py'
            }
        }
        stage('Prompt check') {
            steps {
                sh '. .venv/bin/activate && pytest tests/test_prompts.py -v'
            }
        }
        stage('Self security scan') {
            steps {
                // Bandit checks our own code. -ll = report Medium and High only.
                // .venv and sandbox_runs are left out because they aren't our code.
                sh '. .venv/bin/activate && bandit -r . -x ./tests,./samples,./.venv,./sandbox_runs -ll'
            }
        }
        stage('Smoke test') {
            steps {
                // Start the app in the background, wait up to 30 seconds for its health check, then stop it.
                sh '''
                    . .venv/bin/activate
                    streamlit run app.py --server.headless true --server.port 8501 > streamlit.log 2>&1 &
                    APP_PID=$!
                    for i in $(seq 1 30); do
                        if python3 -c "import urllib.request,sys; sys.exit(urllib.request.urlopen('http://localhost:8501/_stcore/health').read() != b'ok')" 2>/dev/null; then
                            echo "Health check returned ok"
                            kill $APP_PID
                            exit 0
                        fi
                        sleep 1
                    done
                    cat streamlit.log
                    kill $APP_PID
                    exit 1
                '''
            }
        }
    }
}
