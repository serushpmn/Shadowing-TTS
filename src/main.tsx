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
    <main className="workspace mx-auto max-w-5xl px-5 py-5 sm:px-8 sm:py-8">
      <header className="workspace-header flex items-center gap-3 text-xl font-bold">
        <span className="brand-mark" aria-hidden>
          <AudioLines />
        </span>
        <span className="brand-name">EchoSpeak</span>
        <nav className="ml-auto flex items-center gap-2 text-sm">
          <span id="library-nav" />
          <button
            className="settings-button min-h-11 text-action"
            onClick={() => settings(true)}
          >
            Settings
          </button>
        </nav>
      </header>
      <div className="workspace-heading">
        <p>German pronunciation practice</p>
        <h1>Local workspace</h1>
      </div>
      <section className="storage-status flex flex-wrap items-center justify-between gap-4">
        <span role="status" className="storage-copy flex items-center gap-3">
          <span className="storage-icon" aria-hidden>
            <Database className="text-action" />
          </span>
          <span>
            <small>Local storage</small>
            <strong>{status}</strong>
          </span>
        </span>
        <button
          className="refresh-storage flex min-h-11 items-center gap-2 rounded-lg px-5 font-medium"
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
