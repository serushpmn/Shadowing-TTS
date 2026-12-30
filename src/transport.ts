export type Mode = "end" | "single" | "loop" | "range";
export type Clip = { id: string; asset?: string; seconds: number };
export type TransportOptions = {
  repetitionPauseMs?: (
    clip: Clip,
    index: number,
    rate: number,
    duration: number,
  ) => number;
  linePauseMs?: number;
  practiceBeforeLine?: boolean;
  resumeSequence?: boolean;
  signature?: string;
};
export type Phase =
  | "Ready"
  | "Loading"
  | "Playing"
  | "Paused"
  | "Your turn"
  | "Break paused"
  | "Finished"
  | "Unavailable";

export class Transport {
  index: number;
  phase: Phase = "Ready";
  rate = 1;
  gap = 1000;
  plays = 1;
  pass = 1;
  mode: Mode = "end";
  start = 0;
  end: number;
  position = 0;
  error = "";
  storageWarning = false;
  private media?: HTMLAudioElement;
  private timer?: number;
  private deadline = 0;
  private remaining = 0;
  private stall?: number;
  private epoch = 0;
  private key: string;
  private clips: Clip[];
  notify = () => {};
  constructor(
    clips: Clip[],
    selected: number,
    project: string,
    private options: TransportOptions = {},
  ) {
    this.clips = clips;
    this.key = "echo.practice." + project;
    this.index = selected;
    this.end = clips.length - 1;
    try {
      const p = JSON.parse(localStorage.getItem(this.key) ?? "null");
      if (!p) return;
      if (options.resumeSequence && p.signature !== options.signature) return;
      const valid = (n: number, min: number, max: number) =>
        Number.isInteger(n) && n >= min && n <= max;
      if (valid(p.gap, 0, 10000)) this.gap = p.gap;
      if (valid(p.plays, 1, options.resumeSequence ? 100 : 10))
        this.plays = p.plays;
      if (Number.isFinite(p.rate) && p.rate >= 0.5 && p.rate <= 1.5)
        this.rate = p.rate;
      if (valid(p.start, 0, this.end) && valid(p.end, p.start, this.end)) {
        this.start = p.start;
        this.end = p.end;
        if (["single", "loop", "range", "end"].includes(p.mode))
          this.mode = p.mode;
      }
      if (
        options.resumeSequence &&
        valid(p.index, 0, clips.length - 1) &&
        p.id === clips[p.index].id &&
        p.asset === clips[p.index].asset
      ) {
        this.index = p.index;
        if (valid(p.pass, 1, this.plays)) this.pass = p.pass;
        if (
          Number.isFinite(p.remaining) &&
          p.remaining >= 0 &&
          p.remaining <= (options.practiceBeforeLine ? 240000 : 120000) &&
          ["Your turn", "Break paused"].includes(p.phase)
        ) {
          this.remaining = p.remaining;
          this.phase = "Break paused";
        } else if (p.phase === "Finished") this.phase = "Finished";
        else if (["Playing", "Loading", "Paused"].includes(p.phase))
          this.phase = "Paused";
      }
      if (
        p.asset === this.clip.asset &&
        p.id === this.clip.id &&
        Number.isFinite(p.position) &&
        p.position >= 0 &&
        (p.position < this.duration ||
          (options.resumeSequence && p.position === this.duration))
      )
        this.position = p.position;
    } catch {
      this.storageWarning = true;
    }
  }
  get clip() {
    return this.clips[this.index];
  }
  get active() {
    return ["Playing", "Loading", "Your turn"].includes(this.phase);
  }
  get duration() {
    const n = this.media?.duration;
    return n && Number.isFinite(n) ? n : this.clip.seconds;
  }
  get time() {
    return this.media?.readyState ? this.media.currentTime : this.position;
  }
  get wait() {
    return this.phase === "Your turn"
      ? Math.max(0, this.deadline - performance.now())
      : this.remaining;
  }
  save = () => {
    try {
      const { gap, rate, mode, plays, start, end, time } = this;
      localStorage.setItem(
        this.key,
        JSON.stringify({
          gap,
          rate,
          mode,
          plays,
          start,
          end,
          position: time,
          id: this.clip.id,
          asset: this.clip.asset,
          ...(this.options.resumeSequence
            ? {
                index: this.index,
                pass: this.pass,
                phase: this.phase,
                remaining: this.wait,
                signature: this.options.signature,
              }
            : {}),
        }),
      );
    } catch {
      this.storageWarning = true;
    }
  };
  private update(phase: Phase) {
    this.phase = phase;
    this.save();
    this.notify();
  }
  dispose = () => {
    this.epoch++;
    window.clearTimeout(this.timer);
    window.clearTimeout(this.stall);
    const old = this.media;
    this.media = undefined;
    if (old) {
      old.pause();
      old.removeAttribute("src");
      old.load();
    }
  };
  private fail(message: string) {
    this.dispose();
    this.error = message;
    this.position = 0;
    this.update("Unavailable");
  }
  private watchdog(a: HTMLAudioElement) {
    window.clearTimeout(this.stall);
    this.stall = window.setTimeout(() => {
      if (this.media === a) this.fail("Audio loading timed out. Try again.");
    }, 20000);
  }
  play() {
    if (["Your turn", "Playing", "Loading"].includes(this.phase)) return;
    if (this.phase === "Break paused") {
      this.delay(this.remaining);
      return;
    }
    if (
      this.mode === "range" &&
      (this.index < this.start || this.index > this.end)
    ) {
      this.jump(this.start, true);
      return;
    }
    if (this.phase === "Finished") {
      if (this.options.resumeSequence) this.jump(0, false);
      this.pass = 1;
    }
    this.error = "";
    const asset = this.clip.asset;
    if (!asset) {
      this.fail(
        "No recording for this sentence. Choose another or generate it in the editor.",
      );
      return;
    }
    if (!this.media) {
      const a = new Audio();
      this.media = a;
      const live = () => this.media === a;
      a.onloadedmetadata = () => {
        if (live() && this.position)
          a.currentTime = Math.min(this.position, this.duration);
      };
      a.onplaying = () => {
        if (live() && !a.paused) {
          window.clearTimeout(this.stall);
          this.update("Playing");
        }
      };
      a.onwaiting = () => {
        if (live() && !a.paused) {
          this.watchdog(a);
          this.update("Loading");
        }
      };
      a.onerror = () => {
        if (live())
          this.fail(
            "Audio could not be loaded. Retry or regenerate this sentence.",
          );
      };
      a.onpause = () => {
        if (live() && !a.ended && a.paused && this.active) this.pause();
      };
      a.onended = () => {
        if (live()) {
          const duration = this.duration;
          this.dispose();
          this.position = this.clip.seconds;
          this.advance(duration);
        }
      };
      a.src = "/api/v1/assets/" + asset;
    }
    const a = this.media;
    a.playbackRate = this.rate;
    this.update("Loading");
    this.watchdog(a);
    void a.play().catch(() => {
      if (this.media === a && this.active)
        this.fail("Playback interrupted. Press play to retry.");
    });
  }
  pause() {
    if (this.phase === "Your turn") {
      this.remaining = this.wait;
      window.clearTimeout(this.timer);
      this.update("Break paused");
      return;
    }
    window.clearTimeout(this.stall);
    this.position = this.time;
    this.dispose();
    this.update("Paused");
  }
  toggle() {
    if (this.active) this.pause();
    else this.play();
  }
  jump(i: number, play = this.active, offset = 0) {
    if (i < 0 || i >= this.clips.length) return;
    this.dispose();
    this.index = i;
    this.position = offset;
    this.pass = 1;
    this.error = "";
    if (this.mode === "range" && (i < this.start || i > this.end))
      this.mode = "end";
    this.update("Ready");
    if (play) this.play();
  }
  stop() {
    this.jump(this.options.resumeSequence ? 0 : this.index, false);
  }
  restart() {
    this.jump(this.index, true);
  }
  seek(t: number) {
    const offset = Math.max(0, Math.min(t, this.duration));
    if (this.media?.readyState) {
      this.media.currentTime = offset;
      this.notify();
    } else this.jump(this.index, this.active, offset);
  }
  configure(mode: Mode, start = this.start, end = this.end) {
    this.start = start;
    this.end = end;
    this.mode = mode;
    this.pass = 1;
    if (mode === "range" && (this.index < start || this.index > end))
      this.jump(start);
    else if (this.phase === "Your turn" || this.phase === "Break paused")
      this.jump(this.index);
    else this.update(this.phase);
  }
  speed(n: number) {
    this.rate = n;
    if (this.media) this.media.playbackRate = n;
    this.update(this.phase);
  }
  private advance(duration: number) {
    if (
      this.mode !== "loop" &&
      this.pass >= this.plays &&
      (this.mode === "single" ||
        (this.mode === "end" && this.index === this.clips.length - 1))
    ) {
      this.position = 0;
      this.update("Finished");
      return;
    }
    const repetition = this.mode === "loop" || this.pass < this.plays;
    const practice =
      this.options.repetitionPauseMs?.(
        this.clip,
        this.index,
        this.rate,
        duration,
      ) ?? this.gap;
    const ms = repetition
      ? practice
      : (this.options.linePauseMs ?? this.gap) +
        (this.options.practiceBeforeLine ? practice : 0);
    this.delay(ms);
  }
  private delay(ms: number) {
    window.clearTimeout(this.timer);
    const epoch = ++this.epoch;
    this.deadline = performance.now() + ms;
    this.update("Your turn");
    this.timer = window.setTimeout(() => {
      if (epoch !== this.epoch || this.phase !== "Your turn") return;
      if (this.mode === "loop" || this.pass < this.plays) {
        this.position = 0;
        if (this.mode !== "loop") this.pass++;
        this.phase = "Ready";
        this.play();
      } else
        this.jump(
          this.mode === "range" && this.index >= this.end
            ? this.start
            : this.index + 1,
          true,
        );
    }, ms);
  }
}
