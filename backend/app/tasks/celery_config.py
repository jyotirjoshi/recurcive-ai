"""
Celery Configuration for Async Task Processing
Handles: bank sync, matching engine, certificate generation, email notifications
"""
from celery import Celery
from celery.schedules import crontab
from app.core.config import settings

redis_url = settings.REDIS_URL

celery_app = Celery(
    "reconcileai",
    broker=redis_url,
    backend=redis_url,
    include=[
        "app.tasks.reconciliation",
        "app.tasks.sync",
        "app.tasks.notifications",
        "app.tasks.reporting",
        "app.tasks.ai_enrichment",
        "app.tasks.keepalive",
    ]
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=3600,       # 1 hour max per task
    worker_prefetch_multiplier=1,  # Fair task distribution
    result_expires=86400,          # Keep results 24 hours

    # Task routing to dedicated queues
    task_routes={
        "app.tasks.reconciliation.*": {"queue": "reconciliation"},
        "app.tasks.sync.*": {"queue": "sync"},
        "app.tasks.ai_enrichment.*": {"queue": "ai"},
        "app.tasks.notifications.*": {"queue": "notifications"},
        "app.tasks.reporting.*": {"queue": "reporting"},
    },

    # Rate limits per external API constraints
    task_annotations={
        "app.tasks.sync.sync_all_firm_clients": {"rate_limit": "10/m"},
        "app.tasks.sync.sync_single_client": {"rate_limit": "60/m"},
        "app.tasks.ai_enrichment.enrich_unmatched_transactions": {"rate_limit": "100/m"},
        "app.tasks.ai_enrichment.retrain_client_model": {"rate_limit": "5/m"},
    },

    # Retry defaults
    task_default_retry_delay=60,
    task_max_retries=3,

    # Monitoring
    worker_send_task_events=True,
    task_send_sent_event=True,

    # ── Beat Schedule (periodic tasks) ────────────────────────────────────────
    beat_schedule={
        # ── Keep-alive: ping the API every 14 min so Render free tier stays awake
        "keep-alive-ping": {
            "task": "app.tasks.keepalive.ping_self",
            "schedule": 14 * 60,   # every 14 minutes (seconds)
        },
        # Daily reconciliation scan — runs at 6 AM UTC every day
        "daily-reconciliation-scan": {
            "task": "app.tasks.reconciliation.daily_reconciliation_scan",
            "schedule": crontab(hour=6, minute=0),
        },
        # Weekly firm reports — every Monday at 7 AM UTC
        "weekly-firm-reports": {
            "task": "app.tasks.reporting.generate_all_firm_reports",
            "schedule": crontab(hour=7, minute=0, day_of_week=1),
        },
        # Weekly model retraining — every Sunday at 2 AM UTC
        "weekly-model-retrain": {
            "task": "app.tasks.ai_enrichment.retrain_all_client_models",
            "schedule": crontab(hour=2, minute=0, day_of_week=0),
        },
        # Cleanup old data — first day of each month at 3 AM UTC
        "monthly-cleanup": {
            "task": "app.tasks.reconciliation.cleanup_old_reconciliation_data",
            "schedule": crontab(hour=3, minute=0, day_of_month=1),
        },
    },
)


def get_task_info(task_id: str) -> dict:
    """Get task status and result from Celery backend."""
    result = celery_app.AsyncResult(task_id)
    return {
        "task_id": task_id,
        "status": result.status,
        "result": result.result if result.ready() else None,
        "traceback": result.traceback if result.failed() else None,
    }
