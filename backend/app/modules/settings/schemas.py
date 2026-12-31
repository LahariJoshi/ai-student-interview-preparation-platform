from datetime import datetime
from typing import List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


ThemePreference = Literal["light", "dark", "system"]
ProfileVisibility = Literal["private", "students_only", "public"]


class AccountSettingsOut(BaseModel):
    id: UUID
    email: EmailStr
    full_name: str
    role: str
    account_status: str
    created_at: datetime
    updated_at: Optional[datetime] = None
    pending_email: Optional[str] = None
    pending_email_expires_at: Optional[datetime] = None


class AccountUpdateRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=255)


class NotificationPreferencesOut(BaseModel):
    notify_learning_recommendations: bool = True
    notify_coding_reminders: bool = True
    notify_interview_reminders: bool = True
    notify_resume_updates: bool = True
    notify_product_announcements: bool = False

    model_config = ConfigDict(from_attributes=True)


class NotificationPreferencesUpdate(BaseModel):
    notify_learning_recommendations: Optional[bool] = None
    notify_coding_reminders: Optional[bool] = None
    notify_interview_reminders: Optional[bool] = None
    notify_resume_updates: Optional[bool] = None
    notify_product_announcements: Optional[bool] = None


class NotificationDeliveryStatusOut(BaseModel):
    smtp_configured: bool
    email_delivery_available: bool
    push_delivery_available: bool = False
    note: str


class AppearancePreferencesOut(BaseModel):
    theme_preference: ThemePreference = "system"
    reduced_motion: bool = False
    high_contrast: bool = False
    compact_mode: bool = False

    model_config = ConfigDict(from_attributes=True)


class AppearancePreferencesUpdate(BaseModel):
    theme_preference: Optional[ThemePreference] = None
    reduced_motion: Optional[bool] = None
    high_contrast: Optional[bool] = None
    compact_mode: Optional[bool] = None


class PrivacyPreferencesOut(BaseModel):
    profile_visibility: ProfileVisibility = "private"
    show_personal_info: bool = False
    show_social_links: bool = True
    show_performance_stats: bool = False
    allow_ai_personalization: bool = True
    allow_analytics_sharing: bool = False

    model_config = ConfigDict(from_attributes=True)


class PrivacyPreferencesUpdate(BaseModel):
    profile_visibility: Optional[ProfileVisibility] = None
    show_personal_info: Optional[bool] = None
    show_social_links: Optional[bool] = None
    show_performance_stats: Optional[bool] = None
    allow_ai_personalization: Optional[bool] = None
    allow_analytics_sharing: Optional[bool] = None


class UserSessionOut(BaseModel):
    id: UUID
    device_label: str
    ip_address: Optional[str] = None
    created_at: datetime
    last_active_at: datetime
    expires_at: datetime
    is_current: bool = False


class SettingsOverviewResponse(BaseModel):
    account: AccountSettingsOut
    notifications: NotificationPreferencesOut
    notification_delivery: NotificationDeliveryStatusOut
    appearance: AppearancePreferencesOut
    privacy: PrivacyPreferencesOut
    sessions: List[UserSessionOut] = Field(default_factory=list)
    smtp_configured: bool = False
    dev_recovery_available: bool = False


class EmailChangeRequestPayload(BaseModel):
    new_email: EmailStr
    current_password: str = Field(..., min_length=1)


class EmailChangeConfirmPayload(BaseModel):
    token: str = Field(..., min_length=16)


class EmailChangeDevConfirmPayload(BaseModel):
    new_email: EmailStr
    current_password: str = Field(..., min_length=1)
    dev_recovery_key: str = Field(..., min_length=4)


class EmailChangeResponse(BaseModel):
    message: str
    delivery_mode: str
    pending_email: Optional[str] = None
    email: Optional[EmailStr] = None


class DeleteAccountRequest(BaseModel):
    current_password: str = Field(..., min_length=1)
    confirmation_text: str = Field(..., min_length=1)


class MessageResponse(BaseModel):
    message: str
