import { getJson, isRecord } from "./client";

/** Mirrors `HealthResponse` in the backend OpenAPI contract. */
export interface HealthResponse {
  status: "ok";
  version: string;
}

function isHealthResponse(value: unknown): value is HealthResponse {
  return isRecord(value) && value.status === "ok" && typeof value.version === "string";
}

export function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return getJson("/health", isHealthResponse, signal);
}
