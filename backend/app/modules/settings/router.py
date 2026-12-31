from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.security import get_current_user
from app.db.models.settings import UserSession
from app.db.models.user import User
from app.modules.profile.services.profile_service import get_or_create_settings
from app.modules.settings.schemas import (
    AccountUpdateRequest,
    AppearancePreferencesOut,
    AppearancePreferencesUpdate,
    DeleteAccountRequest,
    EmailChangeConfirmPayload,
    EmailChangeDevConfirmPayload,
    EmailChangeRequestPayload,
    EmailChangeResponse,
    MessageResponse,
    NotificationPreferencesOut,
    NotificationPreferencesUpdate,
    PrivacyPreferencesOut,
    PrivacyPreferencesUpdate,
    SettingsOverviewResponse,
)
from app.modules.settings.services.settings_service import (
    build_settings_overview,
    confirm_email_change_dev,
    confirm_email_change_token,
    delete_user_account_safely,
    export_user_personal_data,
    list_active_sessions,
    request_email_change,
)

router = APIRouter(prefix="/settings", tags=["Settings"])


@router.get("", response_model=SettingsOverviewResponse)
async def get_my_settings(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    current_session_id = getattr(request.state, "session_id", None)
    return await build_settings_overview(db, current_user, current_session_id=current_session_id)


@router.put("/account", response_model=MessageResponse)
async def update_account_details(
    payload: AccountUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    current_user.full_name = payload.full_name.strip()
    current_user.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return {"message": "Account details updated successfully."}


@router.post("/email-change/request", response_model=EmailChangeResponse)
async def request_user_email_change(
    payload: EmailChangeRequestPayload,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    record = await request_email_change(
        db=db,
        user=current_user,
        new_email=payload.new_email,
        current_password=payload.current_password,
    )
    return EmailChangeResponse(
        message=f"Verification email sent to {record.new_email}. Please check your inbox.",
        delivery_mode="smtp",
        pending_email=record.new_email,
    )


@router.post("/email-change/confirm", response_model=EmailChangeResponse)
async def confirm_user_email_change(
    payload: EmailChangeConfirmPayload,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    updated_email = await confirm_email_change_token(db, current_user, payload.token)
    return EmailChangeResponse(
        message="Email address verified and updated successfully.",
        delivery_mode="token",
        email=updated_email,
    )


@router.post("/email-change/dev-confirm", response_model=EmailChangeResponse)
async def dev_confirm_user_email_change(
    payload: EmailChangeDevConfirmPayload,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    updated_email = await confirm_email_change_dev(
        db=db,
        user=current_user,
        new_email=payload.new_email,
        current_password=payload.current_password,
        dev_recovery_key=payload.dev_recovery_key,
    )
    return EmailChangeResponse(
        message="Email address updated via verified local development workflow.",
        delivery_mode="dev",
        email=updated_email,
    )


@router.put("/notifications", response_model=NotificationPreferencesOut)
async def update_notification_preferences(
    payload: NotificationPreferencesUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user_settings = await get_or_create_settings(db, current_user)
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(user_settings, k, v)
    await db.commit()
    await db.refresh(user_settings)
    return NotificationPreferencesOut.model_validate(user_settings)


@router.put("/appearance", response_model=AppearancePreferencesOut)
async def update_appearance_preferences(
    payload: AppearancePreferencesUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user_settings = await get_or_create_settings(db, current_user)
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(user_settings, k, v)
    await db.commit()
    await db.refresh(user_settings)
    return AppearancePreferencesOut.model_validate(user_settings)


@router.put("/privacy", response_model=PrivacyPreferencesOut)
async def update_privacy_preferences(
    payload: PrivacyPreferencesUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user_settings = await get_or_create_settings(db, current_user)
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(user_settings, k, v)
    await db.commit()
    await db.refresh(user_settings)
    return PrivacyPreferencesOut.model_validate(user_settings)


@router.get("/sessions")
async def get_my_sessions(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    current_session_id = getattr(request.state, "session_id", None)
    return await list_active_sessions(db, current_user.id, current_session_id=current_session_id)


@router.delete("/sessions/{session_id}", response_model=MessageResponse)
async def revoke_single_session(
    session_id: UUID,
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    result = await db.execute(
        update(UserSession)
        .where(
            UserSession.id == session_id,
            UserSession.user_id == current_user.id,
            UserSession.is_revoked == False,  # noqa: E712
        )
        .values(is_revoked=True, revoked_at=now)
    )
    if result.rowcount == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active session not found.",
        )
    await db.commit()

    current_session_id = getattr(request.state, "session_id", None)
    if current_session_id is not None and session_id == current_session_id:
        response.delete_cookie(
            key=settings.COOKIE_NAME,
            samesite=settings.COOKIE_SAMESITE,
            secure=settings.COOKIE_SECURE,
            domain=settings.COOKIE_DOMAIN,
        )

    return {"message": "Session revoked successfully."}


@router.post("/sessions/revoke-others", response_model=MessageResponse)
async def revoke_other_sessions(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    current_session_id = getattr(request.state, "session_id", None)
    now = datetime.now(timezone.utc)
    stmt = (
        update(UserSession)
        .where(
            UserSession.user_id == current_user.id,
            UserSession.is_revoked == False,  # noqa: E712
        )
    )
    if current_session_id is not None:
        stmt = stmt.where(UserSession.id != current_session_id)
    result = await db.execute(stmt.values(is_revoked=True, revoked_at=now))
    await db.commit()
    return {"message": f"Revoked {result.rowcount or 0} other active session(s)."}


@router.post("/sessions/logout-all", response_model=MessageResponse)
async def logout_all_sessions(
    response: Response,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    current_user.token_version = int(getattr(current_user, "token_version", 1) or 1) + 1
    current_user.updated_at = now
    await db.execute(
        update(UserSession)
        .where(
            UserSession.user_id == current_user.id,
            UserSession.is_revoked == False,  # noqa: E712
        )
        .values(is_revoked=True, revoked_at=now)
    )
    await db.commit()

    response.delete_cookie(
        key=settings.COOKIE_NAME,
        samesite=settings.COOKIE_SAMESITE,
        secure=settings.COOKIE_SECURE,
        domain=settings.COOKIE_DOMAIN,
    )
    return {"message": "Signed out from all active sessions."}


@router.get("/export")
async def download_my_data(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await export_user_personal_data(db, current_user)


@router.post("/delete-account", response_model=MessageResponse)
async def delete_my_account(
    payload: DeleteAccountRequest,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await delete_user_account_safely(
        db=db,
        user=current_user,
        current_password=payload.current_password,
        confirmation_text=payload.confirmation_text,
    )
    response.delete_cookie(
        key=settings.COOKIE_NAME,
        samesite=settings.COOKIE_SAMESITE,
        secure=settings.COOKIE_SECURE,
        domain=settings.COOKIE_DOMAIN,
    )
    return {"message": "Your account and associated records have been permanently deleted."}
