"""Synthetic log generator that emits realistic structured JSON logs.

Used to demo the AI analyzer end-to-end without needing a real workload.
Emits a mix of INFO/WARN/ERROR with controllable error spike injection
so the analyzer has anomalies to detect.
"""
import json
import os
import random
import sys
import time
import uuid
from datetime import datetime, timezone

from faker import Faker

fake = Faker()

SERVICES = ["checkout", "payments", "inventory", "auth", "search", "recommendations"]
NORMAL_MESSAGES = [
    "request processed",
    "cache hit",
    "user authenticated",
    "order created",
    "payment captured",
    "inventory updated",
    "search results returned",
]
ERROR_MESSAGES = [
    "connection timeout to upstream dependency",
    "database deadlock detected during transaction commit",
    "circuit breaker open: too many failures",
    "OOMKilled while processing batch",
    "TLS handshake failed: certificate expired",
    "rate limit exceeded for user",
    "kafka producer send failed: not enough replicas",
]


def emit_log(level: str, service: str, message: str) -> None:
    record = {
        "@timestamp": datetime.now(timezone.utc).isoformat(),
        "level": level,
        "service": service,
        "message": message,
        "trace_id": uuid.uuid4().hex,
        "span_id": uuid.uuid4().hex[:16],
        "host": fake.hostname(),
        "user_id": fake.uuid4(),
    }
    print(json.dumps(record), flush=True)


def main() -> None:
    error_rate = float(os.getenv("ERROR_RATE", "0.02"))
    spike_every_seconds = int(os.getenv("SPIKE_EVERY_SECONDS", "180"))
    spike_duration = int(os.getenv("SPIKE_DURATION_SECONDS", "30"))
    base_qps = int(os.getenv("BASE_QPS", "5"))

    spike_until = 0.0
    last_spike = time.time()

    while True:
        now = time.time()
        if now - last_spike > spike_every_seconds and now > spike_until:
            spike_until = now + spike_duration
            last_spike = now
            print(json.dumps({"meta": "spike_started", "duration": spike_duration}), file=sys.stderr, flush=True)

        in_spike = now < spike_until
        effective_error_rate = 0.6 if in_spike else error_rate
        spike_service = random.choice(SERVICES) if in_spike else None

        for _ in range(base_qps * (3 if in_spike else 1)):
            service = spike_service if in_spike and random.random() < 0.7 else random.choice(SERVICES)
            if random.random() < effective_error_rate:
                emit_log("ERROR", service, random.choice(ERROR_MESSAGES))
            elif random.random() < 0.05:
                emit_log("WARN", service, "elevated latency observed")
            else:
                emit_log("INFO", service, random.choice(NORMAL_MESSAGES))

        time.sleep(1)


if __name__ == "__main__":
    main()
