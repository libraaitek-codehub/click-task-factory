# Pinned to an exact image digest (harbor lint --select ALL: unpinned-image)
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

ARG BASE_COMMIT=a95004512dde4e8f0269946bb4af754382347441

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates less \
    && rm -rf /var/lib/apt/lists/*

# python-humanize/humanize at the recorded base commit (4.17.0).
RUN git clone --quiet https://github.com/python-humanize/humanize.git /app \
    && git -C /app checkout --quiet "${BASE_COMMIT}" \
    && git -C /app config user.email "task@example.com" \
    && git -C /app config user.name "task"

WORKDIR /app

RUN pip install --no-cache-dir -q --upgrade pip && pip install --no-cache-dir -q -e ".[tests]" pytest "coverage>=7.6"

# The agent works as a normal user (harbor lint --select ALL: root-agent). It owns /app, so it
# can change the library, but it cannot change Python's installed packages (no .pth or
# sitecustomize in site-packages). git must accept /app for root (verifier) and the agent.
RUN useradd -m -u 1000 agent \
    && chown -R agent:agent /app \
    && git config --system --add safe.directory /app

ENV BASE_COMMIT=${BASE_COMMIT}
