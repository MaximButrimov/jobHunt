import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { CandidateFact, CandidateProfile } from "../../lib/api/candidateProfile";
import { CandidateProfileView } from "./CandidateProfileView";

// Synthetic data only.
const PROFILE: CandidateProfile = {
  id: "00000000-0000-7000-8000-000000000001",
  display_name: "My profile",
  headline: "Synthetic analyst",
  created_at: "2026-01-15T09:30:00Z",
  updated_at: "2026-01-15T09:30:00Z",
};

const VERIFIED_SKILL: CandidateFact = {
  id: "00000000-0000-7000-8000-0000000000f1",
  details: { kind: "skill", name: "Synthetic SQL", proficiency: "advanced" },
  provenance: { source: "user_entered" },
  verification_status: "verified",
  verified_at: "2026-01-15T09:31:00Z",
  created_at: "2026-01-15T09:31:00Z",
  updated_at: "2026-01-15T09:31:00Z",
};

const IMPORTED_LANGUAGE: CandidateFact = {
  id: "00000000-0000-7000-8000-0000000000f2",
  details: { kind: "language", code: "es", proficiency: "native" },
  provenance: { source: "document_import", reference: "synthetic-cv.pdf" },
  verification_status: "unverified",
  verified_at: null,
  created_at: "2026-01-15T09:32:00Z",
  updated_at: "2026-01-15T09:32:00Z",
};

const NOT_FOUND = {
  status: 404,
  body: { error: { code: "not_found", message: "Candidate profile not found." } },
};

interface Reply {
  status: number;
  body: unknown;
}

interface SentRequest {
  method: string;
  path: string;
  body: unknown;
}

/** A fake local API: replies by "METHOD /path" and records every request. */
function fakeApi(routes: Record<string, Reply | ((body: unknown) => Reply) | Error>) {
  const requests: SentRequest[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((input: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      const path = input.replace(/^\/api\/v1/, "");
      const body = typeof init?.body === "string" ? (JSON.parse(init.body) as unknown) : undefined;
      requests.push({ method, path, body });
      const route = routes[`${method} ${path}`];
      if (route === undefined) {
        return Promise.reject(new Error(`Unexpected request: ${method} ${path}`));
      }
      if (route instanceof Error) {
        return Promise.reject(route);
      }
      const reply = typeof route === "function" ? route(body) : route;
      return Promise.resolve(
        new Response(JSON.stringify(reply.body), {
          status: reply.status,
          headers: { "Content-Type": "application/json" },
        }),
      );
    }),
  );
  return requests;
}

function loaded(facts: CandidateFact[] = [VERIFIED_SKILL, IMPORTED_LANGUAGE]) {
  return {
    "GET /candidate-profile": { status: 200, body: PROFILE },
    "GET /candidate-profile/facts": { status: 200, body: { facts } },
  };
}

function change(element: HTMLElement, value: string) {
  fireEvent.change(element, { target: { value } });
}

async function renderLoaded() {
  render(<CandidateProfileView />);
  await screen.findByRole("heading", { name: PROFILE.display_name });
}

function factItems() {
  return within(screen.getByRole("list")).getAllByRole("listitem");
}

describe("CandidateProfileView: loading", () => {
  it("shows a loading state, then the profile and its facts with verification state", async () => {
    const requests = fakeApi(loaded());

    render(<CandidateProfileView />);

    expect(screen.getByRole("status")).toHaveTextContent("Loading your profile");
    expect(await screen.findByRole("heading", { name: "My profile" })).toBeInTheDocument();
    expect(screen.getByText("Synthetic analyst")).toBeInTheDocument();
    const [skill, language] = factItems();
    expect(skill).toHaveTextContent("Skill");
    expect(skill).toHaveTextContent("Synthetic SQL (Advanced)");
    expect(skill).toHaveTextContent("Verified");
    expect(skill).toHaveTextContent("Entered by you");
    expect(language).toHaveTextContent("Language");
    expect(language).toHaveTextContent("Not verified");
    expect(language).toHaveTextContent("Imported from synthetic-cv.pdf");
    expect(requests.map((request) => `${request.method} ${request.path}`)).toEqual([
      "GET /candidate-profile",
      "GET /candidate-profile/facts",
    ]);
  });

  it("shows an empty state when the profile has no facts", async () => {
    fakeApi(loaded([]));

    await renderLoaded();

    expect(screen.getByText(/No facts yet/)).toBeInTheDocument();
    expect(screen.queryByRole("list")).not.toBeInTheDocument();
  });

  it("offers to create a missing profile, then shows it", async () => {
    const requests = fakeApi({
      "GET /candidate-profile": NOT_FOUND,
      "GET /candidate-profile/facts": NOT_FOUND,
      "POST /candidate-profile": { status: 201, body: { ...PROFILE, headline: null } },
    });

    render(<CandidateProfileView />);
    fireEvent.click(await screen.findByRole("button", { name: "Create profile" }));

    expect(await screen.findByRole("heading", { name: "My profile" })).toBeInTheDocument();
    expect(screen.getByText("No headline yet.")).toBeInTheDocument();
    expect(screen.getByText(/No facts yet/)).toBeInTheDocument();
    expect(requests.at(-1)).toEqual({
      method: "POST",
      path: "/candidate-profile",
      body: undefined,
    });
  });

  it("shows the API error message when loading fails", async () => {
    fakeApi({
      "GET /candidate-profile": {
        status: 500,
        body: { error: { code: "internal_error", message: "An unexpected error occurred." } },
      },
      "GET /candidate-profile/facts": { status: 200, body: { facts: [] } },
    });

    render(<CandidateProfileView />);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Could not load your profile: An unexpected error occurred.",
    );
  });

  it("reports an unreachable API", async () => {
    fakeApi({
      "GET /candidate-profile": new TypeError("Failed to fetch"),
      "GET /candidate-profile/facts": new TypeError("Failed to fetch"),
    });

    render(<CandidateProfileView />);

    expect(await screen.findByRole("alert")).toHaveTextContent("Could not reach the local API.");
  });

  it("rejects facts that do not match the API contract", async () => {
    fakeApi({
      ...loaded(),
      "GET /candidate-profile/facts": {
        status: 200,
        body: { facts: [{ ...VERIFIED_SKILL, details: { kind: "salary" } }] },
      },
    });

    render(<CandidateProfileView />);

    expect(await screen.findByRole("alert")).toHaveTextContent("Unexpected response from the API.");
  });
});

