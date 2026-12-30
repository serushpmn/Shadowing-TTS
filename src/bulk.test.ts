// @vitest-environment jsdom
import { beforeEach, afterEach, expect, it, vi } from "vitest";
import {
  automaticPauseSeconds,
  bulkProblem,
  bulkTransport,
  defaultBulkSettings,
  detectLines,
  overallProgress,
  savedBulkSettings,
  type BulkDocument,
} from "./bulk";

let media: Media[] = [];
class Media {
  currentTime = 0;
  duration = 3;
  readyState = 1;
  paused = true;
  playbackRate = 1;
  onended?: () => void;
  onplaying?: () => void;
  onerror?: () => void;
  onloadedmetadata?: () => void;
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
const latest = () => media[media.length - 1];
const document = (count = 2): BulkDocument => ({
  id: "bulk-project",
  title: "Bulk",
  version: 1,
  originalText: "Hallo!\nGuten Tag!",
  options: {},
  activeJob: null,
  lastSettings: null,
  sentences: Array.from({ length: count }, (_, index) => ({
    id: `line-${index}`,
    position: index,
    text: index === 0 ? "Hallo!" : "Guten Tag!",
    originalText: null,
    createdAt: "2026-12-30",
    updatedAt: "2026-12-30",
    audio: {
      state: "ready",
      assetId: `audio-${index}`,
      durationMs: 3000,
      format: "wav",
      providerId: "local",
      voiceId: "voice",
      synthesisRate: 1,
    },
  })),
});
const options = {
  ...defaultBulkSettings,
  pauseMode: "manual" as const,
  manualPauseSeconds: 5,
  linePauseSeconds: 2,
};
beforeEach(() => {
  localStorage.clear();
  media = [];
  vi.useFakeTimers();
  vi.stubGlobal("Audio", Media);
});
afterEach(() => {
  vi.clearAllTimers();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it("keeps multi-sentence lines and Unicode intact, ignoring only blank lines", () => {
  expect(
    detectLines(
      "\r\n  Dr. Müller kommt. Guten Tag!  \r\n\t \rGrüße 👋 a\u0308\n\u00a0\n",
    ),
  ).toEqual(["  Dr. Müller kommt. Guten Tag!  ", "Grüße 👋 a\u0308"]);
  expect(detectLines("\u0085\n\u001c\n\ufeff")).toEqual(["\ufeff"]);
  expect(detectLines("\n \t\r\n")).toEqual([]);
});
it("bounds automatic pauses using duration, rate and reading length", () => {
  expect(automaticPauseSeconds("Hallo Welt", 4, 1)).toBe(4.5);
  expect(automaticPauseSeconds("Hallo Welt", 4, 0.5)).toBe(8.5);
  expect(automaticPauseSeconds("Wort ".repeat(100), 1, 1)).toBe(40.5);
  expect(automaticPauseSeconds("Hallo", 0.1, 1)).toBe(2.5);
  expect(automaticPauseSeconds("Hallo", 300, 0.5)).toBe(120);
});
it.each([
  ["", defaultBulkSettings, "non-empty"],
  ["a".repeat(20001), defaultBulkSettings, "characters"],
  ["x\n".repeat(501), defaultBulkSettings, "500"],
  ["Hi", { ...defaultBulkSettings, repetitions: 1.2 }, "repetitions"],
  ["Hi", { ...defaultBulkSettings, repetitions: 101 }, "repetitions"],
  ["Hi", { ...defaultBulkSettings, manualPauseSeconds: -1 }, "Pause"],
  ["Hi", { ...defaultBulkSettings, linePauseSeconds: Infinity }, "Pause"],
] as const)(
  "rejects invalid bulk input/settings",
  (text, settings, message) => {
    expect(bulkProblem(text, settings, 20000)).toContain(message);
  },
);
it("accepts 500 lines and 100 repetitions without allocating media for every repetition", () => {
  const text = "x\n".repeat(500);
  expect(bulkProblem(text, { ...options, repetitions: 100 }, 20000)).toBe("");
  const p = bulkTransport(document(500), { ...options, repetitions: 100 });
  expect(media).toHaveLength(0);
  p.play();
  expect(media).toHaveLength(1);
  p.stop();
});
it("finishes all three repetitions before the line gap and next line, with no final pause", () => {
  const p = bulkTransport(document(), options);
  p.play();
  for (let pass = 1; pass <= 3; pass++) {
    expect(p.index).toBe(0);
    expect(p.pass).toBe(pass);
    latest().onended?.();
    expect(p.wait).toBe(pass < 3 ? 5000 : 7000);
    vi.advanceTimersByTime(pass < 3 ? 5000 : 7000);
  }
  expect(p.index).toBe(1);
  expect(p.pass).toBe(1);
  latest().onended?.();
  vi.advanceTimersByTime(5000);
  latest().onended?.();
  vi.advanceTimersByTime(5000);
  latest().onended?.();
  expect(p.phase).toBe("Finished");
  expect(overallProgress(p, 2)).toBe(1);
  expect(vi.getTimerCount()).toBe(0);
  expect(media.filter((a) => !a.paused)).toHaveLength(0);
});
it("uses actual playback duration and rate for an automatic gap", () => {
  const p = bulkTransport(document(), {
    ...defaultBulkSettings,
    playbackRate: 0.5,
  });
  p.play();
  latest().duration = 8;
  latest().onended?.();
  expect(p.wait).toBe(16500);
  p.stop();
});
it("freezes a manual gap, resumes its remaining time, and preserves the repetition number", () => {
  const p = bulkTransport(document(), options);
  p.play();
  latest().onended?.();
  vi.advanceTimersByTime(1800);
  p.pause();
  expect(p.wait).toBe(3200);
  vi.advanceTimersByTime(9000);
  expect(p.wait).toBe(3200);
  expect(p.pass).toBe(1);
  p.play();
  vi.advanceTimersByTime(3199);
  expect(p.pass).toBe(1);
  vi.advanceTimersByTime(1);
  expect(p.pass).toBe(2);
  expect(p.phase).toBe("Playing");
});
it("pauses real media position and resumes without overlapping the old media", () => {
  const p = bulkTransport(document(), options);
  p.play();
  const old = latest();
  old.currentTime = 1.4;
  p.pause();
  expect(old.paused).toBe(true);
  p.play();
  expect(latest().currentTime).toBe(1.4);
  old.onended?.();
  old.onerror?.();
  expect(p.phase).toBe("Playing");
  expect(media.filter((a) => !a.paused)).toHaveLength(1);
});
it("navigation and stop cancel gaps and ignore stale media callbacks", () => {
  const p = bulkTransport(document(), options);
  p.play();
  const old = latest();
  old.onended?.();
  p.jump(1);
  old.onended?.();
  old.onerror?.();
  vi.advanceTimersByTime(7000);
  expect(p.index).toBe(1);
  expect(p.pass).toBe(1);
  expect(media.filter((a) => !a.paused)).toHaveLength(1);
  latest().onended?.();
  p.stop();
  vi.advanceTimersByTime(9000);
  expect(p.index).toBe(0);
  expect(p.pass).toBe(1);
  expect(p.phase).toBe("Ready");
  expect(media.filter((a) => !a.paused)).toHaveLength(0);
});
it("restores line, repetition and frozen gap across refresh without autoplay", () => {
  const p = bulkTransport(document(), options);
  p.jump(1, false);
  p.play();
  latest().onended?.();
  vi.advanceTimersByTime(1500);
  p.save();
  p.dispose();
  const restored = bulkTransport(document(), options);
  expect(restored.index).toBe(1);
  expect(restored.pass).toBe(1);
  expect(restored.phase).toBe("Break paused");
  expect(restored.wait).toBe(3500);
  vi.advanceTimersByTime(20000);
  expect(restored.wait).toBe(3500);
  restored.play();
  vi.advanceTimersByTime(3500);
  expect(restored.pass).toBe(2);
  expect(restored.index).toBe(1);
});
it("invalidates a resume snapshot after changing settings, audio identity or revision", () => {
  const p = bulkTransport(document(), options);
  p.jump(1, false);
  p.play();
  p.save();
  p.dispose();
  expect(bulkTransport(document(), { ...options, repetitions: 2 }).index).toBe(
    0,
  );
  const changed = document();
  changed.sentences[1].audio!.assetId = "replacement";
  expect(bulkTransport(changed, options).phase).toBe("Ready");
  expect(bulkTransport({ ...document(), version: 2 }, options).index).toBe(0);
  expect(savedBulkSettings({ repetitions: -1 })).toEqual(defaultBulkSettings);
});
it("restarts a finished sequence at line one and rejects duplicate play during a gap", () => {
  const p = bulkTransport(document(), { ...options, repetitions: 1 });
  p.play();
  latest().onended?.();
  const before = media.length;
  p.play();
  expect(media).toHaveLength(before);
  vi.advanceTimersByTime(7000);
  latest().onended?.();
  expect(p.phase).toBe("Finished");
  p.play();
  expect(p.index).toBe(0);
  expect(p.phase).toBe("Playing");
});

it.each([1, 2, 7, 30])(
  "applies %i plays consistently to every line with zero gaps",
  (repetitions) => {
    const p = bulkTransport(document(), {
      ...options,
      repetitions,
      manualPauseSeconds: 0,
      linePauseSeconds: 0,
    });
    p.play();
    for (let line = 0; line < 2; line++) {
      for (let pass = 1; pass <= repetitions; pass++) {
        expect(p.index).toBe(line);
        expect(p.pass).toBe(pass);
        latest().onended?.();
        vi.advanceTimersByTime(0);
      }
    }
    expect(p.phase).toBe("Finished");
    expect(media).toHaveLength(2 * repetitions);
    expect(vi.getTimerCount()).toBe(0);
  },
);

it("restores a paused between-line gap without adding another repetition", () => {
  const p = bulkTransport(document(), { ...options, repetitions: 1 });
  p.play();
  latest().onended?.();
  vi.advanceTimersByTime(500);
  p.pause();
  p.save();
  p.dispose();
  const restored = bulkTransport(document(), { ...options, repetitions: 1 });
  expect(restored.phase).toBe("Break paused");
  expect(restored.wait).toBe(6500);
  restored.play();
  vi.advanceTimersByTime(6499);
  expect(restored.index).toBe(0);
  vi.advanceTimersByTime(1);
  expect(restored.index).toBe(1);
  expect(restored.pass).toBe(1);
});

it.each(["manual", "automatic"] as const)(
  "keeps the full %s practice pause after repetition two before the next line",
  (pauseMode) => {
    const p = bulkTransport(document(), {
      ...options,
      repetitions: 2,
      pauseMode,
      linePauseSeconds: 0,
    });
    const pause = pauseMode === "manual" ? 5000 : 3500;
    p.play();
    latest().onended?.();
    vi.advanceTimersByTime(pause);
    expect(p.pass).toBe(2);
    latest().onended?.();
    expect(p.wait).toBe(pause);
    vi.advanceTimersByTime(pause - 1);
    expect(p.index).toBe(0);
    vi.advanceTimersByTime(1);
    expect(p.index).toBe(1);
    expect(p.pass).toBe(1);
    p.stop();
  },
);
it("restores a combined practice and line pause longer than 120 seconds", () => {
  const settings = {
    ...options,
    repetitions: 1,
    manualPauseSeconds: 120,
    linePauseSeconds: 120,
  };
  const p = bulkTransport(document(), settings);
  p.play();
  latest().onended?.();
  vi.advanceTimersByTime(1000);
  p.pause();
  p.dispose();
  const restored = bulkTransport(document(), settings);
  expect(restored.phase).toBe("Break paused");
  expect(restored.wait).toBe(239000);
  restored.stop();
});
