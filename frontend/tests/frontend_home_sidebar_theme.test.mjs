import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const frontendRoot = path.resolve(__dirname, "..");
const require = createRequire(path.join(frontendRoot, "package.json"));

const ts = require("typescript");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const LucideIcons = require("lucide-react");

function loadTsxModule(relPath, mocks = {}) {
  const absPath = path.join(frontendRoot, relPath);
  const source = fs.readFileSync(absPath, "utf-8");
  const compiled = ts.transpileModule(source, {
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2020,
      jsx: ts.JsxEmit.ReactJSX,
      esModuleInterop: true,
    },
  });

  const mod = { exports: {} };
  const localRequire = (specifier) => {
    if (specifier in mocks) return mocks[specifier];
    if (specifier === "react") return React;
    if (specifier === "react/jsx-runtime") return require("react/jsx-runtime");
    if (specifier === "lucide-react") return LucideIcons;
    if (specifier === "next/link") {
      return {
        __esModule: true,
        default: ({ href, children, ...rest }) =>
          React.createElement("a", { href, ...rest }, children),
      };
    }
    if (specifier === "next/navigation") {
      return mocks["next/navigation"] || { usePathname: () => "/dashboard" };
    }
    return require(specifier);
  };

  const fn = new Function("exports", "require", "module", "__filename", "__dirname", compiled.outputText);
  fn(mod.exports, localRequire, mod, absPath, path.dirname(absPath));
  return mod.exports;
}

const mockUser = {
  id: "u1",
  email: "student@college.edu",
  full_name: "Lahari Joshi",
  role: "student",
  created_at: "2026-01-01T00:00:00Z",
};

const mockAuthLoggedIn = {
  useAuth: () => ({
    user: mockUser,
    avatarUrl: null,
    isLoading: false,
    logout: async () => {},
  }),
};

const mockThemeLight = {
  useTheme: () => ({
    theme: "light",
    toggleTheme: () => {},
  }),
};

test("Sidebar excludes Home and renders exact 7 module links plus Sign Out with Collapse toggle", () => {
  const { default: Sidebar } = loadTsxModule("src/components/layout/Sidebar.tsx", {
    "@/context/AuthContext": mockAuthLoggedIn,
    "next/navigation": { usePathname: () => "/dashboard" },
  });

  const html = ReactDOMServer.renderToStaticMarkup(
    React.createElement(Sidebar, {
      isOpen: false,
      onClose: () => {},
      isCollapsed: false,
      onToggleCollapse: () => {},
    })
  );

  assert.doesNotMatch(html, /href="\/"/);
  assert.doesNotMatch(html, /aria-label="Home"/);
  assert.match(html, /aria-label="Collapse sidebar"/);
  assert.match(html, /aria-expanded="true"/);
  assert.match(html, /lg:w-72/);
  assert.match(html, /LAHARI JOSHI/);
  assert.match(html, /student@college\.edu/);
  assert.match(html, /InterviewReady/);
  assert.match(html, /href="\/dashboard"[^>]*aria-current="page"/);

  const expectedOrder = [
    "Resume Analysis",
    "Coding Practice",
    "AI Mock Interview",
    "Learning Recommendations",
    "Performance Dashboard",
    "Profile",
    "Settings",
    "Sign Out",
  ];

  let lastIndex = -1;
  for (const label of expectedOrder) {
    const idx = html.indexOf(label);
    assert.ok(idx > lastIndex, `Expected "${label}" in order after index ${lastIndex}`);
    lastIndex = idx;
  }
});

test("Sidebar renders collapsed desktop state with Expand toggle, icon-only desktop layout, and tooltips", () => {
  const { default: Sidebar } = loadTsxModule("src/components/layout/Sidebar.tsx", {
    "@/context/AuthContext": mockAuthLoggedIn,
    "next/navigation": { usePathname: () => "/coding" },
  });

  const html = ReactDOMServer.renderToStaticMarkup(
    React.createElement(Sidebar, {
      isOpen: false,
      onClose: () => {},
      isCollapsed: true,
      onToggleCollapse: () => {},
    })
  );

  assert.match(html, /aria-label="Expand sidebar"/);
  assert.match(html, /aria-expanded="false"/);
  assert.match(html, /lg:w-20/);
  assert.match(html, /title="Resume Analysis"/);
  assert.match(html, /title="Coding Practice"/);
  assert.match(html, /title="Sign Out"/);
  assert.match(html, /href="\/coding"[^>]*aria-current="page"/);
});