describe("CandidateProfileView: editing the profile", () => {
  it("saves a new display name and clears the headline", async () => {
    const requests = fakeApi({
      ...loaded(),
      "PATCH /candidate-profile": {
        status: 200,
        body: { ...PROFILE, display_name: "Alex Example", headline: null },
      },
    });
    await renderLoaded();

    fireEvent.click(screen.getByRole("button", { name: "Edit profile" }));
    change(screen.getByLabelText("Display name"), "  Alex Example ");
    change(screen.getByLabelText("Headline"), "   ");
    fireEvent.click(screen.getByRole("button", { name: "Save profile" }));

    expect(await screen.findByRole("heading", { name: "Alex Example" })).toBeInTheDocument();
    expect(screen.getByText("No headline yet.")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Profile saved.");
    expect(requests.at(-1)).toEqual({
      method: "PATCH",
      path: "/candidate-profile",
      body: { display_name: "Alex Example", headline: null },
    });
  });

  it("requires a display name before sending anything", async () => {
    const requests = fakeApi(loaded());
    await renderLoaded();

    fireEvent.click(screen.getByRole("button", { name: "Edit profile" }));
    const displayName = screen.getByLabelText("Display name");
    change(displayName, " ");
    fireEvent.click(screen.getByRole("button", { name: "Save profile" }));

    expect(displayName).toHaveAttribute("aria-invalid", "true");
    expect(displayName).toHaveAccessibleDescription("Display name is required.");
    expect(screen.getByRole("alert")).toHaveTextContent("Fix the highlighted fields.");
    expect(requests).toHaveLength(2);
  });

  it("shows a backend validation error on its field", async () => {
    fakeApi({
      ...loaded(),
      "PATCH /candidate-profile": {
        status: 422,
        body: {
          error: {
            code: "validation_error",
            message: "Request validation failed.",
            fields: [
              {
                location: ["body", "headline"],
                message: "Value error, headline must be at most 200 characters",
              },
            ],
          },
        },
      },
    });
    await renderLoaded();

    fireEvent.click(screen.getByRole("button", { name: "Edit profile" }));
    fireEvent.click(screen.getByRole("button", { name: "Save profile" }));

    const headline = await screen.findByLabelText("Headline");
    expect(await screen.findByRole("alert")).toHaveTextContent("Fix the highlighted fields.");
    expect(headline).toHaveAttribute("aria-invalid", "true");
    expect(headline).toHaveAccessibleDescription(
      "Optional. Leave empty to remove it. Headline must be at most 200 characters",
    );
  });

  it("cancels an edit without saving", async () => {
    const requests = fakeApi(loaded());
    await renderLoaded();

    fireEvent.click(screen.getByRole("button", { name: "Edit profile" }));
    change(screen.getByLabelText("Display name"), "Discarded");
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

    expect(screen.getByRole("heading", { name: "My profile" })).toBeInTheDocument();
    expect(requests).toHaveLength(2);
  });
});

describe("CandidateProfileView: adding facts", () => {
  it("adds a user-entered fact, which is shown as verified", async () => {
    const added: CandidateFact = {
      ...VERIFIED_SKILL,
      id: "00000000-0000-7000-8000-0000000000f3",
      details: { kind: "skill", name: "Python", proficiency: null },
    };
    const requests = fakeApi({
      ...loaded([]),
      "POST /candidate-profile/facts": { status: 201, body: added },
    });
    await renderLoaded();

    change(screen.getByLabelText("Skill"), " Python ");
    fireEvent.click(screen.getByRole("button", { name: "Add fact" }));

    expect(await screen.findByText("Fact added.")).toBeInTheDocument();
    const [item] = factItems();
    expect(item).toHaveTextContent("Python");
    expect(item).toHaveTextContent("Verified");
    expect(screen.getByLabelText("Skill")).toHaveValue("");
    expect(requests.at(-1)?.body).toEqual({
      details: { kind: "skill", name: "Python", proficiency: null },
      provenance: { source: "user_entered" },
    });
  });

  it("adds an imported fact, which needs verifying and names its source", async () => {
    const requests = fakeApi({
      ...loaded([]),
      "POST /candidate-profile/facts": { status: 201, body: IMPORTED_LANGUAGE },
    });
    await renderLoaded();

    change(screen.getByLabelText("Kind"), "language");
    change(screen.getByLabelText("Language code"), "ES");
    change(screen.getByLabelText("Proficiency"), "native");
    fireEvent.click(screen.getByLabelText("Taken from a document (needs verifying)"));
    fireEvent.click(screen.getByRole("button", { name: "Add fact" }));

    const reference = screen.getByLabelText("Source document");
    expect(reference).toHaveAccessibleDescription(
      "The document's name, such as cv.pdf. Its content is not stored. Source document is required.",
    );
    expect(requests).toHaveLength(2);

    change(reference, "synthetic-cv.pdf");
    fireEvent.click(screen.getByRole("button", { name: "Add fact" }));

    expect(await screen.findByText("Fact added.")).toBeInTheDocument();
    expect(factItems()[0]).toHaveTextContent("Not verified");
    expect(requests.at(-1)?.body).toEqual({
      details: { kind: "language", code: "es", proficiency: "native" },
      provenance: { source: "document_import", reference: "synthetic-cv.pdf" },
    });
  });

  it("sends work experience months and blank optional fields as null", async () => {
    const requests = fakeApi({
      ...loaded([]),
      "POST /candidate-profile/facts": (body) => ({
        status: 201,
        body: { ...VERIFIED_SKILL, details: (body as { details: unknown }).details },
      }),
    });
    await renderLoaded();

    change(screen.getByLabelText("Kind"), "work_experience");
    change(screen.getByLabelText("Job title"), "Synthetic analyst");
    change(screen.getByLabelText("Organization"), "Example Org");
    change(screen.getByLabelText("Start month"), "2021-03");
    fireEvent.click(screen.getByRole("button", { name: "Add fact" }));

    expect(await screen.findByText("Fact added.")).toBeInTheDocument();
    expect(factItems()[0]).toHaveTextContent("Synthetic analyst at Example Org, 2021-03 – present");
    expect(requests.at(-1)?.body).toEqual({
      details: {
        kind: "work_experience",
        title: "Synthetic analyst",
        organization: "Example Org",
        start: "2021-03",
        end: null,
        description: null,
      },
      provenance: { source: "user_entered" },
    });
  });

  it("shows backend validation errors on fields and for the whole fact", async () => {
    fakeApi({
      ...loaded([]),
      "POST /candidate-profile/facts": {
        status: 422,
        body: {
          error: {
            code: "validation_error",
            message: "Request validation failed.",
            fields: [
              {
                location: ["body", "details", "link", "url"],
                message: "Value error, url must not include credentials",
              },
              {
                location: ["body", "details", "link"],
                message: "Value error, url must use http or https",
              },
            ],
          },
        },
      },
    });
    await renderLoaded();

    change(screen.getByLabelText("Kind"), "link");
    change(screen.getByLabelText("Label"), "Portfolio");
    change(screen.getByLabelText("Web address"), "https://portfolio.example.org");
    fireEvent.click(screen.getByRole("button", { name: "Add fact" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Url must use http or https");
    expect(screen.getByLabelText("Web address")).toHaveAccessibleDescription(
      "Stored only; the app never opens it. Url must not include credentials",
    );
  });
});

describe("CandidateProfileView: verifying facts", () => {
  it("verifies an imported fact", async () => {
    const requests = fakeApi({
      ...loaded(),
      [`POST /candidate-profile/facts/${IMPORTED_LANGUAGE.id}/verify`]: {
        status: 200,
        body: {
          ...IMPORTED_LANGUAGE,
          verification_status: "verified",
          verified_at: "2026-01-16T10:00:00Z",
        },
      },
    });
    await renderLoaded();

    expect(screen.getAllByRole("button", { name: /^Verify/ })).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: "Verify es (Native or bilingual)" }));

    expect(await screen.findByText("Fact verified.")).toBeInTheDocument();
    const language = factItems()[1];
    expect(language).toHaveTextContent("Verified");
    expect(language).toHaveTextContent("Imported from synthetic-cv.pdf");
    expect(screen.queryByRole("button", { name: /^Verify/ })).not.toBeInTheDocument();
    expect(requests.at(-1)?.method).toBe("POST");
  });

  it("reports a failed verification", async () => {
    fakeApi({
      ...loaded(),
      [`POST /candidate-profile/facts/${IMPORTED_LANGUAGE.id}/verify`]: {
        status: 404,
        body: { error: { code: "not_found", message: "Fact not found." } },
      },
    });
    await renderLoaded();

    fireEvent.click(screen.getByRole("button", { name: "Verify es (Native or bilingual)" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Could not verify the fact: Fact not found.",
    );
    expect(factItems()[1]).toHaveTextContent("Not verified");
  });
});
