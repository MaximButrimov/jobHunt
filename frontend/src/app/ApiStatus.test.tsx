import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ApiStatus } from "./ApiStatus";

function stubFetch(response: Response | Error) {
  const fetchMock = vi.fn(() =>
    response instanceof Error ? Promise.reject(response) : Promise.resolve(response),
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("ApiStatus", () => {
  it("shows a loading state, then the connected API version", async () => {
    const fetchMock = stubFetch(jsonResponse(200, { status: "ok", version: "0.1.0" }));

    render(<ApiStatus />);

    expect(screen.getByRole("status")).toHaveTextContent("Checking the local API");
    expect(await screen.findByText("Local API connected (version 0.1.0).")).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith("/api/v1/health", expect.anything());
  });

  it("shows the API error message from the stable error shape", async () => {
    stubFetch(
      jsonResponse(500, {
        error: { code: "internal_error", message: "An unexpected error occurred." },
      }),
    );

    render(<ApiStatus />);

    expect(await screen.findByRole("alert")).toHaveTextContent("An unexpected error occurred.");
  });

  it("rejects a response that does not match the contract", async () => {
    stubFetch(jsonResponse(200, { status: "unknown" }));

    render(<ApiStatus />);

    expect(await screen.findByRole("alert")).toHaveTextContent("Unexpected response from the API.");
  });

  it("reports when the API cannot be reached", async () => {
    stubFetch(new TypeError("Failed to fetch"));

    render(<ApiStatus />);

    expect(await screen.findByRole("alert")).toHaveTextContent("Could not reach the local API.");
  });
});
