import { createRoot } from "react-dom/client";
import { useEffect, useState } from "react";
import { AudioLines, Database, RefreshCw } from "lucide-react";
import { health } from "./api";
import "./style.css";
import Studio from "./Studio";
import { Settings, type Config } from "./Library";
import { request } from "./speech";
import "./library.css";

function Workspace() {
  const [config, setConfig] = useState<Config>();
  const [show, settings] = useState(false);
  const [problem, fail] = useState("");
  useEffect(() => {
    request<Config>("settings")
      .then(setConfig)
      .catch((e) => fail(e.message));
  }, []);
  const [status, setStatus] = useState("Checking storage…");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let current = true;
    health()
      .then(() => {
        if (current) setStatus("Local database ready");
      })
      .catch((e) => {
        if (current)
          setStatus(
            e.message === "Check database permissions and migrations."
              ? e.message
              : "Cannot reach the local service.",
          );
      });
    return () => {
      current = false;
    };
  }, [attempt]);
  return (
    <main className="mx-auto max-w-3xl px-6 py-8">
      <header className="flex items-center gap-2 text-xl font-bold">
        <AudioLines aria-hidden className="text-action" />
        EchoSpeak
        <nav className="ml-auto flex flex-wrap items-center gap-2 text-sm">
          <span id="library-nav" />
          <button
            className="min-h-11 text-action"
            onClick={() => settings(true)}
          >
            Settings
          </button>
        </nav>
      </header>
      <h1 className="mt-10 mb-5 font-serif text-4xl">Local workspace</h1>
      <section className="flex flex-wrap items-center justify-between gap-6 border-y border-ink/20 py-6">
        <span role="status" className="flex gap-3">
          <Database aria-hidden className="text-action" />
          {status}
        </span>
        <button
          className="flex min-h-11 items-center gap-2 rounded-lg bg-action px-5 font-medium text-white hover:bg-teal-900"
          onClick={() => {
            setStatus("Checking storage…");
            setAttempt((x) => x + 1);
          }}
        >
          <RefreshCw aria-hidden size={16} />
          Check again
        </button>
      </section>
      {problem && <p role="alert">{problem}</p>}
      {config && <Studio config={config} />}
      {show && config && (
        <Settings
          initial={config}
          close={() => settings(false)}
          apply={setConfig}
        />
      )}
    </main>
  );
}
createRoot(document.getElementById("root")!).render(<Workspace />);
