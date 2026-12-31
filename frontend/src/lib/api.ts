export class ApiError extends Error {
  status: number;
  detail?: unknown;

  constructor(message: string, status: number, detail?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

const LOOPBACK_HOSTS = new Set(["localhost", "127.0.0.1"]);

/**
 * Resolve the backend API base URL, aligning local loopback hostnames
 * (`localhost` vs `127.0.0.1`) with the active browser origin so SameSite=Lax
 * HTTP-only auth cookies remain same-site in local development.
 */
export function getApiBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_API_URL ? process.env.NEXT_PUBLIC_API_URL.trim() : "";
  if (configured) {
    if (typeof window !== "undefined") {
      try {
        const parsed = new URL(configured);
        const browserHost = window.location.hostname;
        if (
          LOOPBACK_HOSTS.has(parsed.hostname) &&
          LOOPBACK_HOSTS.has(browserHost) &&
          parsed.hostname !== browserHost
        ) {
          parsed.hostname = browserHost;
          return parsed.toString().replace(/\/+$/, "");
        }
      } catch {
        // Preserve relative or non-URL configured paths as-is
      }
    }
    return configured.replace(/\/+$/, "");
  }
  if (typeof window !== "undefined") {
    const host = window.location.hostname || "localhost";
    return `http://${host}:8000/api/v1`;
  }
  return "http://localhost:8000/api/v1";
}

export async function apiFetch<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const defaultHeaders: Record<string, string> = {
    "Content-Type": "application/json",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
  };

  const config: RequestInit = {
    cache: "no-store",
    ...options,
    headers: {
      ...defaultHeaders,
      ...options.headers,
    },
    // Crucial: Automatically sends/receives HTTP-Only cookies across requests
    credentials: "include",
  };

  const response = await fetch(`${getApiBaseUrl()}${endpoint}`, config);

  let rawText = "";
  try {
    rawText = await response.text();
  } catch {
    rawText = "";
  }

  let parsedBody: any = null;
  let hasValidJson = false;
  if (rawText.trim().length > 0) {
    try {
      parsedBody = JSON.parse(rawText);
      hasValidJson = true;
    } catch {
      hasValidJson = false;
    }
  }

  if (!response.ok) {
    let errorMessage = response.statusText || `Request failed with status ${response.status}.`;
    if (hasValidJson && parsedBody && typeof parsedBody === "object" && "detail" in parsedBody && parsedBody.detail) {
      if (typeof parsedBody.detail === "string") {
        errorMessage = parsedBody.detail;
      } else if (Array.isArray(parsedBody.detail)) {
        const formatted = parsedBody.detail
          .map((item: unknown) => {
            if (typeof item === "string") return item;
            if (item && typeof item === "object") {
              const obj = item as { msg?: unknown; loc?: unknown };
              const msg = typeof obj.msg === "string" ? obj.msg : "";
              const loc = Array.isArray(obj.loc)
                ? obj.loc
                    .filter(
                      (part: unknown): part is string | number =>
                        (typeof part === "string" || typeof part === "number") && part !== "body"
                    )
                    .join(".")
                : "";
              if (loc && msg) return `${loc}: ${msg}`;
              if (msg) return msg;
            }
            return JSON.stringify(item);
          })
          .filter(Boolean)
          .join("; ");
        errorMessage = formatted || JSON.stringify(parsedBody.detail);
      } else {
        errorMessage = JSON.stringify(parsedBody.detail);
      }
    }
    throw new ApiError(errorMessage, response.status, hasValidJson ? parsedBody : undefined);
  }

  if (rawText.trim().length === 0) {
    return null as T;
  }

  if (!hasValidJson) {
    throw new ApiError("Invalid JSON response received from server.", response.status);
  }

  return parsedBody as T;
}

export async function apiUpload<T>(endpoint: string, formData: FormData): Promise<T> {
  const response = await fetch(`${getApiBaseUrl()}${endpoint}`, {
    method: "POST",
    body: formData,
    credentials: "include",
    cache: "no-store",
  });

  const rawText = await response.text().catch(() => "");
  let parsedBody: any = null;
  let hasValidJson = false;
  if (rawText.trim().length > 0) {
    try {
      parsedBody = JSON.parse(rawText);
      hasValidJson = true;
    } catch {
      hasValidJson = false;
    }
  }

  if (!response.ok) {
    let errorMessage = response.statusText || `Upload failed with status ${response.status}.`;
    if (hasValidJson && parsedBody && typeof parsedBody === "object" && "detail" in parsedBody) {
      if (typeof parsedBody.detail === "string") {
        errorMessage = parsedBody.detail;
      } else {
        errorMessage = JSON.stringify(parsedBody.detail);
      }
    }
    throw new ApiError(errorMessage, response.status, hasValidJson ? parsedBody : undefined);
  }

  return parsedBody as T;
}
