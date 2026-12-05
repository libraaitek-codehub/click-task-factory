FROM python:3.12-slim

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

ENV BASE_COMMIT=${BASE_COMMIT}
