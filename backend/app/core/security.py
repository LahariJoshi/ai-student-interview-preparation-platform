import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional, Tuple
import jwt
from fastapi import Request, HTTPException, status, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update

from app.core.config import settings
from app.core.database import get_db
from app.db.models.user import User
from app.db.models.settings import UserSession

import bcrypt

def hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    # Truncate to 72 bytes if needed per bcrypt spec
    pwd_bytes = password.encode('utf-8')[:72]
    hashed = bcrypt.hashpw(pwd_bytes, salt)
    return hashed.decode('utf-8')


def verify_password(plain_password: str, hashed_password: str) -> bool:
    pwd_bytes = plain_password.encode('utf-8')[:72]
    hash_bytes = hashed_password.encode('utf-8')
    return bcrypt.checkpw(pwd_bytes, hash_bytes)


def parse_device_label(user_agent: Optional[str]) -> str:
    """Create a concise human-readable device/browser label from a User-Agent string."""
    ua = (user_agent or "").strip()
    if not ua:
        return "Unknown client"
    ua_l = ua.lower()

    browser = "Browser"
    if "edg/" in ua_l:
        browser = "Microsoft Edge"
    elif "chrome/" in ua_l and "chromium" not in ua_l:
        browser = "Chrome"
    elif "firefox/" in ua_l:
        browser = "Firefox"
    elif "safari/" in ua_l and "chrome/" not in ua_l:
        browser = "Safari"
    elif "httpx" in ua_l or "python" in ua_l or "curl" in ua_l:
        browser = "API Client"
    elif "playwright" in ua_l:
        browser = "Playwright Browser"

    os_name = ""
    if "windows" in ua_l:
        os_name = "Windows"
    elif "mac os x" in ua_l or "macintosh" in ua_l:
        os_name = "macOS"
    elif "android" in ua_l:
        os_name = "Android"
    elif "iphone" in ua_l or "ipad" in ua_l:
        os_name = "iOS"
    elif "linux" in ua_l:
        os_name = "Linux"

    label = f"{browser} on {os_name}" if os_name else browser
    return label[:120]


def extract_token_from_request(request: Request) -> Optional[str]:
    token = request.cookies.get(settings.COOKIE_NAME)
    if not token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.split(" ", 1)[1].strip()
    return token or None


def create_access_token(
    user_id: str,
    expires_delta: Optional[timedelta] = None,
    *,
    token_version: int = 1,
    session_id: Optional[str] = None,
) -> str:
    now = datetime.now(timezone.utc)
    if expires_delta:
        expire = now + expires_delta
    else:
        expire = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)

    payload = {
        "sub": str(user_id),
        "tv": int(token_version),
        "exp": expire,
        "iat": now,
    }
    if session_id:
        payload["jti"] = str(session_id)

    encoded_jwt = jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    return encoded_jwt


async def create_user_session(
    db: AsyncSession,
    user: User,
    request: Optional[Request] = None,
) -> Tuple[UserSession, str]:
    """Persist an authenticated UserSession row and mint its bound JWT."""
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    user_agent = request.headers.get("User-Agent", "")[:512] if request else None
    client_ip = None
    if request and request.client and request.client.host:
        client_ip = str(request.client.host)[:64]

    session_record = UserSession(
        id=uuid.uuid4(),
        user_id=user.id,
        token_version=int(getattr(user, "token_version", 1) or 1),
        user_agent=user_agent,
        ip_address=client_ip,
        device_label=parse_device_label(user_agent),
        is_revoked=False,
        expires_at=expires_at,
        last_active_at=now,
        created_at=now,
    )
    db.add(session_record)
    await db.commit()
    await db.refresh(session_record)

    token = create_access_token(
        user_id=str(user.id),
        token_version=session_record.token_version,
        session_id=str(session_record.id),
    )
    return session_record, token


def _is_utc_expired(dt: Optional[datetime], now: datetime) -> bool:
    if dt is None:
        return True
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt < now


async def resolve_authenticated_user(
    request: Request,
    db: AsyncSession,
    *,
    raise_on_error: bool = True,
) -> Optional[User]:
    """Decode JWT, verify user status, token_version, and server-side session revocation."""
    token = extract_token_from_request(request)
    if not token:
        if raise_on_error:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication token missing. Please log in.",
            )
        return None

    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        user_id_str = payload.get("sub")
        if not user_id_str:
            raise ValueError("Missing subject")
        user_uuid = uuid.UUID(str(user_id_str))
    except (jwt.PyJWTError, ValueError):
        if raise_on_error:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token signature expired or invalid.",
            )
        return None

    result = await db.execute(select(User).where(User.id == user_uuid))
    user = result.scalar_one_or_none()
    if user is None:
        if raise_on_error:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account not found.",
            )
        return None

    if getattr(user, "account_status", "active") != "active":
        if raise_on_error:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account is no longer active.",
            )
        return None

    token_tv = payload.get("tv", 1)
    current_tv = int(getattr(user, "token_version", 1) or 1)
    try:
        if int(token_tv) != current_tv:
            if raise_on_error:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Session has been revoked. Please sign in again.",
                )
            return None
    except (TypeError, ValueError):
        if raise_on_error:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token version.",
            )
        return None

    jti_str = payload.get("jti")
    if jti_str:
        try:
            session_uuid = uuid.UUID(str(jti_str))
        except ValueError:
            if raise_on_error:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid session identifier.",
                )
            return None

        sess_res = await db.execute(
            select(UserSession).where(
                UserSession.id == session_uuid,
                UserSession.user_id == user.id,
            )
        )
        session_record = sess_res.scalar_one_or_none()
        now = datetime.now(timezone.utc)
        if (
            session_record is None
            or session_record.is_revoked
            or _is_utc_expired(session_record.expires_at, now)
        ):
            if raise_on_error:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Session expired or revoked. Please sign in again.",
                )
            return None

        request.state.session_id = session_record.id
        last_active = session_record.last_active_at
        if last_active and last_active.tzinfo is None:
            last_active = last_active.replace(tzinfo=timezone.utc)
        if not last_active or (now - last_active).total_seconds() >= 120:
            await db.execute(
                update(UserSession)
                .where(UserSession.id == session_record.id)
                .values(last_active_at=now)
            )
            await db.commit()
    else:
        request.state.session_id = None

    return user


async def get_current_user(
    request: Request,
    db: AsyncSession = Depends(get_db)
) -> User:
    user = await resolve_authenticated_user(request, db, raise_on_error=True)
    assert user is not None
    return user


async def require_admin(
    current_user: User = Depends(get_current_user),
) -> User:
    """
    Dependency that enforces administrator authorization.
    Verifies that the authenticated user possesses the 'admin' role.
    Raises 403 Forbidden if the user is a student or lacks administrative privileges.
    """
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required.",
        )
    return current_user
