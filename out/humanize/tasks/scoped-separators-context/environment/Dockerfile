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

RUN pip install --no-cache-dir -q -e ".[tests]" "coverage==7.18.0" "freezegun==1.5.5" "iniconfig==2.3.1" "markdown-it-py==4.3.0" "mdurl==0.1.2" "packaging==26.4" "pluggy==1.7.0" "py-cpuinfo2==10.1.1" "Pygments==2.21.0" "pytest-benchmark==5.3.1" "pytest-codspeed==5.0.4" "pytest-cov==7.1.0" "pytest==9.2.0" "python-dateutil==4.0.0" "rich==15.0.0" "tzdata==2026.6"

# The agent works as a normal user (harbor lint --select ALL: root-agent). It owns /app, so it
# can change the library, but it cannot change Python's installed packages (no .pth or
# sitecustomize in site-packages). git must accept /app for root (verifier) and the agent.
RUN useradd -m -u 1000 agent \
    && chown -R agent:agent /app \
    && git config --system --add safe.directory /app

ENV BASE_COMMIT=${BASE_COMMIT}
