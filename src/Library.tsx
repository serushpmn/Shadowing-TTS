import { useEffect, useRef, useState, type ReactNode } from "react";
import { X, Trash2, Pencil, Download } from "lucide-react";
import type { components } from "./schema";
import {
  request,
  write,
  type Provider,
  type Voice,
  type Language,
  list,
} from "./speech";
export type Config = components["schemas"]["Settings"];
export type Project = {
  id: string;
  title: string;
  updatedAt: string;
  createdAt: string;
  count: number;
  ready: number;
  missing: number;
  failed: number;
  active: boolean;
  inputMode?: "sentences" | "lines";
};
export function Panel({
  title,
  children,
  close,
}: {
  title: string;
  children: ReactNode;
  close: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog className="panel" ref={ref} aria-label={title} onCancel={close}>
      <header>
        <h2>{title}</h2>
        <button aria-label="Close" onClick={close}>
          <X size={20} />
        </button>
      </header>
      {children}
    </dialog>
  );
}
export function Library({
  items,
  open,
  close,
  deleted,
  rename,
}: {
  items: Project[];
  open: (id?: string, text?: string) => void;
  close: () => void;
  deleted: (id: string) => void;
  rename: (id: string, title: string) => void;
}) {
  const [rows, set] = useState(items);
  const [q, search] = useState("");
  const [sort, order] = useState<"updatedAt" | "createdAt">("updatedAt");
  const [message, msg] = useState("");
  const [draft, title] = useState("");
  const [trash, setTrash] = useState<{ id: string; title: string }[]>([]);
  const [working, setWorking] = useState(false);
  async function trashAction(id: string, permanent = false) {
    if (
      permanent &&
      !confirm(
        "Permanently delete this project and its audio? This cannot be undone.",
      )
    )
      return;
    setWorking(true);
    msg(permanent ? "Deleting permanently…" : "Restoring…");
    try {
      await write(
        permanent ? "trash/" + id : "projects/" + id + "/restore",
        {},
        permanent ? "DELETE" : "POST",
      );
      setTrash(await list("trash"));
      set(await list<Project>("projects"));
      msg(permanent ? "Project permanently deleted." : "Project restored.");
    } catch (e) {
      msg((e as Error).message);
    } finally {
      setWorking(false);
    }
  }
  const [recordings, audio] = useState<
    {
      id: string;
      title: string;
      format: string;
      createdAt: string;
      duration: number;
      available: boolean;
      kind: string;
    }[]
  >();
  const results = rows
    .filter((p) => p.title.toLocaleLowerCase().includes(q.toLocaleLowerCase()))
    .sort((a, b) => b[sort].localeCompare(a[sort]));
  async function action(p: Project, remove = false) {
    try {
      if (remove) {
        if (
          !confirm(
            "Delete “" + p.title + "” to Trash? You can restore it later.",
          )
        )
          return;
        const res = await write<{ pending: number }>(
          "projects/" + p.id,
          {},
          "DELETE",
        );
        set(rows.filter((x) => x.id !== p.id));
        audio(undefined);
        deleted(p.id);
        msg(
          res.pending
            ? "Run storage cleanup after closing playback."
            : "Project deleted.",
        );
      } else {
        const value = prompt("Rename project", p.title);
        if (!value?.trim() || value === p.title) return;
        await write("projects/" + p.id, { title: value }, "PATCH");
        set(
          rows.map((x) =>
            x.id === p.id
              ? { ...x, title: value, updatedAt: new Date().toISOString() }
              : x,
          ),
        );
        rename(p.id, value);
        msg("Name saved.");
      }
    } catch (e) {
      msg((e as Error).message);
    }
  }
  return (
    <Panel title="Project library" close={close}>
      <p>
        {rows.length} projects · {rows.reduce((n, r) => n + r.ready, 0)}{" "}
        recorded sentences
      </p>
      <div className="filters">
        <input
          type="search"
          aria-label="Search projects"
          placeholder="Search projects…"
          value={q}
          onChange={(e) => search(e.target.value)}
        />
        <select
          aria-label="Sort projects"
          value={sort}
          onChange={(e) => order(e.target.value as typeof sort)}
        >
          <option value="updatedAt">Recently modified</option>
          <option value="createdAt">Newest first</option>
        </select>
      </div>
      <p role="status">{message}</p>
      <div className="max-h-60 overflow-auto">
        {results.map((p) => (
          <article key={p.id}>
            <button className="project-title" onClick={() => open(p.id)}>
              {p.title}
            </button>
            <button
              aria-label={"Rename " + p.title}
              onClick={() => void action(p)}
            >
              <Pencil size={16} />
            </button>
            <button
              aria-label={"Delete " + p.title}
              disabled={p.active}
              onClick={() => void action(p, true)}
            >
              <Trash2 size={16} />
            </button>
            <small>
              {p.ready}/{p.count} recorded {p.active ? "· Processing" : ""}
              {p.missing ? " · " + p.missing + " missing" : ""}
              {p.failed ? " · " + p.failed + " failed" : ""} · Modified{" "}
              {new Date(p.updatedAt).toLocaleString()} · Created{" "}
              {new Date(p.createdAt).toLocaleDateString()}
            </small>
          </article>
        ))}
        {!results.length && <p>No matching projects.</p>}
      </div>
      <details
        onToggle={(e) => {
          if (e.currentTarget.open)
            void list<{ id: string; title: string }>("trash")
              .then(setTrash)
              .catch((e) => msg(e.message));
        }}
      >
        <summary className="cursor-pointer text-action">Trash</summary>
        <p>
          Deleted projects keep their audio until you permanently delete them.
        </p>
        {!trash.length && <p>Trash is empty.</p>}
        {trash.map((p) => (
          <article key={p.id}>
            <span className="project-title">{p.title}</span>
            <button
              disabled={working}
              aria-label={"Restore " + p.title}
              onClick={() => void trashAction(p.id)}
            >
              Restore
            </button>
            <button
              disabled={working}
              aria-label={"Permanently delete " + p.title}
              onClick={() => void trashAction(p.id, true)}
            >
              Delete permanently
            </button>
          </article>
        ))}
      </details>
      <label>
        New German project
        <textarea
          rows={3}
          value={draft}
          placeholder="Paste German text to create a project"
          onChange={(e) => title(e.target.value)}
        />
      </label>
      <button
        className="primary"
        disabled={!draft.trim()}
        onClick={() => open(undefined, draft)}
      >
        Create project
      </button>
      <details
        className="mt-5"
        onToggle={(e) => {
          if (e.currentTarget.open)
            void list<NonNullable<typeof recordings>[number]>("recordings")
              .then(audio)
              .catch((e) => msg(e.message));
        }}
      >
        <summary className="cursor-pointer text-action">
          Recordings and previous exports
        </summary>
        <div className="max-h-64 overflow-auto">
          {recordings?.length === 0 && <p>No recordings yet.</p>}
          {recordings
            ?.filter((a) =>
              a.title.toLocaleLowerCase().includes(q.toLocaleLowerCase()),
            )
            .map((a) => (
              <div key={a.id} className="my-4 border-t border-ink/20 py-2">
                <strong>{a.title}</strong>
                <p>
                  {a.kind} · {new Date(a.createdAt).toLocaleString()} ·{" "}
                  {a.duration.toFixed(1)} s
                </p>
                {a.available ? (
                  <>
                    <audio
                      className="w-full"
                      aria-label="Saved recording"
                      preload="none"
                      controls
                      src={"/api/v1/assets/" + a.id}
                    />
                    <a
                      download
                      href={"/api/v1/assets/" + a.id + "?download=true"}
                      className="text-action"
                    >
                      Download {a.format.toUpperCase()}
                    </a>
                  </>
                ) : (
                  <span>Missing file</span>
                )}
              </div>
            ))}
        </div>
      </details>
    </Panel>
  );
}

