# The Code Bandit AI app in a container. Run: docker compose up --build -d app
# Then open http://localhost:60011
FROM python:3.11-slim

# cppcheck is a separate program (not a pip package), so it's installed with apt.
RUN apt-get update \
    && apt-get install -y --no-install-recommends cppcheck \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 1000 --create-home appuser

WORKDIR /app
# Requirements first, so Docker can reuse this layer when only the code changes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

USER appuser
EXPOSE 8501
# 0.0.0.0 so the app is reachable from outside the container.
CMD ["streamlit", "run", "app.py", "--server.address", "0.0.0.0", "--server.port", "8501", "--server.headless", "true"]
