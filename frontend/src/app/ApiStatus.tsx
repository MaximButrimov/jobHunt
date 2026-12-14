import { useEffect, useState } from "react";

import { ApiError } from "../lib/api/client";
import { getHealth } from "../lib/api/system";

type ApiStatusState =
  { kind: "loading" } | { kind: "ready"; version: string } | { kind: "error"; message: string };

export function ApiStatus() {
  const [state, setState] = useState<ApiStatusState>({ kind: "loading" });

  useEffect(() => {
    const controller = new AbortController();
    getHealth(controller.signal).then(
      (health) => {
        setState({ kind: "ready", version: health.version });
      },
      (error: unknown) => {
        if (controller.signal.aborted) return;
        setState({
          kind: "error",
          message: error instanceof ApiError ? error.message : "Unexpected error.",
        });
      },
    );
    return () => {
      controller.abort();
    };
  }, []);

  switch (state.kind) {
    case "loading":
      return <p role="status">Checking the local API…</p>;
    case "ready":
      return <p role="status">Local API connected (version {state.version}).</p>;
    case "error":
      return <p role="alert">Local API unavailable: {state.message}</p>;
  }
}
