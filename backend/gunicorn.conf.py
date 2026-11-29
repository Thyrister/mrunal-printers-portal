import multiprocessing
import os

bind = f"0.0.0.0:{os.getenv('PORT', '8000')}"
worker_class = "uvicorn.workers.UvicornWorker"
# Each worker holds its own DB pool: keep WEB_CONCURRENCY x (DB_POOL_SIZE + DB_MAX_OVERFLOW)
# below the database's max_connections.
workers = int(os.getenv("WEB_CONCURRENCY", min(4, multiprocessing.cpu_count() * 2)))
timeout = int(os.getenv("GUNICORN_TIMEOUT", "60"))
graceful_timeout = 30
keepalive = 5
# Trust X-Forwarded-* only from the load balancer / reverse proxy in front of the app.
forwarded_allow_ips = os.getenv("FORWARDED_ALLOW_IPS", "127.0.0.1")
accesslog = None
errorlog = "-"
