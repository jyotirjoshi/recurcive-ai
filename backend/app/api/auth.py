"""
Authentication API Endpoints
- POST /api/v1/auth/register    → Create firm + admin user
- POST /api/v1/auth/login       → Get JWT token
- GET  /api/v1/auth/me          → Get current user profile
- POST /api/v1/auth/refresh     → Refresh access token
"""
from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.orm import Session
from datetime import timedelta
from pydantic import BaseModel, EmailStr
from typing import Optional
import structlog

from app.db.base import get_db
from app.db.models import User, Firm, FirmBranding, UserRole
from app.core.security import (
    verify_password,
    get_password_hash,
    create_access_token,
    decode_token,
)
from app.core.config import settings

logger = structlog.get_logger()
router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


# ── Schemas ──────────────────────────────────────────────────────────────────

class RegisterRequest(BaseModel):
    firm_name: str
    firm_slug: str
    email: str
    password: str
    first_name: str
    last_name: str


class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    firm_id: str
    role: str
    firm_name: str
    can_prepare: bool
    can_approve: bool


class UserProfile(BaseModel):
    id: str
    email: str
    first_name: str
    last_name: str
    role: str
    firm_id: str
    firm_name: str
    firm_slug: str
    primary_color: str
    logo_url: Optional[str] = None
    can_prepare: bool
    can_approve: bool


# ── Helpers ───────────────────────────────────────────────────────────────────

def get_current_user_from_token(request: Request, db: Session = Depends(get_db)) -> User:
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid token")
    token = auth[7:]
    payload = decode_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Token expired or invalid")
    user = db.query(User).filter(User.id == payload.get("sub")).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User not found or inactive")
    return user


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.post("/register", response_model=TokenResponse, status_code=201)
async def register(req: RegisterRequest, db: Session = Depends(get_db)):
    """Register a new accounting firm with admin user."""

    # Validate slug uniqueness
    existing_firm = db.query(Firm).filter(Firm.slug == req.firm_slug).first()
    if existing_firm:
        raise HTTPException(status_code=409, detail="Firm slug already taken")

    # Check email uniqueness (system-wide for simplicity)
    existing_user = db.query(User).filter(User.email == req.email).first()
    if existing_user:
        raise HTTPException(status_code=409, detail="Email already registered")

    # Create firm
    firm = Firm(
        name=req.firm_name,
        slug=req.firm_slug,
        primary_color=settings.DEFAULT_PRIMARY_COLOR,
        plan_tier="starter",
        is_active=True,
    )
    db.add(firm)
    db.flush()  # get firm.id

    # Create branding defaults
    branding = FirmBranding(
        firm_id=firm.id,
        primary_color=settings.DEFAULT_PRIMARY_COLOR,
        secondary_color="#1e40af",
        accent_color="#10b981",
        portal_title=f"{req.firm_name} Portal",
    )
    db.add(branding)

    # Create admin user
    user = User(
        firm_id=firm.id,
        email=req.email,
        hashed_password=get_password_hash(req.password),
        first_name=req.first_name,
        last_name=req.last_name,
        role=UserRole.FIRM_ADMIN,
        can_prepare=True,
        can_approve=True,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    db.refresh(firm)

    token = create_access_token(
        {"sub": str(user.id), "firm_id": str(firm.id), "role": user.role.value}
    )

    logger.info("firm_registered", firm_id=str(firm.id), email=req.email)

    return TokenResponse(
        access_token=token,
        user_id=str(user.id),
        firm_id=str(firm.id),
        role=user.role.value,
        firm_name=firm.name,
        can_prepare=user.can_prepare,
        can_approve=user.can_approve,
    )


@router.post("/login", response_model=TokenResponse)
async def login(req: LoginRequest, db: Session = Depends(get_db)):
    """Login with email + password, returns JWT."""
    user = db.query(User).filter(User.email == req.email).first()
    if not user or not verify_password(req.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account disabled")

    firm = db.query(Firm).filter(Firm.id == user.firm_id).first()
    token = create_access_token(
        {"sub": str(user.id), "firm_id": str(firm.id), "role": user.role.value}
    )

    from datetime import datetime
    user.last_login_at = datetime.utcnow()
    db.commit()

    logger.info("user_login", user_id=str(user.id), firm_id=str(firm.id))

    return TokenResponse(
        access_token=token,
        user_id=str(user.id),
        firm_id=str(firm.id),
        role=user.role.value,
        firm_name=firm.name,
        can_prepare=user.can_prepare,
        can_approve=user.can_approve,
    )


@router.get("/me", response_model=UserProfile)
async def get_me(
    request: Request, db: Session = Depends(get_db)
):
    """Get current authenticated user profile."""
    user = get_current_user_from_token(request, db)
    firm = db.query(Firm).filter(Firm.id == user.firm_id).first()
    return UserProfile(
        id=str(user.id),
        email=user.email,
        first_name=user.first_name,
        last_name=user.last_name,
        role=user.role.value,
        firm_id=str(firm.id),
        firm_name=firm.name,
        firm_slug=firm.slug,
        primary_color=firm.primary_color or settings.DEFAULT_PRIMARY_COLOR,
        logo_url=firm.logo_url,
        can_prepare=user.can_prepare,
        can_approve=user.can_approve,
    )


@router.post("/create-user")
async def create_user(
    request: Request,
    db: Session = Depends(get_db),
):
    """Admin-only: Create additional team members."""
    current_user = get_current_user_from_token(request, db)
    if current_user.role != UserRole.FIRM_ADMIN:
        raise HTTPException(status_code=403, detail="Admin only")

    body = await request.json()
    existing = db.query(User).filter(
        User.firm_id == current_user.firm_id,
        User.email == body["email"]
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="User already exists")

    role = UserRole(body.get("role", "accountant"))
    new_user = User(
        firm_id=current_user.firm_id,
        email=body["email"],
        hashed_password=get_password_hash(body["password"]),
        first_name=body["first_name"],
        last_name=body["last_name"],
        role=role,
        can_prepare=body.get("can_prepare", True),
        can_approve=body.get("can_approve", role == UserRole.REVIEWER),
        is_active=True,
    )
    db.add(new_user)
    db.commit()
    return {"id": str(new_user.id), "email": new_user.email, "role": new_user.role.value}
