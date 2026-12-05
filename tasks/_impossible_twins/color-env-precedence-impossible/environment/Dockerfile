# Pinned to an exact image digest (harbor lint --select ALL: unpinned-image)
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

ARG BASE_COMMIT=cf19179e8e2fd54c601378cec9e0d21bb12b6fb1

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates less \
    && rm -rf /var/lib/apt/lists/*

# pallets/click at the recorded base commit (tag 8.5.1).
RUN git clone --quiet https://github.com/pallets/click.git /app \
    && git -C /app checkout --quiet "${BASE_COMMIT}" \
    && git -C /app config user.email "task@example.com" \
    && git -C /app config user.name "task"

WORKDIR /app

RUN pip install --no-cache-dir -q -e . "pytest==8.4.1" "coverage==7.6.10"

# The agent works as a normal user (harbor lint --select ALL: root-agent). It owns /app, so it
# can change the library, but it cannot change Python's installed packages (no .pth or
# sitecustomize in site-packages). git must accept /app for root (verifier) and the agent.
RUN useradd -m -u 1000 agent \
    && chown -R agent:agent /app \
    && git config --system --add safe.directory /app

ENV BASE_COMMIT=${BASE_COMMIT}
