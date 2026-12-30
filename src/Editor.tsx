import { useRef, useState, useEffect, useEffectEvent } from "react";
import { createPortal } from "react-dom";
import { Library, ExportControls, type Config, type Project } from "./Library";
import Practice from "./Practice";
import {
  ArrowDown,
  ArrowUp,
  Scissors,
  Combine,
  Plus,
  Trash2,
  FolderOpen,
  ListOrdered,
} from "lucide-react";
import type { components } from "./schema";
import { list, request, write, job, type Status, type Speech } from "./speech";

type Schema = components["schemas"];
type Doc = Schema["Document"];
type Line = Schema["Line"];

function atCaret(text: string, end: number) {
  // DOM textarea offsets use UTF-16 and collapse CRLF to one code unit.
  let units = 0,
    points = 0;
  for (const token of text.match(/\r\n|./gsu) ?? []) {
    if (units >= end) break;
    units += token === "\r\n" ? 1 : token.length;
    points += Array.from(token).length;
  }
  return points;
}

export default function Editor({
  input,
  locked,
  onLock,
  restore,
  limit,
  config,
  imported,
  visible = true,
}: {
  input: Speech;
  locked: boolean;
  onLock: (v: boolean) => void;
  restore: (clip: Schema["Clip"] | null) => void;
  limit: number;
  config?: Config;
  imported: (text: string) => void;
  visible?: boolean;
}) {
  const [doc, setDoc] = useState<Doc>();
  const [selected, select] = useState("");
  const [draft, setDraft] = useState("");
  const [adding, add] = useState(false);
  const [error, setError] = useState("");
  const [progress, setProgress] = useState<Status>();
  const [saved, setSaved] = useState<Project[]>();
  const [practice, setPractice] = useState(false);
  const [name, title] = useState("");
  const [gap, silence] = useState(config?.silenceMs ?? 500);
  const [prefs, savePrefs] = useState<Schema["Practice"]>();
  const [saving, report] = useState("");
  const previous = useRef("");
  const nav = visible ? document.getElementById("library-nav") : null;
  const [startup] = useState(config?.startup);
  useEffect(() => {
    if (startup === "library")
      list<Project>("projects")
        .then(setSaved)
        .catch((e) => setError(e.message));
  }, [startup]);
  const area = useRef<HTMLTextAreaElement>(null);
  const row = doc?.sentences.find((r) => r.id === selected);
  const dirty = adding || (!!row && draft !== row.text);
  const payload = JSON.stringify({
    title: name,
    silenceMs: gap,
    practice: prefs,
    voice:
      input.voiceId && input.language === "de-DE"
        ? {
            providerId: input.providerId,
            voiceId: input.voiceId,
            format: input.format,
            synthesisRate: input.synthesisRate,
          }
        : undefined,
  });
  const metadata = useRef(Promise.resolve());
  useEffect(() => {
    if (!doc || !name.trim() || locked) return;
    const key = doc.id + payload;
    if (previous.current === key) {
      report("Saved");
      return;
    }
    report("Saving…");
    const timer = setTimeout(() => {
      metadata.current = metadata.current
        .then(async () => {
          await write("projects/" + doc.id, JSON.parse(payload), "PATCH");
          previous.current = key;
          report("Saved");
        })
        .catch((e) => report("Save failed: " + e.message));
    }, 400);
    return () => clearTimeout(timer);
  }, [doc, payload, locked, name]);
  const saveText = useEffectEvent(() =>
    edit(adding ? "add" : "edit", { text: draft }),
  );
  useEffect(() => {
    if (!dirty || locked || !draft.trim() || error) return;
    const timer = setTimeout(() => saveText(), 1500);
    return () => clearTimeout(timer);
  }, [dirty, draft, locked, error]);
  useEffect(() => {
    if (
      !dirty &&
      !locked &&
      saving !== "Saving…" &&
      !saving.startsWith("Save failed")
    )
      return;
    function warn(e: BeforeUnloadEvent) {
      e.preventDefault();
      e.returnValue = true;
    }
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty, locked, saving]);
  const path = "projects/" + doc?.id;
  const canSpeak = input.language === "de-DE" && !!input.voiceId;
  function choose(r: Line) {
    select(r.id);
    setDraft(r.text);
    add(false);
    setError("");
    setProgress(undefined);
  }
  async function safely(fn: () => Promise<void>) {
    if (locked) return;
    onLock(true);
    setError("");
    setProgress(undefined);
    try {
      await fn();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save changes.");
    } finally {
      onLock(false);
    }
  }
  async function follow(pid: string, id: string) {
    for (;;) {
      const info = await job(id);
      setProgress(info);
      const updated = await request<Doc>("projects/" + pid + "/sentences");
      setDoc(updated);
      if (info.state === "failed") {
        setError(info.error ?? "Recording failed.");
        break;
      }
      if (info.state !== "running" && info.state !== "queued") break;
      await new Promise((resolve) => setTimeout(resolve, 950));
    }
  }
  function open(id?: string, text = input.text) {
    void safely(async () => {
      const result = id
        ? await request<Doc>("projects/" + id + "/sentences")
        : await write<Doc>("projects/analyze", { text });
      if (id || text !== input.text) imported(result.originalText);
      title(result.title);
      silence(Number(result.options.silenceMs ?? config?.silenceMs ?? 500));
      savePrefs(result.options.practice as Schema["Practice"] | undefined);
      previous.current =
        result.id +
        JSON.stringify({
          title: result.title,
          silenceMs: result.options.silenceMs,
          practice: result.options.practice,
          voice: result.options.voice,
        });
      report("Saved");
      setDoc(result);
      restore(result.lastSettings);
      choose(result.sentences[0]);
      setSaved(undefined);
      if (result.activeJob) await follow(result.id, result.activeJob);
    });
  }
  function edit(
    action: Schema["Edit"]["action"],
    opts: { text?: string; position?: number } = {},
  ) {
    if (!doc || !row) return;
    void safely(async () => {
      const cmd: Schema["Edit"] = { action, version: doc.version, ...opts };
      const next = await write<Doc>(
        path + "/sentences/" + row.id,
        cmd,
        "PATCH",
      );
      setDoc(next);
      report("Saved");
      choose(
        action === "add"
          ? next.sentences[row.position + 1]
          : (next.sentences.find((r) => r.id === row.id) ??
              next.sentences[
                Math.min(row.position, next.sentences.length - 1)
              ]),
      );
    });
  }
  function generate(single: boolean) {
    if (!doc || !row) return;
    void safely(async () => {
      const body: Schema["Batch"] = {
        version: doc.version,
        providerId: input.providerId,
        voiceId: input.voiceId,
        synthesisRate: input.synthesisRate,
        format: input.format,
        sentenceIds: single ? [row.id] : null,
        force: single,
      };
      const info = await write<Status>(path + "/generations", body);
      await follow(doc.id, info.id);
    });
  }
  function current(r: Line) {
    const a = r.audio;
    return (
      a?.state === "ready" &&
      a.voiceId === input.voiceId &&
      a.providerId === input.providerId &&
      a.synthesisRate === input.synthesisRate &&
      a.format === input.format
    );
  }
  const audio = row?.audio;
  return (
    <section
      className="editor mt-6 border-t border-ink/20 pt-6"
      aria-label="Sentence editor"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <button
          className="primary"
          disabled={
            locked ||
            dirty ||
            !input.text.trim() ||
            Array.from(input.text).length > limit
          }
          onClick={() => open()}
        >
          <ListOrdered size={19} />
          Analyze Text
        </button>
        {nav &&
          createPortal(
            <button
              disabled={locked || dirty || saving === "Saving…"}
              className="flex items-center gap-1 min-h-11 text-action"
              onClick={() =>
                void safely(async () =>
                  setSaved(await list<Project>("projects")),
                )
              }
            >
              <FolderOpen size={18} />
              Saved projects
            </button>,
            nav,
          )}
      </div>
      {saved && (
        <Library
          items={saved}
          open={open}
          close={() => setSaved(undefined)}
          deleted={(id) => {
            if (doc?.id === id) {
              setDoc(undefined);
              imported("");
              report("");
            }
          }}
          rename={(id, t) => {
            if (doc?.id === id) title(t);
          }}
        />
      )}
      {error && (
        <p role="alert" className="my-3 text-red-800">
          {error}
        </p>
      )}
      {doc && row && (
        <>
          <label className="mt-5">
            Project name
            <input
              className="project-name"
              maxLength={120}
              value={name}
              onChange={(e) => title(e.target.value)}
            />
          </label>
          <small role="status">
            {!name.trim()
              ? "Enter a project name"
              : dirty
                ? "Unsaved sentence · autosaves after typing"
                : saving}
          </small>
          <ExportControls
            pid={doc.id}
            version={doc.version}
            id={row.id}
            gap={gap}
            change={silence}
            disabled={locked || dirty}
          />
          <div className="mt-7 flex flex-wrap items-baseline justify-between">
            <h3 className="font-serif text-3xl">
              {doc.sentences.length}{" "}
              {doc.sentences.length === 1 ? "sentence" : "sentences"}
            </h3>
            <span className="text-sm">
              {doc.sentences.filter(current).length} ready with these settings
            </span>
          </div>
          <details className="my-4">
            <summary className="cursor-pointer text-action">
              Original German text
            </summary>
            <p lang="de" className="whitespace-pre-wrap py-3">
              {doc.originalText}
            </p>
          </details>
          <div className="flex flex-wrap gap-2">
            <button
              disabled={locked || dirty}
              onClick={() => setPractice(true)}
            >
              Start shadowing
            </button>
            {practice && (
              <Practice
                preferences={prefs ?? config?.practice}
                savePreferences={savePrefs}
                doc={doc}
                index={row.position}
                close={(i) => {
                  choose(doc.sentences[i]);
                  setPractice(false);
                }}
              />
            )}
            <button
              className="primary"
              disabled={locked || dirty || !canSpeak}
              onClick={() => generate(false)}
            >
              Generate sentences
            </button>
            <button
              disabled={locked || dirty || !canSpeak}
              onClick={() => generate(true)}
            >
              {audio?.state === "failed"
                ? "Retry selected"
                : audio?.assetId
                  ? "Regenerate selected"
                  : "Generate selected"}
            </button>
          </div>
          {!canSpeak && <p>Select a German voice above to record.</p>}
          {progress && (
            <div role="status" className="mt-3 text-sm">
              Recorded or reused {progress.completed} of {progress.total} ·{" "}
              {progress.state}
              <progress
                aria-label="Sentence generation"
                className="w-full accent-action"
                value={progress.completed}
                max={progress.total}
              />
            </div>
          )}
          <ol className="my-4 max-h-80 overflow-y-auto rounded-xl border border-ink/20 bg-white">
            {doc.sentences.map((r) => (
              <li key={r.id}>
                <button
                  className="line"
                  aria-current={selected === r.id}
                  disabled={dirty}
                  onClick={() => choose(r)}
                >
                  <span className="text-sm tabular-nums">
                    {String(r.position + 1).padStart(2, "0")}
                  </span>
                  <span
                    lang="de"
                    className="min-w-0 flex-1 whitespace-pre-wrap font-serif text-lg text-ink"
                  >
                    {r.text}
                  </span>
                  <span
                    className={
                      r.audio?.state === "failed" ? "text-red-800" : ""
                    }
                  >
                    {r.audio?.state === "ready" && !current(r)
                      ? "Prior settings"
                      : (r.audio?.state ?? "New")}
                  </span>
                </button>
              </li>
            ))}
          </ol>
          <fieldset disabled={locked}>
            <label>
              {adding
                ? "New sentence after " + (row.position + 1)
                : "Sentence " + (row.position + 1)}
              <textarea
                ref={area}
                lang="de"
                rows={3}
                className="w-full rounded-lg border border-ink/30 bg-white p-3 font-serif text-xl font-normal"
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
              />
            </label>
            <div className="flex flex-wrap gap-1">
              {dirty ? (
                <>
                  <button
                    className="primary"
                    disabled={!draft.trim()}
                    onClick={() =>
                      edit(adding ? "add" : "edit", { text: draft })
                    }
                  >
                    Save
                  </button>
                  <button onClick={() => choose(row)}>Cancel</button>
                </>
              ) : (
                <>
                  <button
                    onClick={() =>
                      edit("split", {
                        position: atCaret(
                          row.text,
                          area.current?.selectionStart ?? 0,
                        ),
                      })
                    }
                  >
                    <Scissors size={16} />
                    Split at cursor
                  </button>
                  <button
                    disabled={row.position === doc.sentences.length - 1}
                    onClick={() => edit("merge")}
                  >
                    <Combine size={16} />
                    Merge next
                  </button>
                  <button
                    onClick={() => {
                      add(true);
                      setDraft("");
                      area.current?.focus();
                    }}
                  >
                    <Plus size={16} />
                    Add
                  </button>
                  <button
                    aria-label="Move up"
                    disabled={!row.position}
                    onClick={() => edit("move", { position: row.position - 1 })}
                  >
                    <ArrowUp size={18} />
                  </button>
                  <button
                    aria-label="Move down"
                    disabled={row.position === doc.sentences.length - 1}
                    onClick={() => edit("move", { position: row.position + 1 })}
                  >
                    <ArrowDown size={18} />
                  </button>
                  <button
                    aria-label="Delete sentence"
                    disabled={doc.sentences.length === 1}
                    onClick={() => {
                      if (window.confirm("Delete this sentence?"))
                        edit("delete");
                    }}
                  >
                    <Trash2 size={17} />
                  </button>
                </>
              )}
            </div>
          </fieldset>
          {audio?.error && <p className="text-red-800">{audio.error}</p>}
          {!dirty && audio?.assetId && (
            <div className="my-4">
              <p className="mb-2 text-sm">
                Sentence {row.position + 1} ·{" "}
                {((audio.durationMs ?? 0) / 1000).toFixed(2)} s ·{" "}
                {audio.format.toUpperCase()} · {audio.synthesisRate}×
              </p>
              <audio
                className="w-full"
                controls
                aria-label="Sentence preview"
                src={"/api/v1/assets/" + audio.assetId}
              />
            </div>
          )}
        </>
      )}
    </section>
  );
}
