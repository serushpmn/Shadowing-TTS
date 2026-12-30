// @vitest-environment jsdom
import { it, expect, vi } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import Studio from "./Studio";

it("recovers discovery and generates a recording for the selected voice", async () => {
  let offline = true;
  const mock = vi.fn(async (url: string, init?: RequestInit) => {
    const data: Record<string, unknown> = {
      providers: {
        items: [
          {
            id: "local",
            state: offline ? "unavailable" : "ready",
            message: "Engine unavailable",
            capabilities: offline
              ? null
              : { formats: ["wav", "mp3"], maxChars: 30 },
          },
        ],
      },
      "providers/local/languages": {
        items: [{ tag: "de-DE", label: "German" }],
      },
      "providers/local/voices?language=de-DE": {
        items: [
          { id: "first", label: "First" },
          { id: "second", label: "Second" },
        ],
      },
      session: { csrfToken: "test" },
      generations: { id: "job", state: "running" },
      "jobs/job": {
        id: "job",
        state: "succeeded",
        assetId: "audio",
        durationMs: 1200,
      },
    };
    if (init?.method === "POST")
      expect(JSON.parse(String(init.body))).toMatchObject({
        text: "Grüße",
        voiceId: "second",
        format: "mp3",
      });
    return new Response(JSON.stringify(data[url.slice(8)]), {
      headers: { "content-type": "application/json" },
    });
  });
  vi.stubGlobal("fetch", mock);
  try {
    render(<Studio />);
    await screen.findByText("Engine unavailable");
    const button = screen.getByRole("button", {
      name: "Generate audio",
    }) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    offline = false;
    fireEvent.click(screen.getByText("Refresh voices"));
    await screen.findByText("Second");
    fireEvent.change(screen.getByLabelText("Text to speak"), {
      target: { value: "Grüße" },
    });
    fireEvent.change(screen.getByLabelText("Voice"), {
      target: { value: "second" },
    });
    fireEvent.change(screen.getByLabelText("Format"), {
      target: { value: "mp3" },
    });
    fireEvent.click(button);
    await screen.findByText("Generating speech…");
    expect(button.disabled).toBe(true);
    await waitFor(
      () =>
        expect(
          screen.getByLabelText("Recording preview").getAttribute("src"),
        ).toBe("/api/v1/assets/audio"),
      { timeout: 3000 },
    );
    expect(screen.getByText("Download audio").getAttribute("href")).toContain(
      "download=true",
    );
  } finally {
    vi.unstubAllGlobals();
  }
});
