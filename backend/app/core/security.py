"""
Security utilities: JWT, password hashing, audit logging, HMAC verification.
"""
from datetime import datetime, timedelta
from typing import Optional, Union
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session
from app.core.config import settings
from app.db.models import User, Firm, AuditLog
import structlog
import hashlib
import hmac
import warnings

# Suppress passlib/bcrypt version detection noise (bcrypt 4.x moved __about__)
warnings.filterwarnings("ignore", message=".*error reading bcrypt version.*")
warnings.filterwarnings("ignore", category=UserWarning, module="passlib")

logger = structlog.get_logger()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + (
        expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_token(token: str) -> Optional[dict]:
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        return payload
    except JWTError:
        return None


def log_audit_event(
    db: Session,
    firm_id: str,
    user_id: str,
    action: str,
    entity_type: str,
    entity_id: str,
    before_value: Optional[dict] = None,
    after_value: Optional[dict] = None,
    ip_address: Optional[str] = None,
) -> AuditLog:
    """Immutable audit trail for SOX/GAAP compliance."""
    log = AuditLog(
        firm_id=firm_id,
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        before_value=before_value,
        after_value=after_value,
        ip_address=ip_address,
        timestamp=datetime.utcnow(),
    )
    db.add(log)
    db.commit()
    logger.info(
        "audit_event_logged",
        firm_id=firm_id,
        user_id=user_id,
        action=action,
        entity_id=entity_id,
    )
    return log


def verify_webhook_signature(payload: bytes, signature: str, secret: str) -> bool:
    """Verify HMAC-SHA256 webhook signature from Plaid / bank providers."""
    mac = hmac.new(secret.encode(), payload, hashlib.sha256)
    expected = mac.hexdigest()
    return hmac.compare_digest(expected, signature.lower())
