"""
Keep-Alive Task
Pings the API's /health endpoint every 14 minutes so Render's free tier
doesn't spin down the service due to inactivity.

Also pings any external URL configured via KEEPALIVE_PING_URL env var
(useful for pinging a second service like the frontend preview).
"""
import os
import httpx
import structlog
from celery import shared_task
from app.core.config import settings

logger = structlog.get_logger()


@shared_task(name="app.tasks.keepalive.ping_self", ignore_result=True)
def ping_self():
    """
    Ping the API's own /health endpoint to prevent Render free tier spin-down.
    Runs every 14 minutes via Celery beat.
    """
    # Build the self URL — use RENDER_EXTERNAL_URL if available (set by Render automatically)
    # Fall back to SELF_URL env var, then localhost
    base_url = (
        os.environ.get("RENDER_EXTERNAL_URL")          # Render sets this automatically
        or os.environ.get("SELF_URL", "")
        or "http://localhost:8000"
    )
    # Strip trailing slash
    base_url = base_url.rstrip("/")

    urls_to_ping = [f"{base_url}/health"]

    # Optional: ping additional URLs (e.g. a second Render service)
    extra = os.environ.get("KEEPALIVE_EXTRA_URLS", "")
    if extra:
        urls_to_ping.extend([u.strip() for u in extra.split(",") if u.strip()])

    results = []
    for url in urls_to_ping:
        try:
            resp = httpx.get(url, timeout=10.0, follow_redirects=True)
            results.append({"url": url, "status": resp.status_code, "ok": resp.status_code < 300})
            logger.info("keepalive_ping_ok", url=url, status=resp.status_code)
        except httpx.TimeoutException:
            results.append({"url": url, "status": "timeout", "ok": False})
            logger.warning("keepalive_ping_timeout", url=url)
        except Exception as e:
            results.append({"url": url, "status": "error", "ok": False, "error": str(e)})
            logger.warning("keepalive_ping_failed", url=url, error=str(e))

    return results
