/**
 * Typed REST client for ARTHA Backend (/v1).
 * Never logs credentials, tokens, or sensitive financial payloads.
 */

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_ARTHA_API_URL?.replace(/\/$/, "") || "http://127.0.0.1:8001/v1";

function resolveApiBaseUrl(): string {
  const configured =
    process.env.NEXT_PUBLIC_ARTHA_API_URL?.replace(/\/$/, "") || "http://127.0.0.1:8001/v1";
  if (typeof window === "undefined") {
    return configured;
  }
  try {
    const url = new URL(configured);
    const pageHost = window.location.hostname;
    if (
      (pageHost === "localhost" && url.hostname === "127.0.0.1") ||
      (pageHost === "127.0.0.1" && url.hostname === "localhost")
    ) {
      url.hostname = pageHost;
      return url.toString().replace(/\/$/, "");
    }
  } catch {
    // Keep configured value when it is a relative path or non-standard URL.
  }
  return configured;
}

export class ApiError extends Error {
  code: string;
  status: number;
  correlationId?: string;

  constructor(message: string, code: string, status: number, correlationId?: string) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
    this.correlationId = correlationId;
  }
}

export interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  token?: string | null;
  body?: unknown;
  formData?: FormData;
  onUnauthorized?: () => void;
  _retried?: boolean;
}

type RefreshHandler = () => Promise<string | null>;
let globalRefreshHandler: RefreshHandler | null = null;
let globalUnauthorizedHandler: (() => void) | null = null;

export function registerAuthHandlers(
  refreshHandler: RefreshHandler | null,
  unauthorizedHandler: (() => void) | null
) {
  globalRefreshHandler = refreshHandler;
  globalUnauthorizedHandler = unauthorizedHandler;
}

function readCsrfCookie(): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie.match(/(?:^|;\s*)artha_csrf_token=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : null;
}

export async function apiRequest<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = {};
  if (opts.token) {
    headers["Authorization"] = `Bearer ${opts.token}`;
  }
  const csrfToken = readCsrfCookie();
  if (csrfToken && (opts.method ?? "GET") !== "GET") {
    headers["X-CSRF-Token"] = csrfToken;
  }
  let fetchBody: BodyInit | undefined;
  if (opts.formData) {
    fetchBody = opts.formData;
  } else if (typeof FormData !== "undefined" && opts.body instanceof FormData) {
    fetchBody = opts.body;
  } else if (opts.body !== undefined) {
    headers["Content-Type"] = "application/json";
    fetchBody = JSON.stringify(opts.body);
  }

  const res = await fetch(`${resolveApiBaseUrl()}${path}`, {
    method: opts.method ?? "GET",
    headers,
    body: fetchBody,
    credentials: "include",
  });

  if (
    res.status === 401 &&
    opts.token &&
    !opts._retried &&
    globalRefreshHandler &&
    !path.startsWith("/auth/")
  ) {
    const newToken = await globalRefreshHandler();
    if (newToken) {
      return apiRequest<T>(path, { ...opts, token: newToken, _retried: true });
    }
  }

  if (res.status === 401) {
    if (opts.onUnauthorized) {
      opts.onUnauthorized();
    } else if (opts.token && globalUnauthorizedHandler && !path.startsWith("/auth/")) {
      globalUnauthorizedHandler();
    }
  }

  if (res.status === 204) {
    return undefined as T;
  }

  const text = await res.text();
  let parsed: Record<string, unknown> | null = null;
  try {
    parsed = text ? (JSON.parse(text) as Record<string, unknown>) : null;
  } catch {
    parsed = null;
  }

  if (!res.ok) {
    const errObj = (parsed?.error as Record<string, unknown> | undefined) ?? {};
    const detail = typeof parsed?.detail === "string" ? parsed.detail : undefined;
    throw new ApiError(
      String(errObj.message || detail || `Request failed (${res.status})`),
      String(errObj.code || "API_ERROR"),
      res.status,
      errObj.correlation_id ? String(errObj.correlation_id) : undefined
    );
  }

  return parsed as T;
}
