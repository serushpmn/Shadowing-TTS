// @vitest-environment jsdom
import { it, expect, vi, beforeEach, afterEach } from "vitest";
import { Transport } from "./transport";
let latest: Media;
function capture(media: Media) {
  latest = media;
}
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
    capture(this);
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
const clips = ["a", "b", "c"].map((id) => ({ id, asset: id, seconds: 3 }));
const create = () => new Transport(clips, 0, "test");
beforeEach(() => {
  localStorage.clear();
  vi.useFakeTimers();
  vi.stubGlobal("Audio", Media);
});
afterEach(() => {
  vi.clearAllTimers();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});
it("freezes a timed gap and advances once", () => {
  const p = create();
  p.speed(1.5);
  p.play();
  expect(latest.playbackRate).toBe(1.5);
  latest.onended?.();
  vi.advanceTimersByTime(400);
  p.pause();
  vi.advanceTimersByTime(3000);
  expect(p.index).toBe(0);
  p.play();
  vi.advanceTimersByTime(599);
  expect(p.index).toBe(0);
  vi.advanceTimersByTime(1);
  expect(p.index).toBe(1);
});
it("repeats N times then finishes selected only, loops one or a range", () => {
  const p = create();
  p.plays = 2;
  p.configure("single");
  p.play();
  const end = () => {
    latest.onended?.();
    vi.advanceTimersByTime(1000);
  };
  end();
  expect(p.pass).toBe(2);
  end();
  expect(p.phase).toBe("Finished");
  p.configure("loop");
  p.play();
  end();
  end();
  expect(p.index).toBe(0);
  p.plays = 1;
  p.configure("range", 1, 2);
  expect(p.index).toBe(1);
  end();
  expect(p.index).toBe(2);
  end();
  expect(p.index).toBe(1);
});
it("ignores stale callbacks, stops pending advances and handles errors", () => {
  const p = create();
  p.play();
  const old = latest;
  p.jump(1);
  p.jump(2);
  old.onerror?.();
  old.onended?.();
  expect(p.phase).toBe("Playing");
  expect(p.index).toBe(2);
  latest.onerror?.();
  expect(p.phase).toBe("Unavailable");
  p.jump(0, true);
  latest.onended?.();
  p.stop();
  vi.advanceTimersByTime(2000);
  expect(p.index).toBe(0);
  const missing = new Transport([{ id: "x", seconds: 0 }], 0, "missing");
  missing.play();
  expect(missing.error).toContain("No recording");
});
it("saves seek and rate without continuing automatically", () => {
  const p = create();
  p.play();
  p.seek(1.2);
  p.speed(0.5);
  p.pause();
  const other = create();
  expect(other.active).toBe(false);
  expect(other.time).toBe(1.2);
  expect(other.rate).toBe(0.5);
  p.play();
  expect(latest.currentTime).toBe(1.2);
  p.restart();
  expect(p.time).toBe(0);
});
