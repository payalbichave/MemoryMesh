import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from jose import jwt, JWTError
from passlib.context import CryptContext
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from .config import settings
from .database import get_db
from .models import User

password_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

_oauth_codes: dict[str, tuple[int, float]] = {}
_oauth_lock = threading.Lock()


def hash_password(password: str) -> str:
    return password_context.hash(password)


def verify_password(password: str, stored: str) -> bool:
    if not stored:
        return False
    try:
        return password_context.verify(password, stored)
    except ValueError:
        return False


def create_access_token(user_id: int) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_minutes)
    return jwt.encode({"sub": str(user_id), "exp": expire}, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def create_oauth_state(nonce: str) -> str:
    """Sign a short-lived state that is only valid together with the browser cookie holding `nonce`."""
    expire = datetime.now(timezone.utc) + timedelta(minutes=10)
    return jwt.encode(
        {"purpose": "google_oauth_state", "nonce": nonce, "exp": expire},
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )


def verify_oauth_state(state: str, browser_nonce: str | None) -> bool:
    if not browser_nonce:
        return False
    try:
        payload = jwt.decode(state, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except JWTError:
        return False
    nonce = payload.get("nonce")
    return payload.get("purpose") == "google_oauth_state" and isinstance(nonce, str) and secrets.compare_digest(nonce, browser_nonce)


def create_oauth_exchange_code(user_id: int) -> str:
    code = secrets.token_urlsafe(32)
    now = time.time()
    expires_at = now + 90
    with _oauth_lock:
        expired = [k for k, (_, exp) in _oauth_codes.items() if exp < now]
        for k in expired:
            del _oauth_codes[k]
        _oauth_codes[code] = (user_id, expires_at)
    return code


def consume_oauth_exchange_code(code: str) -> int | None:
    now = time.time()
    with _oauth_lock:
        entry = _oauth_codes.pop(code, None)
    if not entry:
        return None
    user_id, expires_at = entry
    return user_id if expires_at >= now else None


def current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    unauthorized = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired authentication token", headers={"WWW-Authenticate": "Bearer"})
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        user_id = int(payload.get("sub", ""))
    except (JWTError, ValueError):
        raise unauthorized
    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise unauthorized
    return user
