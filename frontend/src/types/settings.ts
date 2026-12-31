export type ThemePreference = "light" | "dark" | "system";
export type ProfileVisibility = "private" | "students_only" | "public";

export interface AccountSettingsInfo {
  id: string;
  email: string;
  full_name: string;
  role: string;
  account_status: string;
  created_at: string;
  updated_at?: string | null;
  pending_email?: string | null;
  pending_email_expires_at?: string | null;
}

export interface NotificationPreferences {
  notify_learning_recommendations: boolean;
  notify_coding_reminders: boolean;
  notify_interview_reminders: boolean;
  notify_resume_updates: boolean;
  notify_product_announcements: boolean;
}

export interface NotificationDeliveryStatus {
  smtp_configured: boolean;
  email_delivery_available: boolean;
  push_delivery_available: boolean;
  note: string;
}

export interface AppearancePreferences {
  theme_preference: ThemePreference;
  reduced_motion: boolean;
  high_contrast: boolean;
  compact_mode: boolean;
}

export interface PrivacyPreferences {
  profile_visibility: ProfileVisibility;
  show_personal_info: boolean;
  show_social_links: boolean;
  show_performance_stats: boolean;
  allow_ai_personalization: boolean;
  allow_analytics_sharing: boolean;
}

export interface ActiveSessionInfo {
  id: string;
  device_label: string;
  ip_address?: string | null;
  created_at: string;
  last_active_at: string;
  expires_at: string;
  is_current: boolean;
}

export interface SettingsOverviewResponse {
  account: AccountSettingsInfo;
  notifications: NotificationPreferences;
  notification_delivery: NotificationDeliveryStatus;
  appearance: AppearancePreferences;
  privacy: PrivacyPreferences;
  sessions: ActiveSessionInfo[];
  smtp_configured: boolean;
  dev_recovery_available: boolean;
}
