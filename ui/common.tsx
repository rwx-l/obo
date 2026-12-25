import { useEffect, useState, type ReactNode } from "react";
import {
  ArrowUpRight,
  ChevronRight,
  FolderGit2,
  FolderOpen,
  X,
} from "lucide-react";
import {
  call,
  type Turn,
  type Config,
  type Draft,
  type CodexStatus,
  type Info,
} from "./api";

export function Dialog({
  title,
  close,
  children,
}: {
  title: string;
  close?: () => void;
  children: ReactNode;
}) {
  return (
    <div className="overlay">
      <section className="dialog" role="dialog" aria-label={title} aria-modal>
        <header>
          <h2>{title}</h2>
          {close && (
            <button aria-label="Close" onClick={close}>
              <X />
            </button>
          )}
        </header>
        {children}
      </section>
    </div>
  );
}
export function Fold({
  title,
  children,
  open,
}: {
  title: string;
  children: ReactNode;
  open?: boolean;
}) {
  return (
    <details open={open}>
      <summary>
        <ChevronRight />
        {title}
      </summary>
      {children}
    </details>
  );
}
export function Diff({ text }: { text: string }) {
  return (
    <pre className="diff">
      {text.split("\n").map((line, i) => (
        <span
          key={i}
          className={
            line.startsWith("+")
              ? "plus"
              : line.startsWith("-")
                ? "minus"
                : line.startsWith("@")
                  ? "hunk"
                  : ""
          }
        >
          {line}
          {"\n"}
        </span>
      ))}
    </pre>
  );
}
export function Speaker({ turn }: { turn: Turn }) {
  return (
    <div className="speaker">
      <strong className={turn.role}>
        {turn.role === "user" ? "You" : "Codex"}
      </strong>
      <time>{turn.stamp.slice(0, 16).replace("T", " ")} UTC</time>
    </div>
  );
}
export function Citation({
  turn,
  open,
  children,
}: {
  turn: Turn;
  open: (ref: string) => void;
  children?: ReactNode;
}) {
  return (
    <article className="cite">
      <div className="row">
        <Speaker turn={turn} />
        <button className="link" onClick={() => open(turn.ref)}>
          Line {turn.line}
          <ArrowUpRight />
        </button>
      </div>
      <p className="plain">{turn.text}</p>
      {children}
    </article>
  );
}

const empty = { endpoint: "", model: "", secret: "" };

function connection(cfg: Partial<Config>) {
  const c = cfg.connection;
  if (c?.provider === "codex") return { mode: "codex", api: empty };
  return { mode: c?.endpoint ? "api" : "off", api: { ...empty, ...c } };
}

