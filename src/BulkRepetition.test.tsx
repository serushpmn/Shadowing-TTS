// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import BulkRepetition from "./BulkRepetition";
import { defaultBulkSettings, type BulkDocument } from "./bulk";
import type { Speech } from "./speech";

const input: Speech = {
  text: "",
  language: "de-DE",
  providerId: "local",
  voiceId: "one",
  synthesisRate: 1,
  format: "wav",
};
let calls: { path: string; method: string; body: Record<string, unknown> }[];
let document: BulkDocument;
let failed: boolean;
let media: Media[];
class Media {
  paused = true;
  readyState = 1;
  currentTime = 0;
  duration = 3;
  playbackRate = 1;
  onplaying?: () => void;
  onloadedmetadata?: () => void;
  onended?: () => void;
  constructor() {
    media.push(this);
  }
  async play() {
    this.paused = false;
    this.onloadedmetadata?.();
    this.onplaying?.();
  }
  pause() {
    this.paused = true;
  }
  load() {}
  removeAttribute() {}
}
function populated(): BulkDocument {
  return {
    id: "saved",
    title: "Hallo!",
    version: 1,
    originalText: "Hallo!\n\nGrüße!",
    activeJob: null,
    options: { inputMode: "lines", bulk: { ...defaultBulkSettings } },
    lastSettings: null,
    sentences: ["Hallo!", "Grüße!"].map((text, i) => ({
      id: "line-" + i,
      position: i,
      text,
      originalText: text,
      createdAt: "2026-12-30",
      updatedAt: "2026-12-30",
      audio: {
        state: "ready",
        assetId: "audio-" + i,
        durationMs: 3000,
        format: "wav",
        providerId: "local",
        voiceId: "one",
        synthesisRate: 1,
      },
    })),
  };
}
beforeEach(() => {
  localStorage.clear();
  media = [];
  calls = [];
  failed = false;
  document = populated();
  vi.stubGlobal("Audio", Media);
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const path = url.replace("/api/v1/", "");
      const body = init?.body ? JSON.parse(String(init.body)) : {};
      calls.push({ path, method: init?.method ?? "GET", body });
      let data: unknown;
      if (path === "session") data = { csrfToken: "fixture" };
      else if (path === "projects") data = { items: [] };
      else if (path === "projects/analyze") {
        document.originalText = body.text;
        document.sentences.forEach((s) => {
          s.audio = null;
        });
        data = document;
      } else if (path === "projects/saved" && init?.method === "PATCH") {
        document.options.bulk = body.bulk;
        data = { saved: true };
      } else if (path === "projects/saved/generations") {
        document.sentences = populated().sentences;
        data = { id: "job", state: "queued" };
      } else if (path === "projects/saved/exports") {
        if (failed) throw Error("MP3 encoding failed. Retry download.");
        data = { assetId: "practice-mp3" };
      } else if (path === "jobs/job")
        data = {
          id: "job",
          state: failed ? "failed" : "succeeded",
          completed: 2,
          total: 2,
          error: failed
            ? "Speech service unavailable. Retry preparation."
            : null,
        };
      else if (path === "projects/saved/sentences") data = document;
      else throw Error("Unexpected request: " + path);
      return new Response(JSON.stringify(data), {
        headers: { "content-type": "application/json" },
      });
    }),
  );
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

it("downloads the prepared practice sequence as MP3 without generating again", async () => {
  localStorage.setItem("echo.bulk.project", "saved");
  const click = vi
    .spyOn(HTMLAnchorElement.prototype, "click")
    .mockImplementation(() => {});
  render(
    <BulkRepetition
      input={input}
      limit={20000}
      locked={false}
      onLock={() => {}}
    />,
  );
  fireEvent.click(await screen.findByRole("button", { name: "Download MP3" }));
  await screen.findByText(/MP3 ready/);
  expect(calls.find((c) => c.path.endsWith("/exports"))?.body).toEqual({
    version: 1,
    format: "mp3",
    gapMs: 0,
    bulk: defaultBulkSettings,
  });
  expect(click).toHaveBeenCalledOnce();
  expect(calls.some((c) => c.path.endsWith("/generations"))).toBe(false);
  failed = true;
  fireEvent.click(screen.getByRole("button", { name: "Download MP3" }));
  await screen.findByText("MP3 encoding failed. Retry download.");
  expect(
    (screen.getByRole("button", { name: "Download MP3" }) as HTMLButtonElement)
      .disabled,
  ).toBe(false);
});

