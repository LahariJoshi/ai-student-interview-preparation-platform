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
      return (
        mocks["next/navigation"] || {
          useRouter: () => ({ push: () => {} }),
          useSearchParams: () => new URLSearchParams("token=test-token"),
          usePathname: () => "/login",
        }
      );
    }
    return require(specifier);
  };

  const fn = new Function("exports", "require", "module", "__filename", "__dirname", compiled.outputText);
  fn(mod.exports, localRequire, mod, absPath, path.dirname(absPath));
  return mod.exports;
}

test("Light theme is the default when no saved preference exists in ThemeContext and RootLayout", () => {
  const themeCtxSrc = fs.readFileSync(path.join(frontendRoot, "src/context/ThemeContext.tsx"), "utf8");
  assert.match(themeCtxSrc, /theme_preference:\s*"light"/);
  assert.match(themeCtxSrc, /initial\.theme_preference\s*=\s*"light"/);
  assert.match(themeCtxSrc, /interviewready_appearance_v1/);
  assert.match(themeCtxSrc, /interviewready_theme/);

  const layoutSrc = fs.readFileSync(path.join(frontendRoot, "src/app/layout.tsx"), "utf8");
  assert.match(layoutSrc, /var p="light"/);
  assert.match(layoutSrc, /suppressHydrationWarning/);
});

test("Only one ThemeProvider is mounted in the frontend application", () => {
  const files = [];
  function walk(dir) {
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) walk(full);
      else if (/\.(ts|tsx)$/.test(entry.name)) files.push(full);
    }
  }
  walk(path.join(frontendRoot, "src"));

  const providerRenderers = files.filter((file) => {
    const content = fs.readFileSync(file, "utf8");
    return /<ThemeProvider\b/.test(content);
  });
  assert.deepEqual(providerRenderers, [path.join(frontendRoot, "src/app/layout.tsx")]);
});

test("AuthThemeSwitcher renders Light, Dark, and System options wired to ThemeContext", () => {
  const { default: AuthThemeSwitcher } = loadTsxModule("src/components/layout/AuthThemeSwitcher.tsx", {
    "@/context/ThemeContext": {
      useTheme: () => ({
        themePreference: "light",
        setTheme: () => {},
      }),
    },
  });

  const html = ReactDOMServer.renderToStaticMarkup(React.createElement(AuthThemeSwitcher));
  assert.match(html, /role="radiogroup"/);
  assert.match(html, /aria-label="Theme preference"/);
  assert.match(html, /aria-label="Use Light theme"/);
  assert.match(html, /aria-label="Use Dark theme"/);
  assert.match(html, /aria-label="Follow system theme"/);
  assert.match(html, /Light/);
  assert.match(html, /Dark/);
  assert.match(html, /System/);
});

test("AppLayout renders AuthThemeSwitcher and Light/Dark classes on auth routes", () => {
  const appLayoutSrc = fs.readFileSync(
    path.join(frontendRoot, "src/components/layout/AppLayout.tsx"),
    "utf8"
  );
  assert.match(appLayoutSrc, /<AuthThemeSwitcher\s*\/>/);
  assert.match(appLayoutSrc, /if \(isAuthPage\)/);
  assert.match(appLayoutSrc, /bg-\[#F1F3F6\] dark:bg-\[#070E17\]/);
});

test("LoginPage supports Light and Dark themes while preserving all auth form controls", () => {
  const { default: LoginPage } = loadTsxModule("src/app/login/page.tsx", {
    "@/context/AuthContext": {
      useAuth: () => ({ login: async () => {} }),
    },
  });

  const html = ReactDOMServer.renderToStaticMarkup(React.createElement(LoginPage));
  assert.match(html, /Student Login/);
  assert.match(html, /dark:bg-\[#111F31\]/);
  assert.match(html, /dark:border-\[#1E324B\]/);
  assert.match(html, /dark:bg-\[#0B1522\]/);
  assert.match(html, /dark:text-slate-100/);
  assert.match(html, /href="\/forgot-password"/);
  assert.match(html, /href="\/register"/);
  assert.match(html, /aria-label="Show password"/);
});

test("RegisterPage supports Light and Dark themes while preserving all auth form controls", () => {
  const { default: RegisterPage } = loadTsxModule("src/app/register/page.tsx", {
    "@/context/AuthContext": {
      useAuth: () => ({ register: async () => {} }),
    },
  });

  const html = ReactDOMServer.renderToStaticMarkup(React.createElement(RegisterPage));
  assert.match(html, /Student Registration/);
  assert.match(html, /dark:bg-\[#111F31\]/);
  assert.match(html, /dark:border-\[#1E324B\]/);
  assert.match(html, /dark:bg-\[#0B1522\]/);
  assert.match(html, /dark:text-slate-100/);
  assert.match(html, /href="\/login"/);
  assert.match(html, /Register &amp; Start Preparing/);
});

test("ForgotPasswordPage and ResetPasswordPage support Light and Dark themes", () => {
  const { default: ForgotPasswordPage } = loadTsxModule("src/app/forgot-password/page.tsx", {
    "@/lib/api": { apiFetch: async () => ({}) },
  });
  const forgotHtml = ReactDOMServer.renderToStaticMarkup(React.createElement(ForgotPasswordPage));
  assert.match(forgotHtml, /Forgot Password\?/);
  assert.match(forgotHtml, /dark:bg-\[#111F31\]/);
  assert.match(forgotHtml, /dark:border-\[#1E324B\]/);
  assert.match(forgotHtml, /dark:bg-\[#0B1522\]/);

  const { default: ResetPasswordPage } = loadTsxModule("src/app/reset-password/page.tsx", {
    "@/lib/api": { apiFetch: async () => ({ valid: true }) },
  });
  const resetHtml = ReactDOMServer.renderToStaticMarkup(React.createElement(ResetPasswordPage));
  assert.match(resetHtml, /dark:bg-\[#111F31\]/);
  assert.match(resetHtml, /dark:border-\[#1E324B\]/);

  const resetSrc = fs.readFileSync(path.join(frontendRoot, "src/app/reset-password/page.tsx"), "utf8");
  assert.match(resetSrc, /Create New Password/);
  assert.match(resetSrc, /dark:bg-\[#0B1522\]/);
});
