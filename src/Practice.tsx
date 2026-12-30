import { memo, useEffect, useRef, useState, useReducer } from "react";
import { createPortal } from "react-dom";
import {
  X,
  Play,
  Pause,
  SkipBack,
  SkipForward,
  RotateCcw,
  Square,
  AudioLines,
} from "lucide-react";
import type { components } from "./schema";
import { Transport, type Mode } from "./transport";
import "./practice.css";
type Doc = components["schemas"]["Document"];

function Progress({ p }: { p: Transport }) {
  const [, tick] = useReducer((x) => x + 1, 0);
  useEffect(() => {
    if (!p.active) return;
    const id = setInterval(tick, 100);
    return () => clearInterval(id);
  }, [p, p.active]);
  const rest = p.phase === "Your turn" || p.phase === "Break paused";
  return (
    <div className="meter">
      <span>{p.time.toFixed(1)}s</span>
      <input
        aria-label="Seek in sentence"
        type="range"
        min="0"
        step=".01"
        max={p.duration}
        disabled={!p.duration}
        value={Math.min(p.time, p.duration)}
        onChange={(e) => p.seek(+e.target.value)}
      />
      <span>
        {rest
          ? (p.wait / 1000).toFixed(1) + "s left"
          : p.duration.toFixed(1) + "s"}
      </span>
    </div>
  );
}

const Transcript = memo(function Transcript({
  doc,
  index,
  p,
}: {
  doc: Doc;
  index: number;
  p: Transport;
}) {
  const box = useRef<HTMLOListElement>(null);
  const [follow, setFollow] = useState(true);
  useEffect(() => {
    if (!follow || !box.current) return;
    const el = box.current.children[index] as HTMLElement;
    const outer = box.current.getBoundingClientRect(),
      inner = el.getBoundingClientRect();
    if (inner.top < outer.top || inner.bottom > outer.bottom)
      box.current.scrollTop +=
        inner.top - outer.top - Math.max(0, (outer.height - inner.height) / 2);
  }, [follow, index]);
  return (
    <>
      <ol
        className="passage"
        ref={box}
        onWheel={() => setFollow(false)}
        onTouchMove={() => setFollow(false)}
      >
        {doc.sentences.map((s, i) => (
          <li key={s.id}>
            <button aria-current={index === i} onClick={() => p.jump(i)}>
              <span>{String(i + 1).padStart(2, "0")}</span>
              <span lang="de">{s.text}</span>
              <small>
                {s.audio?.assetId
                  ? ((s.audio.durationMs ?? 0) / 1000).toFixed(1) + "s"
                  : s.audio?.state === "failed"
                    ? "Failed"
                    : "Missing"}
              </small>
            </button>
          </li>
        ))}
      </ol>
      {!follow && (
        <button className="follow" onClick={() => setFollow(true)}>
          Follow current sentence
        </button>
      )}
    </>
  );
});