const rootLabels = {
  global: "Global instructions",
  user: "Personal skills",
  legacy: "Codex skills",
  system: "System skills",
  plugins: "Plugin cache",
  admin: "Admin skills",
};
export function Settings({
  info,
  draft,
  close,
  activate,
  deleted,
  libraryAdded,
}: {
  info: Info;
  draft: Draft;
  close: () => void;
  activate: (i: Info) => void;
  deleted: () => void;
  libraryAdded: () => void;
}) {
  const [cfg, set] = useState(draft);
  const [personal, setPersonal] = useState(
    cfg.personal ?? !info.config.project,
  );
  const [scope, setScope] = useState(cfg.scope || "");
  const [{ mode, api }, connect] = useState(() => connection(cfg));
  const [login, setLogin] = useState<CodexStatus>();
  const [attempt, retry] = useState(0);
  useEffect(() => {
    if (mode !== "codex") return;
    let active = true;
    setLogin(undefined);
    call("codex_status").then(
      (result) => {
        if (active) setLogin(result);
      },
      () => {
        if (active)
          setLogin({ ready: false, message: "Could not check Codex sign-in." });
      },
    );
    return () => {
      active = false;
    };
  }, [mode, attempt]);
  const [erase, confirm] = useState("");
  const [libraries, setLibraries] = useState<string[]>([]);
  const [registering, setRegistering] = useState(false);
  useEffect(() => {
    call("library_folders").then(setLibraries);
  }, []);
  async function register() {
    setRegistering(true);
    try {
      if (await call("register_library")) {
        setLibraries(await call("library_folders"));
        libraryAdded();
      }
    } finally {
      setRegistering(false);
    }
  }
  const first = !info.config.project;
  async function pick(k: string) {
    const next = await call("choose", k);
    if (!next) return;
    set(next);
    if (k === "skills" || k === "project") setScope(next.scope || "");
    if (k === "project") {
      setPersonal(next.personal ?? false);
      connect(connection(next));
    }
  }
  async function restore(key: string) {
    const next = await call("restore_folder", key);
    set(next);
    if (key === "skills") setScope(next.scope || "");
  }
  const blocked = cfg.missing.some((k) =>
    ["project", "source", "skills"].includes(k),
  );
  const rootCount = Object.keys(rootLabels).filter(
    (k) => (cfg.roots?.[k] || cfg.detected[k]) && !cfg.missing.includes(k),
  ).length;
  return (
    <Dialog
      title={first ? "Set up Obo" : "Project settings"}
      close={first ? undefined : close}
    >
      <div className="scroll pad">
        <p>
          {first
            ? "Obo filled in the folders it could find. Check the paths before indexing."
            : "Saved folders stay in use until you change them. Use a default to switch back."}
        </p>
        {(["project", "source", "skills"] as const).map((k, i) => {
          const label = [
            "Project",
            "Codex history",
            "Review folder · optional",
          ][i];
          const suggested = k === "project" ? undefined : cfg.defaults[k];
          const missing = cfg.missing.includes(k);
          return (
            <div key={k} className="path">
              <div>
                <b>
                  {label}
                  {missing ? (
                    <span className="caution">Unavailable</span>
                  ) : (
                    cfg[k] &&
                    (k === "project"
                      ? first && cfg.project === draft.project
                      : suggested === cfg[k]) && (
                      <span className="badge">Detected</span>
                    )
                  )}
                </b>
                <code>
                  {cfg[k] ||
                    [
                      "Choose a project root",
                      "No sessions folder found at " + cfg.history_hint,
                      "No review folder selected",
                    ][i]}
                </code>
                {suggested && cfg[k] !== suggested && (
                  <button
                    className="link defaultChoice"
                    title={suggested}
                    onClick={() => restore(k)}
                  >
                    Use default · {suggested}
                  </button>
                )}
              </div>
              {k === "skills" && cfg.skills && (
                <button
                  aria-label="Remove review folder"
                  title="Remove review folder"
                  onClick={async () => {
                    set(await call("remove_folder", "skills", 0));
                    setScope("");
                  }}
                >
                  <X />
                </button>
              )}
              <button
                data-picker={k}
                disabled={!cfg.project && i > 0}
                onClick={() => pick(k)}
              >
                <FolderOpen />
                {cfg[k] ? "Change" : "Choose"}
              </button>
            </div>
          );
        })}
        <div className="row">
          <label>Skill scope</label>
          <select
            aria-label="Skill scope"
            disabled={!cfg.skills}
            value={scope}
            onChange={(e) => setScope(e.target.value)}
          >
            <option value="">Choose scope…</option>
            <option value="project">Project only</option>
            <option value="shared">Shared · diagnosis only</option>
          </select>
        </div>
        <h3>Skill directories</h3>
        <section className="skillDirectories">
          <div className="row">
            <div>
              <b>This project</b>
              <small>
                Add one or more folders. Obo reads their skills when you save
                and leaves the files unchanged.
              </small>
            </div>
            <button
              data-picker="extra"
              disabled={!cfg.project}
              onClick={() => pick("extra")}
            >
              <FolderOpen />
              Add skill directories
            </button>
          </div>
          {cfg.extra?.map((folder, i) => (
            <div className="row directory" key={folder}>
              <code>{folder}</code>
              <button
                className="link"
                aria-label={"Remove " + folder}
                onClick={async () =>
                  set(await call("remove_folder", "extra", i))
                }
              >
                <X />
                Remove
              </button>
            </div>
          ))}
          <div className="row sharedDirectories">
            <div>
              <b>All projects · Git libraries</b>
              <small>
                Registration takes effect immediately. Choose a trusted Git
                checkout or its skills folder.
              </small>
            </div>
            <button disabled={registering} onClick={register}>
              <FolderGit2 />
              Register checkout
            </button>
          </div>
          {libraries.map((folder) => (
            <div key={folder} className="row directory">
              <code>{folder}</code>
              <span className="badge">Registered</span>
            </div>
          ))}
        </section>
        <h3>Personal and system sources</h3>
        <label className="radio">
          <input
            type="checkbox"
            checked={personal}
            onChange={(e) => setPersonal(e.target.checked)}
          />
          Include personal skills, global instructions, system skills and cached
          plugins
        </label>
        <small>
          Reads local Codex folders and linked user skills. Obo saves paths,
          file hashes and Git revisions on first scan. Only the review folder
          can supply an edit target.
        </small>
        {personal && (
          <Fold
            title={"Personal and system folders · " + rootCount + " available"}
          >
            {Object.entries(rootLabels).map(([key, name]) => {
              const override = cfg.roots?.[key];
              const location = override || cfg.detected[key];
              return (
                <div className="path" key={key}>
                  <div>
                    <b>
                      {name}
                      {cfg.missing.includes(key) && (
                        <span className="caution">Unavailable</span>
                      )}
                    </b>
                    <code>{location || "No default detected"}</code>
                    {override && (
                      <button
                        className="link defaultChoice"
                        onClick={() => restore(key)}
                      >
                        {cfg.detected[key]
                          ? "Use default · " + cfg.detected[key]
                          : "Clear override"}
                      </button>
                    )}
                  </div>
                  <button
                    data-picker={key}
                    disabled={!cfg.project}
                    onClick={() => pick(key)}
                  >
                    <FolderOpen />
                    {location ? "Change" : "Choose"}
                  </button>
                </div>
              );
            })}
          </Fold>
        )}
        <Fold title="Additional Git worktrees">
          {cfg.worktrees?.map((w) => (
            <code key={w}>{w}</code>
          ))}
          <div className="actions">
            <button disabled={!cfg.project} onClick={() => pick("worktree")}>
              Add worktree
            </button>
            {!!cfg.worktrees?.length && (
              <button onClick={async () => set(await call("settings", true))}>
                Clear worktrees
              </button>
            )}
          </div>
        </Fold>
        <div className="row">
          <label htmlFor="connection">Model connection</label>
          <select
            id="connection"
            value={mode}
            onChange={(e) => connect({ mode: e.target.value, api })}
          >
            <option value="off">Off · local only</option>
            <option value="codex">Codex subscription</option>
            <option value="api">Chat Completions API</option>
          </select>
        </div>
        {mode === "codex" && (
          <>
            <div className="row">
              <span role="status" className={login?.ready ? "muted" : "notice"}>
                {login?.message ?? "Checking Codex sign-in…"}
              </span>
              <button disabled={!login} onClick={() => retry(attempt + 1)}>
                Check again
              </button>
            </div>
            <p>
              Analyse runs a read-only review through your local Codex CLI. Your
              plan’s usage limits apply.
            </p>
          </>
        )}
        {mode === "api" && (
          <>
            <p>
              Only Analyse sends the previewed text. Remote requests may incur
              charges.
            </p>
            {(["endpoint", "model", "secret"] as const).map((k, i) => (
              <label className="field" key={k}>
                {
                  [
                    "Chat Completions URL",
                    "Model ID",
                    "Environment variable name · optional",
                  ][i]
                }
                <input
                  autoComplete="off"
                  spellCheck={false}
                  value={api[k]}
                  placeholder={
                    [
                      "https://…/v1/chat/completions",
                      "Model ID",
                      "OBO_API_KEY",
                    ][i]
                  }
                  onChange={(e) =>
                    connect({ mode, api: { ...api, [k]: e.target.value } })
                  }
                />
              </label>
            ))}
          </>
        )}
        {!first && (
          <Fold title="Manage local data">
            <p>
              Rebuilding replaces the search index for the active project.
              Reviews and undo data are preserved.
            </p>
            <button onClick={async () => activate(await call("refresh", true))}>
              Rebuild index
            </button>
            <p>
              Deleting reviews permanently removes all saved decisions,
              outcomes, undo copies, discovery diagnoses and dismissals,
              assessments and first-scan snapshots for {info.config.project}.
              Applied files stay unchanged.
            </p>
            <div className="actions">
              <input
                aria-label="Confirm deletion"
                placeholder="Type DELETE"
                value={erase}
                onChange={(e) => confirm(e.target.value)}
              />
              <button
                className="danger"
                disabled={erase !== "DELETE"}
                onClick={async () => {
                  await call("delete", erase);
                  deleted();
                }}
              >
                Delete reviews
              </button>
            </div>
          </Fold>
        )}
      </div>
      <footer>
        <span>
          {blocked
            ? "Change or remove unavailable folders to continue."
            : "Local data stays in your private state directory."}
        </span>
        <button
          className="primary"
          disabled={
            blocked ||
            (!!cfg.skills && !scope) ||
            !cfg.project ||
            !cfg.source ||
            (mode === "codex" && !login?.ready) ||
            (mode === "api" && (!api.endpoint.trim() || !api.model.trim()))
          }
          onClick={async () =>
            activate(
              await call(
                "configure",
                scope,
                mode === "codex"
                  ? { provider: "codex" }
                  : mode === "api"
                    ? api
                    : empty,
                personal,
              ),
            )
          }
        >
          Save and index
        </button>
      </footer>
    </Dialog>
  );
}
