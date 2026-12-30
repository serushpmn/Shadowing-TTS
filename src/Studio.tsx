import { useEffect, useRef, useState } from "react";
import Editor from "./Editor";
import BulkRepetition from "./BulkRepetition";
import type { Config } from "./Library";
import type { components } from "./schema";
import { Download, AudioLines, RefreshCw } from "lucide-react";
import {
  generate,
  job,
  list,
  type Provider,
  type Voice,
  type Speech,
  type Language,
  type Status,
} from "./speech";

export default function Studio({ config }: { config?: Config }) {
  const [initial] = useState(config);
  const preferredEngine = useRef(initial?.providerId ?? "");
  const [text, setText] = useState("");
  const [providers, setProviders] = useState<Provider[]>([]);
  const [engine, setEngine] = useState("");
  const [languages, setLanguages] = useState<Language[]>([]);
  const [language, setLanguage] = useState("");
  const [voices, setVoices] = useState<Voice[]>([]);
  const [voice, setVoice] = useState("");
  const [rate, setRate] = useState(initial?.synthesisRate ?? 1);
  const [format, setFormat] = useState<Speech["format"]>("wav");
  const [notice, setNotice] = useState("Finding local voices…");
  const [attempt, retry] = useState(0);
  const [recording, setBusy] = useState(false);
  const [editing, setEditing] = useState(false);
  const [mode, setMode] = useState<"studio" | "bulk">(() =>
    window.location.hash === "#bulk" ? "bulk" : "studio",
  );
  const [pending, restore] = useState<components["schemas"]["Clip"] | null>(
    null,
  );
  const busy = recording || editing;
  const [status, setStatus] = useState("");
  const [result, setResult] = useState<Status>();
  const [error, setError] = useState("");
  const caps = providers.find((p) => p.id === engine)?.capabilities;
  const count = Array.from(text).length;
  const limit = caps?.maxChars ?? 20000;

  useEffect(() => {
    if (!pending || !caps || !voices.length) return;
    if (
      pending.providerId === engine &&
      voices.some((v) => v.id === pending.voiceId) &&
      caps.formats.includes(pending.format as Speech["format"])
    ) {
      setVoice(pending.voiceId);
      setFormat(pending.format as Speech["format"]);
      setRate(pending.synthesisRate);
    } else {
      setNotice(
        "Saved speech settings unavailable. Choose a voice before recording.",
      );
      setVoice("");
    }
    restore(null);
  }, [pending, engine, caps, voices]);

  useEffect(() => {
    let active = true;
    list<Provider>("providers")
      .then((items) => {
        if (!active) return;
        const selected = preferredEngine.current
          ? items.find((p) => p.id === preferredEngine.current)
          : items.find((p) => p.state === "ready");
        setProviders(items);
        setEngine(selected?.id ?? "");
        if (preferredEngine.current && selected?.state !== "ready")
          setNotice(
            "Preferred engine unavailable. Start it or choose another engine.",
          );
        else if (!selected)
          setNotice(items[0]?.message ?? "No speech engine available.");
      })
      .catch((e) => {
        if (active) setNotice(e.message);
      });
    return () => {
      active = false;
    };
  }, [attempt]);
  useEffect(() => {
    if (!engine || !caps) return;
    let active = true;
    list<Language>("providers/" + engine + "/languages")
      .then((items) => {
        if (!active) return;
        setLanguages(items);
        setLanguage(
          items.find((l) => l.tag === (initial?.language ?? "de-DE"))?.tag ??
            items[0]?.tag ??
            "",
        );
        setFormat(
          initial && caps.formats.includes(initial.format)
            ? initial.format
            : caps.formats[0],
        );
        if (!items.length) setNotice("No languages available.");
      })
      .catch((e) => {
        if (active) setNotice(e.message);
      });
    return () => {
      active = false;
    };
  }, [engine, caps, initial]);
  useEffect(() => {
    if (!language || !engine) return;
    let active = true;
    list<Voice>(
      "providers/" +
        engine +
        "/voices?language=" +
        encodeURIComponent(language),
    )
      .then((items) => {
        if (!active) return;
        setVoices(items);
        const preferred =
          initial?.voiceId &&
          initial.providerId === engine &&
          initial.language === language
            ? initial.voiceId
            : "";
        setVoice(
          preferred
            ? (items.find((x) => x.id === preferred)?.id ?? "")
            : (items[0]?.id ?? ""),
        );
        setNotice(
          preferred && !items.some((x) => x.id === preferred)
            ? "Default voice unavailable. Choose a voice."
            : items.length
              ? ""
              : "No compatible voices enabled for this language.",
        );
      })
      .catch((e) => {
        if (active) setNotice(e.message);
      });
    return () => {
      active = false;
    };
  }, [engine, language, initial]);

  async function record() {
    setBusy(true);
    setError("");
    setStatus("Submitting…");
    setResult(undefined);
    try {
      let current = await generate({
        text,
        language,
        providerId: engine,
        voiceId: voice,
        synthesisRate: rate,
        format,
      });
      while (["queued", "running"].includes(current.state)) {
        setStatus(
          current.state === "queued"
            ? "Queued…"
            : current.stage === "saving"
              ? "Saving audio…"
              : "Generating speech…",
        );
        await new Promise((resolve) => setTimeout(resolve, 750));
        current = await job(current.id);
      }
      if (!current.assetId) throw Error(current.error ?? "Recording failed.");
      setResult(current);
      setStatus(
        "Ready in " + ((current.durationMs ?? 0) / 1000).toFixed(1) + " s",
      );
    } catch (e) {
      setStatus("");
      setError(e instanceof Error ? e.message : "Generation failed.");
    } finally {
      setBusy(false);
    }
  }
  const url = "/api/v1/assets/" + result?.assetId;
  return (
    <section className="studio my-10" aria-labelledby="speech-title">
      <nav className="workspace-modes" aria-label="Workspace mode">
        {(["studio", "bulk"] as const).map((value) => (
          <button
            key={value}
            type="button"
            aria-pressed={mode === value}
            disabled={busy}
            onClick={() => {
              document.querySelectorAll("audio").forEach((a) => a.pause());
              setMode(value);
              window.history.replaceState(
                null,
                "",
                value === "bulk"
                  ? "#bulk"
                  : window.location.pathname + window.location.search,
              );
            }}
          >
            {value === "bulk" ? "Bulk repetition" : "Sentence studio"}
          </button>
        ))}
      </nav>
      <div className="flex items-center justify-between gap-2">
        <h2 id="speech-title" className="font-serif text-3xl">
          Text to speech
        </h2>
        <button
          type="button"
          disabled={busy}
          className="flex items-center gap-2 text-action"
          onClick={() => {
            setEngine("");
            setLanguage("");
            setVoice("");
            setLanguages([]);
            setVoices([]);
            setRate(1);
            setNotice("Finding local voices…");
            retry((x) => x + 1);
          }}
        >
          <RefreshCw size={16} aria-hidden />
          Refresh voices
        </button>
      </div>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void record();
        }}
      >
        <fieldset disabled={busy} className="mt-5 min-w-0">
          <div
            hidden={mode === "bulk"}
            className="rounded-xl border border-ink/25 bg-white p-5 focus-within:border-action"
          >
            <textarea
              lang={language || "de"}
              aria-label="Text to speak"
              rows={5}
              className="block w-full resize-y font-serif text-xl leading-relaxed placeholder:text-ink/55"
              placeholder="Guten Morgen! Wie geht es dir heute?"
              value={text}
              onPaste={(e) => {
                const field = e.currentTarget;
                if (
                  field.selectionStart === 0 &&
                  field.selectionEnd === field.value.length
                ) {
                  const raw = e.clipboardData.getData("text/plain");
                  if (raw) {
                    e.preventDefault();
                    setText(raw);
                  }
                }
              }}
              onChange={(e) => setText(e.target.value)}
            />
            <div
              className={
                "text-right text-sm tabular-nums " +
                (count > limit ? "text-red-800" : "text-ink/70")
              }
            >
              {count} / {limit} characters
            </div>
          </div>
          {notice && (
            <p role="status" className="my-4 text-sm">
              {notice}
            </p>
          )}
          <div className="my-5 grid grid-cols-2 gap-4 sm:grid-cols-4">
            {providers.length > 1 && (
              <label>
                Engine
                <select
                  value={engine}
                  onChange={(e) => {
                    preferredEngine.current = e.target.value;
                    setLanguage("");
                    setVoice("");
                    setLanguages([]);
                    setVoices([]);
                    setRate(1);
                    setEngine(e.target.value);
                  }}
                >
                  {!engine && <option value="">Choose engine</option>}
                  {providers.map((p) => (
                    <option key={p.id} disabled={!p.capabilities} value={p.id}>
                      {p.label}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <label>
              Language
              <select
                disabled={!languages.length}
                value={language}
                onChange={(e) => {
                  setLanguage(e.target.value);
                  setVoices([]);
                  setVoice("");
                  setNotice("Loading voices…");
                }}
              >
                {languages.map((l) => (
                  <option key={l.tag} value={l.tag}>
                    {l.label}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Voice
              <select
                disabled={!voices.length}
                value={voice}
                onChange={(e) => setVoice(e.target.value)}
              >
                {!voice && <option value="">Choose voice</option>}
                {voices.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.label}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Format
              <select
                disabled={!caps}
                value={format}
                onChange={(e) => setFormat(e.target.value as Speech["format"])}
              >
                {caps?.formats.map((f) => (
                  <option key={f} value={f}>
                    {f.toUpperCase()}
                  </option>
                ))}
              </select>
            </label>
            {caps?.synthesisRate && (
              <label>
                Speed · {rate}×
                <input
                  type="range"
                  {...caps.synthesisRate}
                  value={rate}
                  onChange={(e) => setRate(+e.target.value)}
                />
              </label>
            )}
          </div>
          {mode === "studio" && (
            <button
              disabled={
                busy || !text.trim() || count > limit || !voice || !caps
              }
              title="Record the entire text as one file"
              className="flex w-full items-center justify-center gap-3 rounded-lg bg-action p-3 font-medium text-white hover:bg-teal-900"
            >
              <AudioLines aria-hidden />
              {recording ? "Generating…" : "Generate audio"}
            </button>
          )}
        </fieldset>
      </form>
      <p className="mt-4 text-sm" role="status">
        {status}
      </p>
      {error && (
        <p className="text-red-800" role="alert">
          {error}
        </p>
      )}
      {result && mode === "studio" && (
        <div className="mt-3 flex flex-wrap items-center gap-4">
          <audio
            aria-label="Recording preview"
            controls
            src={url}
            className="min-w-0 flex-1 basis-60"
          />
          <a
            className="flex items-center gap-2 text-action"
            href={url + "?download=true"}
            download
          >
            <Download size={18} aria-hidden />
            Download audio
          </a>
        </div>
      )}
      {mode === "bulk" && (
        <BulkRepetition
          input={{
            text: "",
            providerId: engine,
            language,
            voiceId: voice,
            synthesisRate: rate,
            format,
          }}
          limit={limit}
          locked={recording}
          onLock={setEditing}
        />
      )}
      <div hidden={mode === "bulk"}>
        <Editor
          visible={mode === "studio"}
          config={config}
          imported={setText}
          input={{
            text,
            providerId: engine,
            language,
            voiceId: voice,
            synthesisRate: rate,
            format,
          }}
          locked={busy}
          onLock={setEditing}
          limit={limit}
          restore={restore}
        />
      </div>
    </section>
  );
}