test("Sidebar mobile drawer renders backdrop, close button, and body scroll lock / Escape support", () => {
  const { default: Sidebar } = loadTsxModule("src/components/layout/Sidebar.tsx", {
    "@/context/AuthContext": mockAuthLoggedIn,
    "next/navigation": { usePathname: () => "/resume" },
  });

  const html = ReactDOMServer.renderToStaticMarkup(
    React.createElement(Sidebar, {
      isOpen: true,
      onClose: () => {},
      isCollapsed: true,
      onToggleCollapse: () => {},
    })
  );

  assert.match(html, /aria-label="Close Sidebar"/);
  assert.match(html, /translate-x-0/);
  assert.match(html, /bg-black\/50/);

  const sidebarSrc = fs.readFileSync(
    path.join(frontendRoot, "src/components/layout/Sidebar.tsx"),
    "utf8"
  );
  assert.match(sidebarSrc, /document\.body\.style\.overflow = "hidden"/);
  assert.match(sidebarSrc, /event\.key === "Escape"/);
  assert.match(sidebarSrc, /PanelLeftClose/);
  assert.match(sidebarSrc, /PanelLeftOpen/);
});

test("Header provides Home link outside the sidebar alongside Analytics and theme toggle", () => {
  const { default: Header } = loadTsxModule("src/components/layout/Header.tsx", {
    "@/context/AuthContext": mockAuthLoggedIn,
    "@/context/ThemeContext": mockThemeLight,
  });

  const html = ReactDOMServer.renderToStaticMarkup(
    React.createElement(Header, {
      onMenuToggle: () => {},
      isMobileMenuOpen: false,
    })
  );

  assert.match(html, /href="\/"/);
  assert.match(html, /aria-label="Home"/);
  assert.match(html, /href="\/dashboard"/);
  assert.match(html, /aria-label="Switch to Dark Mode"/);
});

test("AppLayout renders '/' standalone without sidebar and keeps shared shell for modules", () => {
  const appLayoutSrc = fs.readFileSync(
    path.join(frontendRoot, "src/components/layout/AppLayout.tsx"),
    "utf8"
  );
  assert.match(appLayoutSrc, /if \(pathname === "\/"\)/);
  assert.match(appLayoutSrc, /interviewready_sidebar_collapsed/);
  assert.match(appLayoutSrc, /isCollapsed=\{sidebarCollapsed\}/);
  assert.match(appLayoutSrc, /onToggleCollapse=\{handleToggleCollapse\}/);
  assert.match(appLayoutSrc, /dark:bg-\[#070E17\]/);
  assert.match(appLayoutSrc, /dark:text-slate-100/);
  assert.doesNotMatch(appLayoutSrc, /AUTH_SESSION_HINT_KEY/);
});

test("HomePage renders standalone layout with header theme toggle for both authenticated and unauthenticated users", () => {
  const { default: HomePageAuth } = loadTsxModule("src/app/page.tsx", {
    "@/context/AuthContext": mockAuthLoggedIn,
    "@/context/ThemeContext": mockThemeLight,
  });
  const authHtml = ReactDOMServer.renderToStaticMarkup(React.createElement(HomePageAuth));
  assert.match(authHtml, /<header\b/);
  assert.match(authHtml, /<footer\b/);
  assert.match(authHtml, /Go to Dashboard/);
  assert.match(authHtml, /aria-label="Switch to Dark Mode"/);
  assert.match(authHtml, /dark:bg-\[#111F31\]/);

  const { default: HomePageAnon } = loadTsxModule("src/app/page.tsx", {
    "@/context/AuthContext": { useAuth: () => ({ user: null, isLoading: false }) },
    "@/context/ThemeContext": mockThemeLight,
  });
  const anonHtml = ReactDOMServer.renderToStaticMarkup(React.createElement(HomePageAnon));
  assert.match(anonHtml, /<header\b/);
  assert.match(anonHtml, /<footer\b/);
  assert.match(anonHtml, /href="\/login"/);
  assert.match(anonHtml, /href="\/register"/);
  assert.match(anonHtml, /Sign In/);
  assert.match(anonHtml, /Get Started/);
  assert.match(anonHtml, /dark:bg-\[#070E17\]/);
  assert.match(anonHtml, /dark:bg-\[#0B1522\]\/90/);
  assert.match(anonHtml, /dark:bg-\[#111F31\]/);
  assert.match(anonHtml, /dark:border-\[#1E324B\]/);
  assert.match(anonHtml, /dark:bg-\[#050D18\]/);
});

test("RootLayout includes hydration-safe theme bootstrap script matching ThemeContext keys", () => {
  const layoutSrc = fs.readFileSync(path.join(frontendRoot, "src/app/layout.tsx"), "utf8");
  assert.match(layoutSrc, /suppressHydrationWarning/);
  assert.match(layoutSrc, /interviewready_appearance_v1/);
  assert.match(layoutSrc, /interviewready_theme/);
  assert.match(layoutSrc, /prefers-color-scheme: dark/);
});
