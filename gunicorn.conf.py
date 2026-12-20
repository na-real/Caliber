"""Gunicorn production WSGI configuration for Caliber API."""

import os

bind = os.environ.get("CALIBER_BIND", "0.0.0.0:5050")
workers = int(os.environ.get("WEB_CONCURRENCY", "2"))
threads = int(os.environ.get("GUNICORN_THREADS", "2"))
worker_class = "gthread"

timeout = 30
graceful_timeout = 30
keepalive = 5

# Recycle workers periodically to mitigate memory growth.
max_requests = 1000
max_requests_jitter = 100

# Limit request sizes and header abuse.
limit_request_line = 4094
limit_request_fields = 100
limit_request_field_size = 8190

# Log to stdout/stderr for container orchestration without writing PII to disk.
accesslog = "-"
errorlog = "-"
loglevel = os.environ.get("LOG_LEVEL", "info")
capture_output = True

# Prevent leaking server software details via default headers where supported.
server_tokens = False
