import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "../App";

describe("ResolveAI Phase 0 Shell", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("displays live backend and database connectivity status", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/api/v1/health/live")) {
        return new Response(
          JSON.stringify({
            status: "success",
            data: {
              status: "alive",
              service: "ResolveAI",
              version: "0.1.0",
              environment: "development",
            },
            error: null,
            meta: { request_id: "req-live-1", timestamp: "2026-12-12T00:00:00Z" },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }

      return new Response(
        JSON.stringify({
          status: "success",
          data: {
            status: "ready",
            service: "ResolveAI",
            version: "0.1.0",
            environment: "development",
            database: {
              connected: true,
              dialect: "sqlite",
              latency_ms: 1.25,
              error: null,
            },
          },
          error: null,
          meta: { request_id: "req-ready-1", timestamp: "2026-12-12T00:00:00Z" },
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      );
    });

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("Alive")).toBeInTheDocument();
      expect(screen.getByText("Connected")).toBeInTheDocument();
      expect(screen.getByText("1.25 ms")).toBeInTheDocument();
    });

    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("renders error alert when backend is unreachable", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new Error("Connection refused"));

    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("Connection refused");
      expect(screen.getByText("Unreachable")).toBeInTheDocument();
      expect(screen.getByText("Disconnected")).toBeInTheDocument();
    });
  });

  it("labels unimplemented modules clearly when navigated", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new Error("Offline"));

    render(<App />);
    await waitFor(() => {
      expect(screen.getByRole("alert")).toBeInTheDocument();
    });

    const nav = screen.getByRole("navigation", { name: "Primary Navigation" });
    const navButton = within(nav).getByRole("button", { name: /Intake & Cases/i });
    fireEvent.click(navButton);

    await waitFor(() => {
      expect(
        screen.getByText(/Not Yet Implemented — Scheduled for Phase 1/i)
      ).toBeInTheDocument();
    });
  });
});
