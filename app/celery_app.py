import os
import ssl
from dotenv import load_dotenv
from celery import Celery

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"), override=True)

REDIS_URL = os.getenv("REDIS_URL")
if not REDIS_URL:
    raise RuntimeError("REDIS_URL is missing from app/.env")

celery_app = Celery(
    "tomato_live",
    broker=REDIS_URL,
    backend=REDIS_URL,
    include=["app.workers.dispatch"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Kolkata",
    enable_utc=True,
    task_track_started=True,
    broker_connection_retry_on_startup=True,
    broker_use_ssl={"ssl_cert_reqs": ssl.CERT_REQUIRED},
    redis_backend_use_ssl={"ssl_cert_reqs": ssl.CERT_REQUIRED},
)

