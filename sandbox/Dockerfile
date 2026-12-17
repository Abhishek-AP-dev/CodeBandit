# Sandbox image for Code Bandit AI's dynamic tests.
# Based on the official gcc image (g++ with AddressSanitizer and UndefinedBehaviorSanitizer),
# plus python3 and pytest. Code runs as an unprivileged user, never as root.
FROM gcc:15

RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 python3-pytest \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 1000 --create-home --shell /bin/sh sandbox

USER 1000:1000
WORKDIR /work