it("previews non-empty lines and rejects invalid repetition or pause settings", async () => {
  render(
    <BulkRepetition
      input={input}
      limit={20000}
      locked={false}
      onLock={() => {}}
    />,
  );
  const prepare = screen.getByRole("button", {
    name: "Prepare audio",
  }) as HTMLButtonElement;
  expect(prepare.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText(/Bulk text/), {
    target: { value: "Hallo!\n\nGrüße!" },
  });
  expect(screen.getAllByRole("listitem")).toHaveLength(2);
  fireEvent.change(screen.getByLabelText("Repetitions per line"), {
    target: { value: "0" },
  });
  expect(screen.getByRole("alert").textContent).toContain("repetitions");
  expect(prepare.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText("Repetitions per line"), {
    target: { value: "3" },
  });
  fireEvent.change(screen.getByLabelText("Pause mode"), {
    target: { value: "manual" },
  });
  fireEvent.change(
    screen.getByLabelText("Pause between repetitions (seconds)"),
    { target: { value: "-1" } },
  );
  expect(screen.getByRole("alert").textContent).toContain("Pause durations");
  expect(prepare.disabled).toBe(true);
});

it("saves settings, prepares once and reuses clips for play, resume and next/previous", async () => {
  const lock = vi.fn();
  render(
    <BulkRepetition input={input} limit={20000} locked={false} onLock={lock} />,
  );
  fireEvent.change(screen.getByLabelText(/Bulk text/), {
    target: { value: "Hallo!\n\nGrüße!" },
  });
  fireEvent.change(screen.getByLabelText("Pause mode"), {
    target: { value: "manual" },
  });
  fireEvent.change(screen.getByLabelText("Pause between lines (seconds)"), {
    target: { value: "2" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Prepare audio" }));
  await screen.findByRole("button", { name: "Start" });
  expect(calls.find((c) => c.path === "projects/analyze")?.body).toEqual({
    text: "Hallo!\n\nGrüße!",
    splitMode: "lines",
  });
  expect(document.options.bulk).toMatchObject({
    repetitions: 3,
    pauseMode: "manual",
    manualPauseSeconds: 5,
    linePauseSeconds: 2,
  });
  fireEvent.click(screen.getByRole("button", { name: "Start" }));
  expect(screen.getByText(/Line 1 of 2 · Repetition 1 of 3/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Pause" }));
  expect(media.every((a) => a.paused)).toBe(true);
  fireEvent.click(screen.getByRole("button", { name: "Resume" }));
  fireEvent.click(screen.getByRole("button", { name: "Next line" }));
  expect(screen.getByText(/Line 2 of 2/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Previous line" }));
  expect(screen.getByText(/Line 1 of 2/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Stop" }));
  expect(media.every((a) => a.paused)).toBe(true);
  expect(calls.filter((c) => c.path.endsWith("/generations"))).toHaveLength(1);
  fireEvent.click(screen.getByRole("button", { name: "Edit setup" }));
  fireEvent.click(screen.getByRole("button", { name: "Prepare audio" }));
  await screen.findByRole("button", { name: "Start" });
  expect(calls.filter((c) => c.path.endsWith("/generations"))).toHaveLength(1);
  expect(lock).toHaveBeenLastCalledWith(false);
});

it("loads saved audio without an available voice and never autoplays", async () => {
  localStorage.setItem("echo.bulk.project", "saved");
  render(
    <BulkRepetition
      input={{ ...input, voiceId: "", providerId: "" }}
      limit={20000}
      locked={false}
      onLock={() => {}}
    />,
  );
  await screen.findByRole("button", { name: "Start" });
  expect(media).toHaveLength(0);
  expect(calls.some((c) => c.method === "POST")).toBe(false);
  fireEvent.click(screen.getByRole("button", { name: "Start" }));
  expect(media.filter((a) => !a.paused)).toHaveLength(1);
  fireEvent.click(screen.getByRole("button", { name: "Edit setup" }));
  fireEvent.change(screen.getByLabelText("Repetitions per line"), {
    target: { value: "4" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Prepare audio" }));
  await screen.findByRole("button", { name: "Start" });
  expect(document.options.bulk).toMatchObject({ repetitions: 4 });
  expect(calls.some((c) => c.method === "POST")).toBe(false);
});

it("surfaces generation failure without starting playback, with retry available", async () => {
  failed = true;
  render(
    <BulkRepetition
      input={input}
      limit={20000}
      locked={false}
      onLock={() => {}}
    />,
  );
  fireEvent.change(screen.getByLabelText(/Bulk text/), {
    target: { value: "Hallo!\n\nGrüße!" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Prepare audio" }));
  await screen.findByText("Speech service unavailable. Retry preparation.");
  expect(media).toHaveLength(0);
  await waitFor(() =>
    expect(
      (
        screen.getByRole("button", {
          name: "Prepare audio",
        }) as HTMLButtonElement
      ).disabled,
    ).toBe(false),
  );
});
