// panel/src/api.ts
// Thin fetch wrapper. Auth is an HttpOnly cookie set by the server, so the
// panel never sees or stores the token after login.

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

type UnauthorizedHandler = () => void;

let unauthorizedHandler: UnauthorizedHandler = () => {};

/** Called once for every 401 received from an authenticated request. */
export function setUnauthorizedHandler(handler: UnauthorizedHandler): void {
  unauthorizedHandler = handler;
}

export interface RequestOptions {
  method?: string;
  json?: unknown;
  body?: BodyInit;
  signal?: AbortSignal;
  /** When false a 401 is reported as an error without triggering the login screen (used by login itself). */
  handleUnauthorized?: boolean;
}

async function readError(res: Response): Promise<ApiError> {
  let code = "http_" + res.status;
  let message = res.statusText || "Chyba požadavku";
  try {
    const data = (await res.json()) as { error?: string; message?: string };
    if (typeof data.error === "string") code = data.error;
    if (typeof data.message === "string") message = data.message;
  } catch {
    // Non-JSON error body: keep the defaults.
  }
  return new ApiError(res.status, code, message);
}

/** Performs a request and returns the raw Response (used for SSE). Throws ApiError on non-2xx. */
export async function apiRequest(path: string, opts: RequestOptions = {}): Promise<Response> {
  const headers: Record<string, string> = {};
  let body = opts.body;
  if (opts.json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.json);
  }
  const res = await fetch(path, {
    method: opts.method ?? (body === undefined ? "GET" : "POST"),
    headers,
    body,
    signal: opts.signal,
    credentials: "same-origin",
    cache: "no-store",
  });
  if (res.ok) return res;
  if (res.status === 401 && opts.handleUnauthorized !== false) unauthorizedHandler();
  throw await readError(res);
}

export async function apiJson<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const res = await apiRequest(path, opts);
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}
