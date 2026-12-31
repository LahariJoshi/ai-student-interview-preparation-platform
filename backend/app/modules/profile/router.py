from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user, resolve_authenticated_user
from app.db.models.profile import Profile
from app.db.models.settings import UserSettings
from app.db.models.user import User
from app.modules.profile.schemas import (
    AvatarUploadResponse,
    ProfileOut,
    ProfileOverviewResponse,
    ProfileUpdate,
    PublicProfileResponse,
)
from app.modules.profile.services.profile_service import (
    EXTENSION_MEDIA_TYPES,
    build_profile_overview,
    compute_profile_completion,
    delete_stored_avatar,
    get_or_create_profile,
    get_profile_resume_summary,
    get_public_profile_view,
    resolve_avatar_file_path,
    save_uploaded_avatar,
    serialize_profile_out,
    update_user_profile,
)

router = APIRouter(prefix="/profile", tags=["Profile"])


@router.get("", response_model=ProfileOut)
async def get_my_profile(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    profile = await get_or_create_profile(db, current_user)
    resume_summary = await get_profile_resume_summary(db, current_user.id)
    completion = compute_profile_completion(current_user, profile, resume_summary.has_resume)
    return serialize_profile_out(current_user, profile, completion.percentage)


@router.put("", response_model=ProfileOut)
async def update_my_profile(
    payload: ProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await update_user_profile(db, current_user, payload)


@router.get("/overview", response_model=ProfileOverviewResponse)
async def get_my_profile_overview(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await build_profile_overview(db, current_user)


@router.post("/avatar", response_model=AvatarUploadResponse)
async def upload_my_avatar(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    avatar_url = await save_uploaded_avatar(db, current_user, file)
    return AvatarUploadResponse(
        avatar_url=avatar_url,
        message="Profile photograph updated successfully.",
    )


@router.delete("/avatar", response_model=ProfileOut)
async def remove_my_avatar(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    profile = await get_or_create_profile(db, current_user)
    if profile.avatar_path:
        old_path = profile.avatar_path
        profile.avatar_path = None
        await db.commit()
        await db.refresh(profile)
        delete_stored_avatar(old_path)

    resume_summary = await get_profile_resume_summary(db, current_user.id)
    completion = compute_profile_completion(current_user, profile, resume_summary.has_resume)
    return serialize_profile_out(current_user, profile, completion.percentage)


@router.get("/avatar/{user_id}")
async def serve_user_avatar(
    user_id: UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    viewer = await resolve_authenticated_user(request, db, raise_on_error=False)
    res = await db.execute(select(Profile).where(Profile.user_id == user_id))
    profile = res.scalar_one_or_none()
    if not profile or not profile.avatar_path:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Avatar not found.")

    is_owner = viewer is not None and viewer.id == user_id
    if not is_owner:
        settings_res = await db.execute(
            select(UserSettings).where(UserSettings.user_id == user_id)
        )
        target_settings = settings_res.scalar_one_or_none()
        visibility = target_settings.profile_visibility if target_settings else "private"
        if visibility == "private":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Avatar is private.")
        if visibility == "students_only" and viewer is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")

    file_path = resolve_avatar_file_path(profile.avatar_path)
    if not file_path:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Avatar file missing.")

    media_type = EXTENSION_MEDIA_TYPES.get(file_path.suffix.lower(), "application/octet-stream")
    return FileResponse(
        path=file_path,
        media_type=media_type,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@router.get("/public/{user_id}", response_model=PublicProfileResponse)
async def get_public_profile(
    user_id: UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    viewer: Optional[User] = await resolve_authenticated_user(request, db, raise_on_error=False)
    return await get_public_profile_view(db, user_id, viewer)
