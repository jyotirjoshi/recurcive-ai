from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from typing import List, Dict, Any
import structlog
import httpx

from app.db.base import get_db
from app.db.models import Firm, Client
from pydantic import BaseModel

logger = structlog.get_logger()
router = APIRouter()

class WebhookSubscription(BaseModel):
    firm_id: str
    target_url: str
    events: List[str] # e.g. ["reconciliation.completed", "exception.flagged"]
    secret: str

# In a real app, this would be a DB table
SUBSCRIPTIONS = []

@router.post("/webhooks/subscribe")
async def subscribe_webhook(sub: WebhookSubscription):
    """
    Register a webhook URL to receive events (e.g. for Karbon, Canopy, Zapier).
    """
    SUBSCRIPTIONS.append(sub)
    logger.info("webhook_subscribed", url=sub.target_url, events=sub.events)
    return {"status": "success", "message": "Webhook subscribed successfully"}

async def dispatch_webhook(event_type: str, payload: Dict[str, Any]):
    """
    Dispatches a webhook to all subscribers listening for this event.
    """
    firm_id = payload.get("firm_id")
    
    # Filter subs for this firm and event
    targets = [sub for sub in SUBSCRIPTIONS if sub.firm_id == firm_id and event_type in sub.events]
    
    async with httpx.AsyncClient() as client:
        for target in targets:
            try:
                # Format payload based on integration type
                integration_type = target.get("integration_type", "custom") if isinstance(target, dict) else getattr(target, "integration_type", "custom")
                formatted_payload = _format_payload_for_integration(integration_type, event_type, payload)
                
                # Add signature header in production
                await client.post(target.target_url, json=formatted_payload, timeout=5.0)
                logger.info("webhook_dispatched", event=event_type, url=target.target_url, integration=integration_type)
            except Exception as e:
                logger.error("webhook_dispatch_failed", url=target.target_url, error=str(e))

def _format_payload_for_integration(integration_type: str, event_type: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Transforms our internal event payload into specific formats for Practice Management tools."""
    if integration_type == "slack":
        # Slack incoming webhook format
        return {
            "text": f"*{event_type}*\nClient: {payload.get('client_name', 'Unknown')}\nDetails: {payload.get('description', '')}"
        }
    elif integration_type == "karbon":
        # Karbon Work Item timeline note format
        return {
            "NoteData": {
                "Text": f"ReconcileAI Update: {event_type} - {payload.get('description', '')}"
            }
        }
    elif integration_type == "canopy":
        # Canopy generic task or note format
        return {
            "task": {
                "title": f"ReconcileAI: {event_type}",
                "description": payload.get("description", "")
            }
        }
    else:
        # Standard ReconcileAI webhook format
        return {
            "event": event_type,
            "payload": payload
        }

@router.post("/webhooks/test")
async def test_webhook(background_tasks: BackgroundTasks):
    """
    Test endpoint to fire a mock exception.flagged event.
    """
    payload = {
        "firm_id": "test_firm",
        "client_name": "Apex Tech Solutions",
        "exception_id": "exc_123",
        "description": "Amount mismatch on Invoice #2045",
        "severity": "high"
    }
    background_tasks.add_task(dispatch_webhook, "exception.flagged", payload)
    return {"status": "success", "message": "Test webhook fired in background"}