export default function Practice({
  doc,
  index,
  close,
  preferences,
  savePreferences,
}: {
  doc: Doc;
  index: number;
  close: (i: number) => void;
  preferences?: components["schemas"]["Practice"];
  savePreferences: (v: components["schemas"]["Practice"]) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [p] = useState(() => {
    const player = new Transport(
      doc.sentences.map((s) => ({
        id: s.id,
        asset: s.audio?.assetId ?? undefined,
        seconds: (s.audio?.durationMs ?? 0) / 1000,
      })),
      index,
      doc.id + "." + doc.version,
    );
    if (preferences) {
      const max = doc.sentences.length - 1;
      Object.assign(player, {
        ...preferences,
        start: Math.min(max, preferences.start),
        end: Math.min(max, preferences.end),
      });
    }
    return player;
  });
  const [, draw] = useReducer((x) => x + 1, 0);
  const serialized = JSON.stringify({
    gap: p.gap,
    plays: p.plays,
    mode: p.mode,
    rate: p.rate,
    start: p.start,
    end: p.end,
  });
  const last = useRef(serialized);
  useEffect(() => {
    if (last.current !== serialized) {
      last.current = serialized;
      savePreferences(JSON.parse(serialized));
    }
  }, [serialized, savePreferences]);
  useEffect(() => {
    const node = dialog.current!;
    document.querySelectorAll("audio").forEach((a) => a.pause());
    node.showModal();
    node.focus();
    p.notify = draw;
    window.addEventListener("pagehide", p.save);
    const save = setInterval(() => {
      if (p.active) p.save();
    }, 2000);
    return () => {
      clearInterval(save);
      window.removeEventListener("pagehide", p.save);
      p.save();
      p.dispose();
      node.close();
    };
  }, [p]);
  const total = doc.sentences.length;
  return createPortal(
    <dialog
      className="practice"
      aria-labelledby="practice-title"
      ref={dialog}
      onCancel={(e) => {
        e.preventDefault();
        if (
          !document.activeElement?.matches(
            "input,textarea,select,[contenteditable=true]",
          )
        )
          p.stop();
      }}
      onClick={(e) => {
        if (
          e.detail &&
          e.target instanceof Element &&
          e.target.closest("button")
        )
          dialog.current?.focus({ preventScroll: true });
      }}
      onKeyDown={(e) => {
        if (
          e.ctrlKey ||
          e.altKey ||
          e.metaKey ||
          (e.target as HTMLElement).closest(
            "input,textarea,select,[contenteditable=true]",
          )
        )
          return;
        if (e.key === " " && (e.target as HTMLElement).closest("button"))
          return;
        const actions: Record<string, () => void> = {
          " ": () => p.toggle(),
          arrowleft: () => p.jump(p.index - 1),
          arrowright: () => p.jump(p.index + 1),
          r: () => p.restart(),
          escape: () => p.stop(),
        };
        const action = actions[e.key.toLowerCase()];
        if (action) {
          e.preventDefault();
          if (!e.repeat) action();
        }
      }}
    >
      <header>
        <AudioLines aria-hidden />
        <h2 id="practice-title">Shadowing</h2>
        <button aria-label="Return to editor" onClick={() => close(p.index)}>
          <X />
        </button>
      </header>
      <div className="setup">
        <label>
          Playback
          <select
            value={p.mode}
            onChange={(e) => p.configure(e.target.value as Mode)}
          >
            <option value="end">From here to end</option>
            <option value="single">Selected only</option>
            <option value="loop">Loop sentence</option>
            <option value="range">Loop range</option>
          </select>
        </label>
        <label>
          Speed
          <select value={p.rate} onChange={(e) => p.speed(+e.target.value)}>
            {Array.from({ length: 11 }, (_, i) => (i + 5) / 10).map((n) => (
              <option key={n} value={n}>
                {n}×
              </option>
            ))}
          </select>
        </label>
        <label>
          Pause
          <select
            value={p.gap}
            onChange={(e) => {
              p.gap = +e.target.value;
              p.save();
              draw();
            }}
          >
            {Array.from({ length: 21 }, (_, i) => i * 500).map((n) => (
              <option key={n} value={n}>
                {n / 1000} s
              </option>
            ))}
          </select>
        </label>
        <label>
          Plays
          <select
            disabled={p.mode === "loop"}
            value={p.plays}
            onChange={(e) => {
              p.plays = +e.target.value;
              p.configure(p.mode);
            }}
          >
            {Array.from({ length: 10 }, (_, i) => (
              <option key={i}>{i + 1}</option>
            ))}
          </select>
        </label>
        {p.mode === "range" && (
          <>
            <label>
              From
              <select
                value={p.start}
                onChange={(e) =>
                  p.configure(
                    "range",
                    +e.target.value,
                    Math.max(p.end, +e.target.value),
                  )
                }
              >
                {doc.sentences.map((s, i) => (
                  <option key={s.id} value={i}>
                    {i + 1}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Through
              <select
                value={p.end}
                onChange={(e) =>
                  p.configure(
                    "range",
                    Math.min(p.start, +e.target.value),
                    +e.target.value,
                  )
                }
              >
                {doc.sentences.map((s, i) => (
                  <option key={s.id} value={i}>
                    {i + 1}
                  </option>
                ))}
              </select>
            </label>
          </>
        )}
      </div>
      <Transcript doc={doc} index={p.index} p={p} />
      <footer>
        <div className="summary" role="status">
          <strong>
            Sentence {p.index + 1} of {total}
          </strong>
          <span>
            {p.phase}
            {p.plays > 1 && p.mode !== "loop"
              ? " · " + p.pass + "/" + p.plays
              : ""}
          </span>
        </div>
        {p.error && <p role="alert">{p.error}</p>}
        {p.storageWarning && (
          <p>Browser storage unavailable. Settings won’t be saved.</p>
        )}
        <Progress p={p} />
        <div className="transport">
          <button
            aria-label="Restart current sentence"
            title="Restart (R)"
            onClick={() => p.restart()}
          >
            <RotateCcw />
          </button>
          <button
            aria-label="Previous sentence"
            disabled={!p.index}
            onClick={() => p.jump(p.index - 1)}
          >
            <SkipBack />
          </button>
          <button
            className="listen"
            aria-label={p.active ? "Pause playback" : "Play"}
            onClick={() => p.toggle()}
          >
            {p.active ? <Pause /> : <Play />}
          </button>
          <button
            aria-label="Next sentence"
            disabled={p.index === total - 1}
            onClick={() => p.jump(p.index + 1)}
          >
            <SkipForward />
          </button>
          <button aria-label="Stop" onClick={() => p.stop()}>
            <Square size={19} />
          </button>
        </div>
        <p className="keys">
          Space · Play / pause　 ← → · Navigate　 R · Restart　 Esc · Stop
        </p>
      </footer>
    </dialog>,
    document.body,
  );
}