type Storage = {
  databaseBytes: number;
  audioBytes: number;
  location: string;
  database: string;
  audio: string;
  files: number;
};

export function Settings({
  initial,
  close,
  apply,
}: {
  initial: Config;
  close: () => void;
  apply: (v: Config) => void;
}) {
  const [v, set] = useState(initial);
  const [provider, engine] = useState<Provider>();
  const [providers, engines] = useState<Provider[]>([]);
  const [languages, langs] = useState<Language[]>([]);
  const [voices, options] = useState<Voice[]>([]);
  const [storage, usage] = useState<Storage>();
  const [state, msg] = useState("");
  const [attempt, retry] = useState(0);
  const p = v.practice;
  useEffect(() => {
    let live = true;
    request<Storage>("storage")
      .then((x) => {
        if (live) usage(x);
      })
      .catch((e) => msg(e.message));
    list<Provider>("providers")
      .then(async (ps) => {
        if (!live) return;
        engines(ps);
        langs([]);
        options([]);
        const selected = ps.find((x) => x.id === v.providerId) ?? ps[0];
        engine(selected);
        if (selected?.state !== "ready") {
          options([]);
          return;
        }
        const l = await list<Language>(
          "providers/" + selected.id + "/languages",
        );
        if (live) langs(l);
        const available = await list<Voice>(
          "providers/" +
            selected.id +
            "/voices?language=" +
            encodeURIComponent(v.language),
        );
        if (live) options(available);
      })
      .catch((e) => msg(e.message));
    return () => {
      live = false;
    };
  }, [attempt, v.language, v.providerId]);
  const range = provider?.capabilities?.synthesisRate;
  async function save() {
    try {
      const saved = await write<Config>(
        "settings",
        { ...v, providerId: provider?.id ?? v.providerId },
        "PUT",
      );
      apply(saved);
      msg("Defaults saved. New defaults apply on reload.");
    } catch (e) {
      msg((e as Error).message);
    }
  }
  return (
    <Panel title="Settings" close={close}>
      <h3>General</h3>
      <div className="filters">
        <label>
          Default language
          <select
            value={v.language}
            onChange={(e) =>
              set({ ...v, language: e.target.value, voiceId: "" })
            }
          >
            {languages.length ? (
              languages.map((l) => (
                <option key={l.tag} value={l.tag}>
                  {l.label}
                </option>
              ))
            ) : (
              <option>{v.language}</option>
            )}
          </select>
        </label>
        <label>
          On launch
          <select
            value={v.startup}
            onChange={(e) =>
              set({ ...v, startup: e.target.value as Config["startup"] })
            }
          >
            <option value="editor">Text editor</option>
            <option value="library">Project library</option>
          </select>
        </label>
      </div>
      <h3>Speech</h3>
      {providers.length > 1 && (
        <label>
          Default engine
          <select
            value={v.providerId || provider?.id || ""}
            onChange={(e) => {
              engine(undefined);
              langs([]);
              options([]);
              set({
                ...v,
                providerId: e.target.value,
                voiceId: "",
                synthesisRate: 1,
              });
            }}
          >
            {providers.map((item) => (
              <option
                key={item.id}
                value={item.id}
                disabled={item.state !== "ready"}
              >
                {item.label}
                {item.state !== "ready" ? " (unavailable)" : ""}
              </option>
            ))}
          </select>
        </label>
      )}
      <div className="filters">
        <span>
          {provider?.label} · {provider?.state ?? "Checking…"}
        </span>
        <button
          onClick={() => {
            engine(undefined);
            retry((x) => x + 1);
          }}
        >
          Check connection
        </button>
      </div>
      {provider?.capabilities && (
        <div className="filters">
          <label>
            Default voice
            <select
              value={v.voiceId}
              onChange={(e) => set({ ...v, voiceId: e.target.value })}
            >
              <option value="">First available</option>
              {voices.map((x) => (
                <option key={x.id} value={x.id}>
                  {x.label}
                </option>
              ))}
            </select>
          </label>
          {range && (
            <label>
              Synthesis speed · {v.synthesisRate}×
              <input
                type="range"
                {...range}
                value={v.synthesisRate}
                onChange={(e) => set({ ...v, synthesisRate: +e.target.value })}
              />
            </label>
          )}
          <label>
            Recording format
            <select
              value={v.format}
              onChange={(e) =>
                set({ ...v, format: e.target.value as Config["format"] })
              }
            >
              {provider.capabilities.formats.map((f) => (
                <option value={f} key={f}>
                  {f.toUpperCase()}
                </option>
              ))}
            </select>
          </label>
        </div>
      )}
      <h3>Shadowing</h3>
      <div className="filters">
        <label>
          Playback · {p.rate}×
          <input
            type="range"
            min=".5"
            max="1.5"
            step=".1"
            value={p.rate}
            onChange={(e) =>
              set({ ...v, practice: { ...p, rate: +e.target.value } })
            }
          />
        </label>
        <label>
          Pause · {p.gap / 1000} s
          <input
            type="range"
            min="0"
            max="10000"
            step="500"
            value={p.gap}
            onChange={(e) =>
              set({ ...v, practice: { ...p, gap: +e.target.value } })
            }
          />
        </label>
        <label>
          Plays
          <select
            value={p.plays}
            onChange={(e) =>
              set({ ...v, practice: { ...p, plays: +e.target.value } })
            }
          >
            {Array.from({ length: 10 }, (_, i) => (
              <option key={i}>{i + 1}</option>
            ))}
          </select>
        </label>
        <label>
          Repeat mode
          <select
            value={p.mode}
            onChange={(e) =>
              set({
                ...v,
                practice: { ...p, mode: e.target.value as typeof p.mode },
              })
            }
          >
            <option value="end">To end</option>
            <option value="single">Selected only</option>
            <option value="loop">Loop sentence</option>
            <option value="range">Loop range</option>
          </select>
        </label>
      </div>
      <h3>Storage</h3>
      {storage && (
        <p>
          {((storage.audioBytes + storage.databaseBytes) / 1048576).toFixed(2)}{" "}
          MB · {storage.files} audio and staging files
          <br />
          Local data folder · {storage.location} (default ./data)
          <br />
          Database · {storage.database}
          <br />
          Audio · {storage.audio}
        </p>
      )}
      <button
        onClick={() =>
          void write<{ removed: number }>("storage/cleanup", {})
            .then((r) => {
              msg("Removed " + r.removed + " unreferenced files.");
              retry((x) => x + 1);
            })
            .catch((e) => msg(e.message))
        }
      >
        Clean temporary and orphan files
      </button>
      <p role="status">{state}</p>
      <button className="primary" onClick={() => void save()}>
        Save defaults
      </button>
    </Panel>
  );
}

