import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const FRONTEND_ROOT = path.resolve(import.meta.dirname, "..");

function readSrc(relPath) {
  return fs.readFileSync(path.join(FRONTEND_ROOT, relPath), "utf8");
}

test("profile page and modular profile components exist and wire real endpoints", () => {
  const page = readSrc("src/app/profile/page.tsx");
  const header = readSrc("src/components/profile/ProfileHeaderCard.tsx");
  const personal = readSrc("src/components/profile/ProfilePersonalAcademicForm.tsx");
  const skills = readSrc("src/components/profile/ProfileSkillsCareerSection.tsx");
  const portfolio = readSrc("src/components/profile/ProfilePortfolioSection.tsx");
  const integrations = readSrc("src/components/profile/ProfileIntegrationsPanel.tsx");

  assert.match(page, /\/profile\/overview/);
  assert.match(page, /\/profile\/avatar/);
  assert.match(page, /\/profile\/public\//);
  assert.match(page, /PUT/);
  assert.match(header, /completion\.percentage/);
  assert.match(personal, /college_name/);
  assert.match(personal, /education_history/);
  assert.match(skills, /isValidHttpUrl/);
  assert.match(skills, /other_links/);
  assert.match(portfolio, /projects/);
  assert.match(portfolio, /internships/);
  assert.match(integrations, /latest_ats_score/);
  assert.match(integrations, /readiness_score/);
});

test("settings page and all 5 settings tabs exist with real persistence and protections", () => {
  const page = readSrc("src/app/settings/page.tsx");
  const account = readSrc("src/components/settings/AccountSettingsTab.tsx");
  const security = readSrc("src/components/settings/SecuritySessionsTab.tsx");
  const notifications = readSrc("src/components/settings/NotificationsTab.tsx");
  const appearance = readSrc("src/components/settings/AppearanceAccessibilityTab.tsx");
  const privacy = readSrc("src/components/settings/PrivacyAccountDataTab.tsx");

  assert.match(page, /\/settings/);
  assert.match(account, /\/settings\/email-change\/request/);
  assert.match(account, /\/settings\/email-change\/confirm/);
  assert.match(account, /\/settings\/email-change\/dev-confirm/);
  assert.match(security, /\/auth\/change-password/);
  assert.match(security, /\/settings\/sessions\/logout-all/);
  assert.match(security, /evaluatePasswordStrength/);
  assert.match(notifications, /deliveryStatus\.note/);
  assert.match(notifications, /\/settings\/notifications/);
  assert.match(appearance, /applyAppearancePreferences/);
  assert.match(appearance, /\/settings\/appearance/);
  assert.match(privacy, /\/settings\/privacy/);
  assert.match(privacy, /\/settings\/export/);
  assert.match(privacy, /DELETE MY ACCOUNT/);
  assert.match(privacy, /\/settings\/delete-account/);
});

test("ThemeContext supports light, dark, system, and accessibility classes", () => {
  const themeCtx = readSrc("src/context/ThemeContext.tsx");
  assert.match(themeCtx, /prefers-color-scheme: dark/);
  assert.match(themeCtx, /reduced-motion/);
  assert.match(themeCtx, /high-contrast/);
  assert.match(themeCtx, /compact-mode/);
});
