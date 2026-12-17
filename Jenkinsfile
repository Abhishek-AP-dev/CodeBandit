// CI pipeline for Code Bandit AI: install, lint, then run the unit tests.
// The tests use a fake AI client, so no API key or internet is needed for them.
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
                sh '. .venv/bin/activate && pytest tests/ -v'
            }
        }
    }
}
