/**
 * Typed access to the backend API. All backend calls go through this module;
 * responses are untrusted until validated by the caller-supplied type guard.
 */

const API_BASE_PATH = "/api/v1";

/** One field problem from the backend's `validation_error` response. */
export interface ApiFieldError {
  location: readonly (string | number)[];
  message: string;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly fields: readonly ApiFieldError[];

  constructor(status: number, code: string, message: string, fields: ApiFieldError[] = []) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.fields = fields;
  }
}

export type TypeGuard<T> = (value: unknown) => value is T;

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isFieldError(value: unknown): value is ApiFieldError {
  return (
    isRecord(value) &&
    typeof value.message === "string" &&
    Array.isArray(value.location) &&
    value.location.every((part) => typeof part === "string" || typeof part === "number")
  );
}

function toApiError(status: number, body: unknown): ApiError {
  const error = isRecord(body) ? body.error : undefined;
  if (isRecord(error) && typeof error.code === "string" && typeof error.message === "string") {
    const fields = Array.isArray(error.fields) ? error.fields.filter(isFieldError) : [];
    return new ApiError(status, error.code, error.message, fields);
  }
  return new ApiError(status, "http_error", `Request failed with status ${String(status)}.`);
}

async function readJson(response: Response): Promise<unknown> {
  try {
    return (await response.json()) as unknown;
  } catch {
    return null;
  }
}

interface RequestOptions {
  method?: "GET" | "POST" | "PATCH";
  /** A JSON-serializable request body. */
  body?: unknown;
  signal?: AbortSignal | undefined;
}

async function request<T>(
  path: string,
  { method = "GET", body, signal }: RequestOptions,
  isExpected: TypeGuard<T>,
): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  let response: Response;
  try {
    response = await fetch(`${API_BASE_PATH}${path}`, {
      headers,
      ...(method === "GET" ? {} : { method }),
      ...(body === undefined ? {} : { body: JSON.stringify(body) }),
      ...(signal ? { signal } : {}),
    });
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === "AbortError") {
      throw cause;
    }
    throw new ApiError(0, "network_error", "Could not reach the local API.");
  }

  const responseBody = await readJson(response);
  if (!response.ok) {
    throw toApiError(response.status, responseBody);
  }
  if (!isExpected(responseBody)) {
    throw new ApiError(response.status, "invalid_response", "Unexpected response from the API.");
  }
  return responseBody;
}

export function getJson<T>(
  path: string,
  isExpected: TypeGuard<T>,
  signal?: AbortSignal,
): Promise<T> {
  return request(path, { signal }, isExpected);
}

/** Send a JSON body (or none) with a write method and validate the JSON response. */
export function sendJson<T>(
  method: "POST" | "PATCH",
  path: string,
  body: unknown,
  isExpected: TypeGuard<T>,
): Promise<T> {
  return request(path, { method, body }, isExpected);
}
