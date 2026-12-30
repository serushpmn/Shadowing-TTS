import {
  useEffect,
  useEffectEvent,
  useMemo,
  useReducer,
  useRef,
  useState,
} from "react";
import {
  AudioLines,
  Download,
  Pause,
  Play,
  SkipBack,
  SkipForward,
  Square,
} from "lucide-react";
import type { Project } from "./Library";
import { job, list, request, write, type Speech, type Status } from "./speech";
import {
  automaticPauseSeconds,
  bulkProblem,
  bulkTransport,
  defaultBulkSettings,
  detectLines,
  overallProgress,
  savedBulkSettings,
  type BulkDocument,
  type BulkSettings,
} from "./bulk";
import type { Transport } from "./transport";
import "./bulk.css";

const projectKey = "echo.bulk.project";

function PlaybackProgress({
  player,
  count,
}: {
  player: Transport;
  count: number;
}) {
  const [, tick] = useReducer((n) => n + 1, 0);
  useEffect(() => {
    if (!player.active) return;
    const timer = window.setInterval(tick, 100);
    return () => window.clearInterval(timer);
  }, [player, player.phase]);
  const progress = overallProgress(player, count);
  const resting = ["Your turn", "Break paused"].includes(player.phase);
  return (
    <div className="bulk-progress">
      <label>
        Overall playback progress
        <progress
          max={1}
          value={progress}
          aria-label="Overall playback progress"
        />
      </label>
      <div>
        <span>{Math.floor(progress * 100)}% complete</span>
        <span className="bulk-countdown" aria-label="Remaining pause time">
          {resting
            ? `${(player.wait / 1000).toFixed(1)} s practice time${player.phase === "Break paused" ? " · paused" : ""}`
            : `${player.time.toFixed(1)} / ${player.duration.toFixed(1)} s`}
        </span>
      </div>
    </div>
  );
}

type Session = { document: BulkDocument; player: Transport };

