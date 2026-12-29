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

function loadApiModule() {
  const absPath = path.join(frontendRoot, "src/lib/api.ts");
  const source = fs.readFileSync(absPath, "utf-8");
  const compiled = ts.transpileModule(source, {
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2020,
      esModuleInterop: true,
    },
  });
  const mod = { exports: {} };
  const fn = new Function("exports", "require", "module", "__filename", "__dirname", compiled.outputText);
  fn(mod.exports, require, mod, absPath, path.dirname(absPath));
  return mod.exports;
}

test("getApiBaseUrl aligns loopback hostnames with active browser origin", () => {
  const { getApiBaseUrl } = loadApiModule();
  const prevUrl = process.env.NEXT_PUBLIC_API_URL;
  const prevWindow = globalThis.window;

  try {
    process.env.NEXT_PUBLIC_API_URL = "http://localhost:8000/api/v1";

    globalThis.window = { location: { hostname: "127.0.0.1" } };
    assert.equal(getApiBaseUrl(), "http://127.0.0.1:8000/api/v1");

    globalThis.window = { location: { hostname: "localhost" } };
    assert.equal(getApiBaseUrl(), "http://localhost:8000/api/v1");
  } finally {
    if (prevUrl === undefined) delete process.env.NEXT_PUBLIC_API_URL;
    else process.env.NEXT_PUBLIC_API_URL = prevUrl;
    if (prevWindow === undefined) delete globalThis.window;
    else globalThis.window = prevWindow;
  }
});

test("getApiBaseUrl preserves non-loopback production URLs and fallback behavior", () => {
  const { getApiBaseUrl } = loadApiModule();
  const prevUrl = process.env.NEXT_PUBLIC_API_URL;
  const prevWindow = globalThis.window;

  try {
    process.env.NEXT_PUBLIC_API_URL = "https://api.interviewready.example/api/v1/";
    globalThis.window = { location: { hostname: "127.0.0.1" } };
    assert.equal(getApiBaseUrl(), "https://api.interviewready.example/api/v1");

    process.env.NEXT_PUBLIC_API_URL = "http://localhost:8000/api/v1";
    globalThis.window = { location: { hostname: "app.interviewready.example" } };
    assert.equal(getApiBaseUrl(), "http://localhost:8000/api/v1");

    delete process.env.NEXT_PUBLIC_API_URL;
    globalThis.window = { location: { hostname: "127.0.0.1" } };
    assert.equal(getApiBaseUrl(), "http://127.0.0.1:8000/api/v1");

    delete globalThis.window;
    assert.equal(getApiBaseUrl(), "http://localhost:8000/api/v1");
  } finally {
    if (prevUrl === undefined) delete process.env.NEXT_PUBLIC_API_URL;
    else process.env.NEXT_PUBLIC_API_URL = prevUrl;
    if (prevWindow === undefined) delete globalThis.window;
    else globalThis.window = prevWindow;
  }
});
