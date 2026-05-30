"""
Notification Tasks — Email (SMTP/SendGrid) and Slack alerts.
Supports branded HTML emails using firm's email_header_html / email_footer_html.
"""
from celery import shared_task
import structlog
import os
import smtplib
import ssl
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional

logger = structlog.get_logger()

# ── Email config from environment ────────────────────────────────────────────
SMTP_HOST = os.environ.get("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
SMTP_USER = os.environ.get("SMTP_USER", "")
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
SENDGRID_API_KEY = os.environ.get("SENDGRID_API_KEY", "")
EMAIL_FROM = os.environ.get("EMAIL_FROM", "noreply@reconcileai.com")


def _send_via_sendgrid(to_email: str, subject: str, html_body: str, from_name: str = "ReconcileAI") -> bool:
    """Send email via SendGrid API."""
    try:
        import httpx
        response = httpx.post(
            "https://api.sendgrid.com/v3/mail/send",
            headers={
                "Authorization": f"Bearer {SENDGRID_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "personalizations": [{"to": [{"email": to_email}]}],
                "from": {"email": EMAIL_FROM, "name": from_name},
                "subject": subject,
                "content": [{"type": "text/html", "value": html_body}],
            },
            timeout=15.0,
        )
        return response.status_code in (200, 202)
    except Exception as e:
        logger.error("sendgrid_failed", error=str(e))
        return False


def _send_via_smtp(to_email: str, subject: str, html_body: str, from_name: str = "ReconcileAI") -> bool:
    """Send email via SMTP (Gmail, Postmark, etc.)."""
    if not SMTP_USER or not SMTP_PASSWORD:
        logger.warning("smtp_not_configured", to=to_email, subject=subject)
        return False
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = f"{from_name} <{SMTP_USER}>"
        msg["To"] = to_email
        msg.attach(MIMEText(html_body, "html"))

        context = ssl.create_default_context()
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
            server.ehlo()
            server.starttls(context=context)
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.sendmail(SMTP_USER, to_email, msg.as_string())
        return True
    except Exception as e:
        logger.error("smtp_failed", error=str(e), to=to_email)
        return False


def _build_branded_html(
    subject: str,
    body_html: str,
    firm_branding: Optional[dict] = None,
) -> str:
    """Wrap body HTML in firm-branded email template."""
    primary_color = "#2563eb"
    firm_name = "ReconcileAI"
    header_html = ""
    footer_html = ""

    if firm_branding:
        primary_color = firm_branding.get("primary_color", primary_color)
        firm_name = firm_branding.get("firm_name", firm_name)
        header_html = firm_branding.get("email_header_html", "")
        footer_html = firm_branding.get("email_footer_html", "")

    default_header = f"""
    <div style="background:{primary_color};padding:20px 32px;border-radius:8px 8px 0 0;">
      <h1 style="color:#fff;margin:0;font-size:20px;font-family:sans-serif;">{firm_name}</h1>
    </div>"""

    default_footer = f"""
    <div style="background:#f8fafc;padding:16px 32px;border-top:1px solid #e2e8f0;
                border-radius:0 0 8px 8px;font-family:sans-serif;font-size:12px;color:#94a3b8;">
      <p style="margin:0;">This email was sent by {firm_name} via ReconcileAI.</p>
      <p style="margin:4px 0 0;">© {firm_name}. All rights reserved.</p>
    </div>"""

    return f"""<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0"></head>
<body style="margin:0;padding:24px;background:#f1f5f9;font-family:sans-serif;">
  <div style="max-width:600px;margin:0 auto;background:#fff;border-radius:8px;
              box-shadow:0 1px 3px rgba(0,0,0,.1);overflow:hidden;">
    {header_html or default_header}
    <div style="padding:24px 32px;">
      {body_html}
    </div>
    {footer_html or default_footer}
  </div>
</body>
</html>"""


def _dispatch_email(to_email: str, subject: str, html_body: str, from_name: str = "ReconcileAI") -> bool:
    """Try SendGrid first, fall back to SMTP, log if neither configured."""
    if SENDGRID_API_KEY:
        sent = _send_via_sendgrid(to_email, subject, html_body, from_name)
        if sent:
            logger.info("email_sent_sendgrid", to=to_email, subject=subject)
            return True

    if SMTP_USER and SMTP_PASSWORD:
        sent = _send_via_smtp(to_email, subject, html_body, from_name)
        if sent:
            logger.info("email_sent_smtp", to=to_email, subject=subject)
            return True

    # Neither configured — log for dev visibility
    logger.info("email_queued_no_provider", to=to_email, subject=subject,
                note="Set SENDGRID_API_KEY or SMTP_USER/SMTP_PASSWORD to send real emails")
    return False


# ── Celery Tasks ──────────────────────────────────────────────────────────────

@shared_task(bind=True, max_retries=3, default_retry_delay=30)
def send_email_notification(self, to_email: str, subject: str, body: str,
                            firm_branding: dict = None):
    """Send a branded email notification."""
    try:
        html_body = f"<p style='font-size:15px;color:#1e293b;line-height:1.6;'>{body}</p>"
        full_html = _build_branded_html(subject, html_body, firm_branding)
        from_name = (firm_branding or {}).get("firm_name", "ReconcileAI")
        _dispatch_email(to_email, subject, full_html, from_name)
    except Exception as exc:
        raise self.retry(exc=exc)


@shared_task(bind=True, max_retries=3, default_retry_delay=30)
def send_slack_alert(self, webhook_url: str, message: str, blocks: list = None):
    """Send Slack alert for critical exceptions."""
    import httpx
    try:
        payload = {"text": message}
        if blocks:
            payload["blocks"] = blocks
        response = httpx.post(webhook_url, json=payload, timeout=10.0)
        response.raise_for_status()
        logger.info("slack_alert_sent", message=message[:80])
    except Exception as e:
        logger.error("slack_failed", error=str(e))
        raise self.retry(exc=e)


@shared_task(bind=True, max_retries=2)
def send_client_query_email(self, client_id: str, exception_ids: list,
                             firm_branding: dict = None):
    """
    Send pre-written query email to client asking about specific exceptions.
    Looks up client contact email and exception details from DB.
    """
    from app.db.base import SessionLocal
    from app.db.models import ExceptionItem, Client, User, UserRole

    db = SessionLocal()
    try:
        client = db.query(Client).filter(Client.id == client_id).first()
        if not client:
            return

        # Find client user email
        client_user = db.query(User).filter(
            User.client_id == client_id,
            User.role == UserRole.CLIENT,
            User.is_active == True
        ).first()

        if not client_user:
            logger.warning("no_client_user_for_query", client_id=client_id)
            return

        exceptions = db.query(ExceptionItem).filter(
            ExceptionItem.id.in_(exception_ids)
        ).all()

        if not exceptions:
            return

        # Build exception list HTML
        exc_rows = ""
        for exc in exceptions:
            amount = ""
            date_str = ""
            if exc.bank_txn:
                amount = f"${abs(float(exc.bank_txn.amount)):,.2f}"
                date_str = exc.bank_txn.transaction_date.strftime("%b %d, %Y")
            elif exc.gl_txn:
                amount = f"${abs(float(exc.gl_txn.amount)):,.2f}"
                date_str = exc.gl_txn.txn_date.strftime("%b %d, %Y")

            exc_rows += f"""
            <tr>
              <td style="padding:8px 12px;border-bottom:1px solid #e2e8f0;">{date_str}</td>
              <td style="padding:8px 12px;border-bottom:1px solid #e2e8f0;">{amount}</td>
              <td style="padding:8px 12px;border-bottom:1px solid #e2e8f0;">{exc.description}</td>
            </tr>"""

        body_html = f"""
        <p style="font-size:15px;color:#1e293b;">Dear {client.name},</p>
        <p style="font-size:15px;color:#1e293b;line-height:1.6;">
          During our review of your accounts, we identified the following items that require
          your attention. Please review and provide any supporting documentation or clarification.
        </p>
        <table style="width:100%;border-collapse:collapse;margin:16px 0;font-size:14px;">
          <thead>
            <tr style="background:#f8fafc;">
              <th style="padding:10px 12px;text-align:left;border-bottom:2px solid #e2e8f0;">Date</th>
              <th style="padding:10px 12px;text-align:left;border-bottom:2px solid #e2e8f0;">Amount</th>
              <th style="padding:10px 12px;text-align:left;border-bottom:2px solid #e2e8f0;">Description</th>
            </tr>
          </thead>
          <tbody>{exc_rows}</tbody>
        </table>
        <p style="font-size:15px;color:#1e293b;line-height:1.6;">
          Please reply to this email or log in to your client portal to respond.
          If you have any questions, don't hesitate to reach out.
        </p>
        <p style="font-size:15px;color:#1e293b;">Thank you for your prompt attention.</p>"""

        full_html = _build_branded_html(
            f"Action Required: {len(exceptions)} Item(s) Need Your Review",
            body_html,
            firm_branding
        )
        from_name = (firm_branding or {}).get("firm_name", "ReconcileAI")

        _dispatch_email(
            client_user.email,
            f"Action Required: {len(exceptions)} Item(s) Need Your Review",
            full_html,
            from_name
        )

        # Mark exceptions as query sent
        for exc in exceptions:
            exc.client_query_sent = True
        db.commit()

        logger.info("client_query_sent", client_id=client_id, count=len(exceptions))
    except Exception as exc:
        db.rollback()
        raise self.retry(exc=exc)
    finally:
        db.close()


@shared_task
def notify_reconciliation_ready(run_id: str, firm_id: str):
    """
    Notify all accountants in the firm when a reconciliation package is ready for review.
    """
    from app.db.base import SessionLocal
    from app.db.models import ReconciliationRun, Client, User, Firm, FirmBranding, UserRole

    db = SessionLocal()
    try:
        run = db.query(ReconciliationRun).filter(ReconciliationRun.id == run_id).first()
        if not run:
            return

        client = db.query(Client).filter(Client.id == run.client_id).first()
        firm = db.query(Firm).filter(Firm.id == firm_id).first()
        branding = db.query(FirmBranding).filter(FirmBranding.firm_id == firm_id).first()

        firm_branding_dict = None
        if firm and branding:
            firm_branding_dict = {
                "firm_name": firm.name,
                "primary_color": branding.primary_color or "#2563eb",
                "email_header_html": branding.email_header_html,
                "email_footer_html": branding.email_footer_html,
            }

        # Notify all accountants and admins
        accountants = db.query(User).filter(
            User.firm_id == firm_id,
            User.is_active == True,
            User.can_prepare == True
        ).all()

        client_name = client.name if client else "Unknown Client"
        period = f"{run.period_start.strftime('%b %d')} – {run.period_end.strftime('%b %d, %Y')}"

        body_html = f"""
        <p style="font-size:15px;color:#1e293b;">
          A reconciliation package is ready for your review.
        </p>
        <table style="width:100%;border-collapse:collapse;margin:16px 0;font-size:14px;">
          <tr style="background:#f8fafc;">
            <td style="padding:10px 12px;font-weight:600;width:40%;">Client</td>
            <td style="padding:10px 12px;">{client_name}</td>
          </tr>
          <tr>
            <td style="padding:10px 12px;font-weight:600;">Period</td>
            <td style="padding:10px 12px;">{period}</td>
          </tr>
          <tr style="background:#f8fafc;">
            <td style="padding:10px 12px;font-weight:600;">Auto-Matched</td>
            <td style="padding:10px 12px;color:#16a34a;">{run.auto_matched_count} transactions</td>
          </tr>
          <tr>
            <td style="padding:10px 12px;font-weight:600;">Needs Review</td>
            <td style="padding:10px 12px;color:#d97706;">{run.suggested_count} suggested matches</td>
          </tr>
          <tr style="background:#f8fafc;">
            <td style="padding:10px 12px;font-weight:600;">Exceptions</td>
            <td style="padding:10px 12px;color:#dc2626;">{run.exception_count} items</td>
          </tr>
        </table>
        <p style="margin-top:20px;">
          <a href="http://localhost:3000/reconciliation/{run_id}"
             style="background:#2563eb;color:#fff;padding:10px 20px;border-radius:6px;
                    text-decoration:none;font-size:14px;font-weight:600;">
            Open Review Package →
          </a>
        </p>"""

        subject = f"Ready for Review: {client_name} ({period})"
        full_html = _build_branded_html(subject, body_html, firm_branding_dict)
        from_name = (firm_branding_dict or {}).get("firm_name", "ReconcileAI")

        for user in accountants:
            _dispatch_email(user.email, subject, full_html, from_name)

        logger.info("reconciliation_ready_notified", run_id=run_id,
                    recipients=len(accountants))
        return {"notified": len(accountants)}
    finally:
        db.close()


@shared_task
def send_anomaly_alert(alert: dict, to_email: str, firm_branding: dict = None):
    """Send an anomaly/fraud detection alert email."""
    alert_type = alert.get("type", "anomaly").replace("_", " ").title()
    amount = alert.get("amount", 0)
    description = alert.get("description", "")

    body_html = f"""
    <div style="background:#fef2f2;border-left:4px solid #dc2626;padding:16px;border-radius:4px;margin-bottom:16px;">
      <p style="margin:0;font-weight:600;color:#dc2626;font-size:16px;">⚠️ {alert_type} Detected</p>
    </div>
    <p style="font-size:15px;color:#1e293b;line-height:1.6;">{description}</p>
    <table style="width:100%;border-collapse:collapse;margin:16px 0;font-size:14px;">
      <tr style="background:#f8fafc;">
        <td style="padding:10px 12px;font-weight:600;width:40%;">Alert Type</td>
        <td style="padding:10px 12px;">{alert_type}</td>
      </tr>
      <tr>
        <td style="padding:10px 12px;font-weight:600;">Amount</td>
        <td style="padding:10px 12px;">${abs(amount):,.2f}</td>
      </tr>
      <tr style="background:#f8fafc;">
        <td style="padding:10px 12px;font-weight:600;">Transaction ID</td>
        <td style="padding:10px 12px;">{alert.get('transaction_id', 'N/A')}</td>
      </tr>
    </table>
    <p style="font-size:14px;color:#64748b;">
      Please log in to ReconcileAI to review this transaction immediately.
    </p>"""

    subject = f"🚨 ReconcileAI Alert: {alert_type}"
    full_html = _build_branded_html(subject, body_html, firm_branding)
    from_name = (firm_branding or {}).get("firm_name", "ReconcileAI")
    _dispatch_email(to_email, subject, full_html, from_name)
