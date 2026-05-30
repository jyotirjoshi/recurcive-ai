"""
Branding / White-Label API
- GET  /api/v1/branding        → Get firm branding
- PUT  /api/v1/branding        → Update firm branding
- GET  /api/v1/branding/public → Public endpoint (no auth) by firm slug
"""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
import structlog

from app.db.base import get_db
from app.db.models import Firm, FirmBranding, User
from app.core.security import decode_token

logger = structlog.get_logger()
router = APIRouter(prefix="/api/v1/branding", tags=["branding"])


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing token")
    payload = decode_token(auth[7:])
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid token")
    user = db.query(User).filter(User.id == payload.get("sub")).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User not found")
    return user


class BrandingUpdateRequest(BaseModel):
    primary_color: Optional[str] = None
    secondary_color: Optional[str] = None
    accent_color: Optional[str] = None
    logo_url: Optional[str] = None
    favicon_url: Optional[str] = None
    portal_title: Optional[str] = None
    custom_css: Optional[str] = None
    firm_name: Optional[str] = None
    email_from_name: Optional[str] = None


@router.get("")
async def get_branding(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    firm = db.query(Firm).filter(Firm.id == user.firm_id).first()
    branding = db.query(FirmBranding).filter(FirmBranding.firm_id == user.firm_id).first()

    if not branding:
        branding = FirmBranding(firm_id=str(user.firm_id))
        db.add(branding)
        db.commit()
        db.refresh(branding)

    return {
        "firm_id": str(firm.id),
        "firm_name": firm.name,
        "firm_slug": firm.slug,
        "primary_color": branding.primary_color or "#2563eb",
        "secondary_color": branding.secondary_color or "#1e40af",
        "accent_color": branding.accent_color or "#10b981",
        "logo_url": branding.logo_url,
        "favicon_url": branding.favicon_url,
        "portal_title": branding.portal_title or "Client Portal",
        "custom_css": branding.custom_css,
        "email_from_name": firm.email_from_name,
        "custom_domain": firm.custom_domain,
        "plan_tier": firm.plan_tier,
    }


@router.put("")
async def update_branding(
    req: BrandingUpdateRequest, request: Request, db: Session = Depends(get_db)
):
    user = get_current_user(request, db)
    firm = db.query(Firm).filter(Firm.id == user.firm_id).first()
    branding = db.query(FirmBranding).filter(FirmBranding.firm_id == user.firm_id).first()

    if not branding:
        branding = FirmBranding(firm_id=str(user.firm_id))
        db.add(branding)

    if req.primary_color:
        branding.primary_color = req.primary_color
        firm.primary_color = req.primary_color
    if req.secondary_color:
        branding.secondary_color = req.secondary_color
    if req.accent_color:
        branding.accent_color = req.accent_color
    if req.logo_url is not None:
        branding.logo_url = req.logo_url
        firm.logo_url = req.logo_url
    if req.favicon_url is not None:
        branding.favicon_url = req.favicon_url
    if req.portal_title:
        branding.portal_title = req.portal_title
    if req.custom_css is not None:
        branding.custom_css = req.custom_css
    if req.firm_name:
        firm.name = req.firm_name
    if req.email_from_name:
        firm.email_from_name = req.email_from_name

    db.commit()
    logger.info("branding_updated", firm_id=str(user.firm_id))
    return {"status": "updated"}


@router.get("/public/{slug}")
async def get_public_branding(slug: str, db: Session = Depends(get_db)):
    """No-auth endpoint: returns branding for a firm slug (for white-label login pages)."""
    firm = db.query(Firm).filter(Firm.slug == slug, Firm.is_active == True).first()
    if not firm:
        raise HTTPException(status_code=404, detail="Firm not found")

    branding = db.query(FirmBranding).filter(FirmBranding.firm_id == firm.id).first()
    return {
        "firm_name": firm.name,
        "primary_color": (branding.primary_color if branding else firm.primary_color) or "#2563eb",
        "secondary_color": (branding.secondary_color if branding else "#1e40af"),
        "accent_color": (branding.accent_color if branding else "#10b981"),
        "logo_url": (branding.logo_url if branding else firm.logo_url),
        "portal_title": (branding.portal_title if branding else "Client Portal"),
    }