export default function BulkRepetition({
  input,
  limit,
  locked,
  onLock,
}: {
  input: Speech;
  limit: number;
  locked: boolean;
  onLock: (value: boolean) => void;
}) {
  const [text, setText] = useState("");
  const [settings, configure] = useState<BulkSettings>({
    ...defaultBulkSettings,
  });
  const [doc, setDoc] = useState<BulkDocument>();
  const [session, setSession] = useState<Session>();
  const [projects, setProjects] = useState<Project[]>([]);
  const [working, setWorking] = useState(false);
  const [status, report] = useState("");
  const [error, fail] = useState("");
  const [storageWarning, storageFailed] = useState(false);
  const epoch = useRef(0);
  const [, draw] = useReducer((n) => n + 1, 0);
  const preview = useRef<HTMLOListElement>(null);
  const lines = useMemo(() => detectLines(text), [text]);
  const problem = useMemo(
    () => bulkProblem(text, settings, limit),
    [text, settings, limit],
  );
  const player = session?.player;
  const canGenerate =
    input.language === "de-DE" && !!input.voiceId && !!input.providerId;

  function remember(id: string) {
    try {
      localStorage.setItem(projectKey, id);
    } catch {
      storageFailed(true);
    }
  }
  function ready(document: BulkDocument) {
    return (
      document.sentences.length > 0 &&
      document.sentences.every(
        (s) => s.audio?.state === "ready" && !!s.audio.assetId,
      )
    );
  }
  const canUseSaved =
    !!doc &&
    doc.originalText === text &&
    doc.sentences.length === lines.length &&
    doc.sentences.every((s, i) => s.text === lines[i]) &&
    ready(doc);
  function show(document: BulkDocument, options: BulkSettings) {
    const next = bulkTransport(document, options);
    next.notify = draw;
    setSession({ document, player: next });
  }
  async function run(action: (current: () => boolean) => Promise<void>) {
    const ticket = ++epoch.current;
    const current = () => ticket === epoch.current;
    setWorking(true);
    onLock(true);
    fail("");
    try {
      await action(current);
    } catch (e) {
      if (current())
        fail(
          e instanceof Error
            ? e.message
            : "Could not prepare your lines. Retry after checking the speech service.",
        );
    } finally {
      if (current()) {
        setWorking(false);
        onLock(false);
      }
    }
  }
  async function follow(
    document: BulkDocument,
    id: string,
    current: () => boolean,
  ): Promise<BulkDocument> {
    let updated = document;
    while (current()) {
      const info = await job(id);
      if (!current()) return updated;
      updated = await request<BulkDocument>(
        `projects/${document.id}/sentences`,
      );
      if (!current()) return updated;
      setDoc(updated);
      report(
        `Audio ready for ${info.completed} of ${info.total} lines · ${info.state}`,
      );
      if (info.state === "succeeded") return updated;
      if (!["queued", "running"].includes(info.state))
        throw Error(
          info.error ??
            "Audio preparation stopped. Retry to reuse completed clips.",
        );
      await new Promise((resolve) => window.setTimeout(resolve, 750));
    }
    return updated;
  }
  function refreshProjects(current: () => boolean) {
    return list<Project>("projects").then((items) => {
      if (current()) setProjects(items.filter((p) => p.inputMode === "lines"));
    });
  }
  function open(id: string) {
    setSession(undefined);
    void run(async (current) => {
      report("Opening saved lines…");
      let document = await request<BulkDocument>(`projects/${id}/sentences`);
      if (!current()) return;
      if (document.options.inputMode !== "lines")
        throw Error("Choose a project created in Bulk Repetition Mode.");
      setDoc(document);
      const original = detectLines(document.originalText);
      const unchanged =
        document.sentences.length === original.length &&
        document.sentences.every((s, i) => s.text === original[i]);
      setText(
        unchanged
          ? document.originalText
          : document.sentences.map((s) => s.text).join("\n"),
      );
      const options = savedBulkSettings(document.options.bulk);
      configure(options);
      remember(document.id);
      if (document.activeJob)
        document = await follow(document, document.activeJob, current);
      if (!current()) return;
      setDoc(document);
      if (ready(document)) show(document, options);
      report(
        ready(document)
          ? "Saved audio loaded. Playback stays paused until you start or resume."
          : "Prepare audio to generate missing lines. Completed clips will be reused.",
      );
    });
  }
  const restoreInitial = useEffectEvent(() => {
    let live = true;
    void refreshProjects(() => live).catch((e) => {
      if (live) fail(e.message);
    });
    try {
      const id = localStorage.getItem(projectKey);
      if (id) open(id);
    } catch {
      storageFailed(true);
    }
    return () => {
      live = false;
      epoch.current++;
      onLock(false);
    };
  });
  useEffect(() => restoreInitial(), []);
  useEffect(() => {
    if (!session) return;
    const p = session.player;
    const save = () => p.save();
    window.addEventListener("pagehide", save);
    const timer = window.setInterval(() => {
      if (p.active) p.save();
    }, 1000);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("pagehide", save);
      p.save();
      p.dispose();
      p.notify = () => {};
    };
  }, [session]);
  useEffect(() => {
    if (!player || !preview.current) return;
    const line = preview.current.children[player.index] as
      HTMLElement | undefined;
    line?.scrollIntoView?.({ block: "nearest", behavior: "auto" });
  }, [player, player?.index]);

  function prepare() {
    if (problem || (!canGenerate && !canUseSaved) || working || locked) return;
    void run(async (current) => {
      report("Saving lines and repetition settings…");
      let document =
        doc &&
        doc.originalText === text &&
        doc.sentences.length === lines.length &&
        doc.sentences.every((s, i) => s.text === lines[i])
          ? await request<BulkDocument>(`projects/${doc.id}/sentences`)
          : await write<BulkDocument>("projects/analyze", {
              text,
              splitMode: "lines",
            });
      if (!current()) return;
      if (
        document.originalText !== text ||
        document.sentences.length !== lines.length ||
        !document.sentences.every((s, i) => s.text === lines[i])
      ) {
        document = await write<BulkDocument>("projects/analyze", {
          text,
          splitMode: "lines",
        });
        if (!current()) return;
      }
      setDoc(document);
      remember(document.id);
      if (document.activeJob)
        document = await follow(document, document.activeJob, current);
      if (!current()) return;
      await write(`projects/${document.id}`, { bulk: settings }, "PATCH");
      if (!current()) return;
      const matches =
        ready(document) &&
        (!canGenerate ||
          document.sentences.every((s) => {
            const audio = s.audio!;
            return (
              audio.voiceId === input.voiceId &&
              audio.providerId === input.providerId &&
              audio.synthesisRate === input.synthesisRate &&
              audio.format === input.format
            );
          }));
      if (!matches) {
        if (!canGenerate)
          throw Error(
            "Some saved audio is missing. Start the speech service and select a German voice to regenerate it.",
          );
        const info = await write<Status>(
          `projects/${document.id}/generations`,
          {
            version: document.version,
            providerId: input.providerId,
            voiceId: input.voiceId,
            synthesisRate: input.synthesisRate,
            format: input.format,
            force: false,
          },
        );
        if (!current()) return;
        document = await follow(document, info.id, current);
      }
      if (!current()) return;
      if (!ready(document))
        throw Error(
          "Some audio is missing. Prepare again to retry those lines.",
        );
      setDoc(document);
      show(document, settings);
      report(
        "Audio is ready. Each saved clip will be reused for every repetition.",
      );
      await refreshProjects(current);
    });
  }
  function editSetup() {
    player?.stop();
    setSession(undefined);
    report(
      "Update your settings, then prepare audio. Matching clips will be reused.",
    );
  }
  function playPause() {
    if (!player) return;
    if (!player.active)
      document.querySelectorAll("audio").forEach((a) => a.pause());
    player.toggle();
  }
  function downloadMp3() {
    if (!session || working || locked) return;
    const prepared = session.document;
    void run(async (current) => {
      report("Preparing your practice MP3…");
      const result = await write<{ assetId: string }>(
        `projects/${prepared.id}/exports`,
        { version: prepared.version, format: "mp3", gapMs: 0, bulk: settings },
      );
      if (!current()) return;
      const link = document.createElement("a");
      link.href = `/api/v1/assets/${result.assetId}?download=true`;
      link.download = "";
      document.body.append(link);
      link.click();
      link.remove();
      report(
        "MP3 ready. It includes all repetitions, pauses and playback speed.",
      );
    });
  }

  return (
    <section className="bulk" aria-labelledby="bulk-title" aria-busy={working}>
      <header className="bulk-heading">
        <h2 id="bulk-title">Bulk Repetition Mode</h2>
        <p>
          One line at a time. Listen, practise, then repeat before moving on.
        </p>
      </header>
      {projects.length > 0 && (
        <label>
          Saved bulk project
          <select
            value={doc?.id ?? ""}
            disabled={working || locked}
            onChange={(e) => {
              if (e.target.value) open(e.target.value);
            }}
          >
            <option value="">Choose saved lines</option>
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.title}
              </option>
            ))}
          </select>
        </label>
      )}
      <fieldset disabled={working || locked || !!session}>
        <label htmlFor="bulk-text">
          Bulk text · one audio unit per non-empty line
        </label>
        <textarea
          id="bulk-text"
          name="bulkText"
          lang="de"
          rows={8}
          placeholder={"Guten Morgen!\nWie geht es dir heute?"}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onPaste={(e) => {
            if (
              e.currentTarget.selectionStart === 0 &&
              e.currentTarget.selectionEnd === e.currentTarget.value.length
            ) {
              const raw = e.clipboardData.getData("text/plain");
              if (raw) {
                e.preventDefault();
                setText(raw);
              }
            }
          }}
        />
        <p className="bulk-hint">
          {Array.from(text).length.toLocaleString()} / {limit.toLocaleString()}{" "}
          characters · {lines.length} non-empty lines · limit 500
        </p>
        <div className="bulk-settings">
          <label>
            Repetitions per line
            <input
              name="repetitions"
              type="number"
              min={1}
              max={100}
              step={1}
              value={settings.repetitions}
              onChange={(e) =>
                configure({ ...settings, repetitions: Number(e.target.value) })
              }
            />
          </label>
          <label>
            Pause mode
            <select
              value={settings.pauseMode}
              onChange={(e) =>
                configure({
                  ...settings,
                  pauseMode: e.target.value as BulkSettings["pauseMode"],
                })
              }
            >
              <option value="automatic">Automatic</option>
              <option value="manual">Manual</option>
            </select>
          </label>
          {settings.pauseMode === "manual" && (
            <label>
              Pause between repetitions (seconds)
              <input
                name="manualPauseSeconds"
                type="number"
                min={0}
                max={120}
                step={0.5}
                value={settings.manualPauseSeconds}
                onChange={(e) =>
                  configure({
                    ...settings,
                    manualPauseSeconds: Number(e.target.value),
                  })
                }
              />
            </label>
          )}
          <label>
            Pause between lines (seconds)
            <input
              name="linePauseSeconds"
              type="number"
              min={0}
              max={120}
              step={0.5}
              value={settings.linePauseSeconds}
              onChange={(e) =>
                configure({
                  ...settings,
                  linePauseSeconds: Number(e.target.value),
                })
              }
            />
          </label>
          <label>
            Playback speed
            <select
              value={settings.playbackRate}
              onChange={(e) =>
                configure({ ...settings, playbackRate: Number(e.target.value) })
              }
            >
              {Array.from({ length: 11 }, (_, i) => (i + 5) / 10).map(
                (rate) => (
                  <option key={rate} value={rate}>
                    {rate}×
                  </option>
                ),
              )}
            </select>
          </label>
        </div>
        {settings.pauseMode === "automatic" && (
          <p className="bulk-hint">
            Automatic pauses use the longer of playback duration or estimated
            reading time, plus 0.5 s, within 2.5–120 s. Slower playback gives
            you more practice time.
          </p>
        )}
      </fieldset>
      {problem && text.length > 0 && !session && (
        <p role="alert" className="bulk-error">
          {problem}
        </p>
      )}
      {!canGenerate && !session && (
        <p className="bulk-hint">
          Select an available German voice above to prepare audio. Saved audio
          can still be played while the engine is offline.
        </p>
      )}
      <div className="bulk-actions">
        {!session && (
          <button
            className="primary"
            disabled={
              working || locked || !!problem || (!canGenerate && !canUseSaved)
            }
            onClick={prepare}
          >
            <AudioLines aria-hidden size={18} />
            {working ? "Preparing audio…" : "Prepare audio"}
          </button>
        )}
        {session && (
          <button disabled={working || locked} onClick={downloadMp3}>
            <Download aria-hidden size={18} />
            {working ? "Preparing MP3…" : "Download MP3"}
          </button>
        )}
        {session && (
          <button disabled={working} onClick={editSetup}>
            Edit setup
          </button>
        )}
      </div>
      <p role="status" className="bulk-hint">
        {status}
      </p>
      {session && (
        <p className="bulk-hint">
          Playback uses the prepared audio. To apply a different voice or
          synthesis speed from above, choose Edit setup and prepare again.
        </p>
      )}
      {session && (
        <p className="bulk-hint">
          MP3 includes every repetition, practice pause, line gap and playback
          speed, with no pause at the end. Maximum export length: 30 minutes.
        </p>
      )}
      {error && (
        <p role="alert" className="bulk-error">
          {error}
        </p>
      )}
      {(storageWarning || player?.storageWarning) && (
        <p role="alert">
          Browser storage is unavailable. Prepared projects remain in your
          library, but playback position may not survive a refresh.
        </p>
      )}
      <div className="bulk-preview-heading">
        <h3>Detected lines</h3>
        <span>
          {lines.length} audio units · {settings.repetitions} plays each
        </span>
      </div>
      {lines.length === 0 ? (
        <p className="bulk-hint">
          Paste your text above to preview the line order. Blank lines are
          ignored.
        </p>
      ) : (
        <ol className="bulk-lines" ref={preview}>
          {lines.slice(0, 500).map((line, index) => (
            <li key={index}>
              <button
                disabled={!player}
                aria-current={player?.index === index ? "true" : undefined}
                onClick={() => player?.jump(index)}
              >
                <span className="bulk-number">
                  {String(index + 1).padStart(2, "0")}
                </span>
                <span lang="de">{line}</span>
                {player && (
                  <small>
                    {settings.pauseMode === "automatic"
                      ? `≈ ${automaticPauseSeconds(line, (session.document.sentences[index]?.audio?.durationMs ?? 0) / 1000, settings.playbackRate).toFixed(1)} s pause`
                      : `${settings.manualPauseSeconds} s pause`}
                  </small>
                )}
              </button>
            </li>
          ))}
        </ol>
      )}
      {session && player && (
        <section
          className="bulk-player"
          aria-label="Bulk playback controls"
          onKeyDown={(e) => {
            if (
              e.ctrlKey ||
              e.altKey ||
              e.metaKey ||
              (e.target as HTMLElement).closest("input,select,textarea")
            )
              return;
            const actions: Record<string, () => void> = {
              ArrowLeft: () => player.jump(player.index - 1),
              ArrowRight: () => player.jump(player.index + 1),
              Escape: () => player.stop(),
            };
            if (e.key === " " && !(e.target as HTMLElement).closest("button")) {
              e.preventDefault();
              if (!e.repeat) playPause();
            } else if (actions[e.key]) {
              e.preventDefault();
              if (!e.repeat) actions[e.key]();
            }
          }}
        >
          <div className="bulk-now" role="status">
            <strong>
              Line {player.index + 1} of {session.document.sentences.length} ·
              Repetition {player.pass} of {player.plays}
            </strong>
            <span>{player.phase}</span>
          </div>
          <p className="bulk-current" lang="de">
            {session.document.sentences[player.index].text}
          </p>
          <PlaybackProgress
            player={player}
            count={session.document.sentences.length}
          />
          {player.error && (
            <p role="alert" className="bulk-error">
              {player.error}
            </p>
          )}
          <div className="bulk-actions">
            <button
              disabled={player.index === 0}
              onClick={() => player.jump(player.index - 1)}
            >
              <SkipBack aria-hidden size={18} />
              Previous line
            </button>
            <button className="primary" onClick={playPause}>
              {player.active ? (
                <Pause aria-hidden size={18} />
              ) : (
                <Play aria-hidden size={18} />
              )}
              {player.active
                ? "Pause"
                : ["Paused", "Break paused"].includes(player.phase)
                  ? "Resume"
                  : player.phase === "Finished"
                    ? "Start again"
                    : "Start"}
            </button>
            <button
              disabled={player.index === session.document.sentences.length - 1}
              onClick={() => player.jump(player.index + 1)}
            >
              <SkipForward aria-hidden size={18} />
              Next line
            </button>
            <button onClick={() => player.stop()}>
              <Square aria-hidden size={18} />
              Stop
            </button>
          </div>
          <p className="bulk-hint">
            After the last repetition, the practice pause plus the line gap
            comes before the next line. No pause at the end of the session. Use
            Edit setup to change settings.
          </p>
        </section>
      )}
    </section>
  );
}
