// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import Studio from "./Studio";
import { Settings, type Config } from "./Library";

const config: Config = {
  providerId: "local",
  voiceId: "kokoro-voice",
  language: "de-DE",
  synthesisRate: 1,
  format: "wav",
  startup: "editor",
  silenceMs: 500,
  practice: { rate: 1, plays: 1, gap: 1000, mode: "end", start: 0, end: 499 },
};
let offline = false;
let writes: { path: string; body: Record<string, unknown> }[];
beforeEach(() => {
  HTMLDialogElement.prototype.showModal = function () {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function () {
    this.removeAttribute("open");
  };
  localStorage.clear();
  window.history.replaceState(null, "", "/");
  writes = [];
  offline = false;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const path = url.replace("/api/v1/", "");
      const body = init?.body ? JSON.parse(String(init.body)) : {};
      if (init?.method && init.method !== "GET") writes.push({ path, body });
      const caps = {
        formats: ["wav", "mp3"],
        maxChars: 20000,
        revision: "test",
        synthesisRate: { min: 0.5, max: 2, step: 0.05 },
      };
      let data: unknown = { items: [] };
      if (path === "providers")
        data = {
          items: [
            {
              id: "local",
              label: "Kokoro",
              state: "ready",
              capabilities: caps,
            },
            {
              id: "piper",
              label: "Piper",
              state: offline ? "unavailable" : "ready",
              capabilities: offline ? null : caps,
            },
          ],
        };
      else if (path.endsWith("/languages"))
        data = { items: [{ tag: "de-DE", label: "German" }] };
      else if (path.includes("/voices?"))
        data = {
          items: [
            {
              id: path.includes("/piper/") ? "piper-voice" : "kokoro-voice",
              label: path.includes("/piper/") ? "Thorsten" : "Victoria",
              language: "de-DE",
            },
          ],
        };
      else if (path === "session") data = { csrfToken: "fixture" };
      else if (path === "settings") data = body;
      else if (path === "storage")
        data = {
          audioBytes: 0,
          databaseBytes: 0,
          files: 0,
          location: "local",
          database: "local",
          audio: "local",
        };
      return new Response(JSON.stringify(data), {
        headers: { "content-type": "application/json" },
      });
    }),
  );
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("honors the saved provider and switches engine voices without mixing their identities", async () => {
  render(
    <Studio
      config={{ ...config, providerId: "piper", voiceId: "piper-voice" }}
    />,
  );
  await waitFor(() =>
    expect((screen.getByLabelText("Voice") as HTMLSelectElement).value).toBe(
      "piper-voice",
    ),
  );
  expect((screen.getByLabelText("Engine") as HTMLSelectElement).value).toBe(
    "piper",
  );
  fireEvent.change(screen.getByLabelText("Engine"), {
    target: { value: "local" },
  });
  await waitFor(() =>
    expect((screen.getByLabelText("Voice") as HTMLSelectElement).value).toBe(
      "kokoro-voice",
    ),
  );
  expect(screen.queryByRole("option", { name: "Thorsten" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Refresh voices" }));
  await waitFor(() =>
    expect((screen.getByLabelText("Engine") as HTMLSelectElement).value).toBe(
      "local",
    ),
  );
  expect(writes).toHaveLength(0);
});

it("keeps an unavailable preferred engine explicit instead of falling back to Kokoro", async () => {
  offline = true;
  render(
    <Studio
      config={{ ...config, providerId: "piper", voiceId: "piper-voice" }}
    />,
  );
  await screen.findByText(/Preferred engine unavailable/);
  expect((screen.getByLabelText("Engine") as HTMLSelectElement).value).toBe(
    "piper",
  );
  expect(
    (
      screen.getByRole("button", {
        name: "Generate audio",
      }) as HTMLButtonElement
    ).disabled,
  ).toBe(true);
});

it("saves the chosen default engine and its own voice while preserving other preferences", async () => {
  const apply = vi.fn();
  render(<Settings initial={config} close={() => {}} apply={apply} />);
  await screen.findByLabelText("Default engine");
  fireEvent.change(screen.getByLabelText("Default engine"), {
    target: { value: "piper" },
  });
  await screen.findByRole("option", { name: "Thorsten" });
  fireEvent.change(screen.getByLabelText("Default voice"), {
    target: { value: "piper-voice" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Save defaults" }));
  await waitFor(() => expect(apply).toHaveBeenCalled());
  expect(writes.find((x) => x.path === "settings")?.body).toEqual({
    ...config,
    providerId: "piper",
    voiceId: "piper-voice",
  });
});