export function ExportControls({
  pid,
  version,
  id,
  gap,
  change,
  disabled,
}: {
  pid: string;
  version: number;
  id: string;
  gap: number;
  change: (n: number) => void;
  disabled: boolean;
}) {
  const [busy, set] = useState(false);
  const [error, msg] = useState("");
  async function download(format: string, single: boolean) {
    set(true);
    msg("");
    try {
      const result = await write<{ assetId: string }>(
        "projects/" + pid + "/exports",
        { version, format, gapMs: gap, sentenceId: single ? id : null },
      );
      const a = document.createElement("a");
      a.href = "/api/v1/assets/" + result.assetId + "?download=true";
      a.download = "";
      a.click();
    } catch (e) {
      msg((e as Error).message);
    } finally {
      set(false);
    }
  }
  return (
    <details className="exports">
      <summary>
        <Download size={17} />
        Export audio
      </summary>
      <fieldset disabled={disabled || busy}>
        <label>
          Silence between sentences · {gap / 1000} s
          <input
            aria-label="Export silence"
            type="range"
            min="0"
            max="10000"
            step="100"
            value={gap}
            onChange={(e) => change(+e.target.value)}
          />
        </label>
        {[false, true].map((single) => (
          <div key={String(single)}>
            {single ? "Selected sentence" : "Complete project"}{" "}
            {["wav", "mp3"].map((f) => (
              <button
                key={f}
                aria-label={
                  "Export " +
                  (single ? "sentence " : "project ") +
                  f.toUpperCase()
                }
                onClick={() => void download(f, single)}
              >
                {f.toUpperCase()}
              </button>
            ))}
          </div>
        ))}
      </fieldset>
      <p role="status">{busy ? "Preparing download…" : error}</p>
    </details>
  );
}
