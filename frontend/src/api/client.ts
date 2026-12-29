// Central API client. Every backend call goes through apiGet/apiPost so
// that the base URL, JSON handling and error messages live in one place.

// Requests go to /api/... on the Vite dev server, which forwards them
// to FastAPI (see vite.config.ts).
const API_BASE = "/api";

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

// Turn a failed response into a short, user-safe message. FastAPI puts
// its message in "detail"; anything else gets a generic message so that
// internal errors or stack traces are never shown to the user.
async function toApiError(response: Response): Promise<ApiError> {
  let message = `Request failed (HTTP ${response.status}).`;
  try {
    const body: unknown = await response.json();
    const detail =
      typeof body === "object" && body !== null && "detail" in body
        ? (body as { detail: unknown }).detail
        : undefined;
    if (typeof detail === "string") {
      message = detail;
    } else if (Array.isArray(detail) && detail.length > 0) {
      // FastAPI request-validation errors (422): a list of {msg, ...}.
      const first = detail[0] as { msg?: unknown };
      if (typeof first?.msg === "string") message = first.msg;
    }
  } catch {
    // Body was not JSON: keep the generic message.
  }
  return new ApiError(response.status, message);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: { Accept: "application/json", ...init?.headers },
    });
  } catch {
    // Network failure: backend not running or proxy unreachable.
    throw new ApiError(0, "Cannot reach the ReceivablesOS backend.");
  }

  if (response.status === 502 || response.status === 504) {
    // The Vite proxy answers 502/504 when FastAPI is not running.
    throw new ApiError(response.status, "The ReceivablesOS backend is not running.");
  }
  if (!response.ok) {
    throw await toApiError(response);
  }
  return (await response.json()) as T;
}

export function apiGet<T>(path: string): Promise<T> {
  return request<T>(path);
}

export function apiPost<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

// Upload one file as multipart/form-data under the field name "file",
// which is what the FastAPI UploadFile endpoints expect. The browser sets
// the Content-Type (with the multipart boundary) itself.
export function apiUpload<T>(path: string, file: File): Promise<T> {
  const form = new FormData();
  form.append("file", file);
  return request<T>(path, { method: "POST", body: form });
}
