import {
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  ArrowUpRight,
  ChevronRight,
  FolderOpen,
  GitBranchPlus,
  X,
} from "lucide-react";
import {
  call,
  type Turn,
  type ClonePreview,
  type Config,
  type Draft,
  type CodexStatus,
  type Info,
  type LibrarySource,
} from "./api";
import { ScheduleSettings } from "./automatic";
import { SourceDetails, SourceName } from "./source";

export function Dialog({
  title,
  className = "",
  close,
  children,
}: {
  title: string;
  className?: string;
  close?: () => void;
  children: ReactNode;
}) {
  return (
    <div className="overlay">
      <section
        className={("dialog " + className).trim()}
        role="dialog"
        aria-label={title}
        aria-modal
      >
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

export function AddRepository({
  parent,
  close,
  registered,
}: {
  parent: string;
  close: () => void;
  registered: () => Promise<void>;
}) {
  const [url, setUrl] = useState("");
  const [plan, preview] = useState<ClonePreview | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, warn] = useState("");
  async function cancel() {
    if (plan) await call("cancel_clone");
    close();
  }
  async function next(changeLocation = false) {
    setBusy(true);
    warn("");
    try {
      if (!plan || changeLocation) {
        const result = await call(
          changeLocation ? "preview_clone_at" : "preview_clone",
          url.trim(),
        );
        if (result) preview(result);
        return;
      }
      await call("apply_clone", plan.token);
      await registered();
      close();
    } catch (e) {
      preview(null);
      warn(e instanceof Error ? e.message : "Could not add the repository.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog title="Add skill repository" close={busy ? undefined : cancel}>
      <div className="scroll pad">
        <label className="field">
          Repository URL
          <input
            autoFocus
            autoComplete="off"
            spellCheck={false}
            placeholder="https://github.com/team/skills.git"
            value={url}
            readOnly={busy || !!plan}
            onChange={(e) => {
              setUrl(e.target.value);
              warn("");
            }}
          />
        </label>
        {plan && (
          <>
            <SourceName source={plan} />
            <code>{plan.url}</code>
          </>
        )}
        <div className="row">
          <b>{plan ? "New checkout" : "Default parent folder"}</b>
          <button
            className="link"
            disabled={busy || !url.trim()}
            onClick={() => next(true)}
          >
            <FolderOpen /> Change location
          </button>
        </div>
        <code>{plan?.destination ?? parent}</code>
        <p>
          {plan
            ? "Obo will clone the full repository and register its tracked skills for all projects. Choose individual skills to link in Deployments."
            : "Paste a GitHub, GitLab, skills.sh or other HTTPS or SSH Git URL without credentials. Preview the repository and location before cloning."}
        </p>
        {error && (
          <p className="notice" role="alert">
            {error}
          </p>
        )}
      </div>
      <footer>
        <button disabled={busy} onClick={cancel}>
          Cancel
        </button>
        <div className="actions">
          {plan && (
            <button
              disabled={busy}
              onClick={async () => {
                await call("cancel_clone");
                preview(null);
              }}
            >
              Back
            </button>
          )}
          <button
            className="primary"
            disabled={busy || !url.trim()}
            onClick={() => next()}
          >
            {plan
              ? busy
                ? "Cloning…"
                : "Clone and register"
              : "Preview checkout"}
          </button>
        </div>
      </footer>
    </Dialog>
  );
}

const empty = { endpoint: "", model: "", secret: "" };

function connection(cfg: Partial<Config>) {
  const c = cfg.connection;
  if (c?.provider === "codex") return { mode: "codex", api: empty };
  return { mode: c?.endpoint ? "api" : "off", api: { ...empty, ...c } };
}

export function Settings({
  info,
  draft,
  close,
  activate,
  deleted,
  libraryAdded,
  registrationSource,
}: {
  registrationSource?: string;
  info: Info;
  draft: Draft;
  close: () => void;
  activate: (i: Info) => void;
  deleted: () => void;
  libraryAdded: () => void;
}) {
  const [cfg, set] = useState(draft);
  const [schedule, scheduleDiscovery] = useState(draft.schedule);
  function resetConsent() {
    scheduleDiscovery((s) => ({ ...s, mode: "manual" }));
  }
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
  const [libraries, setLibraries] = useState<LibrarySource[]>([]);
  const matches = libraries.filter((s) => s.label === registrationSource);
  const registeredTarget = matches.length === 1 && !matches[0].unavailable;
  const [registering, setRegistering] = useState(false);
  const [panel, setPanel] = useState<"settings" | "clone" | "libraries">(
    registrationSource !== undefined ? "libraries" : "settings",
  );
  const [added, setAdded] = useState<string>();
  const addedRow = useRef<HTMLDivElement>(null);
  useEffect(() => {
    call("library_sources").then(setLibraries);
  }, []);
  useLayoutEffect(() => {
    addedRow.current?.scrollIntoView({ block: "nearest" });
  }, [added, panel]);
  async function registered() {
    const sources = await call("library_sources");
    setAdded(sources.find((s) => !libraries.some((l) => l.id === s.id))?.id);
    setLibraries(sources);
    libraryAdded();
  }
  async function register() {
    setRegistering(true);
    try {
      if (await call("register_directories")) await registered();
    } finally {
      setRegistering(false);
    }
  }
  const first = !info.config.project;
  async function pick(k: string) {
    const next = await call("choose", k);
    if (!next) return;
    set(next);
    if (k === "project") {
      connect(connection(next));
      scheduleDiscovery(next.schedule);
    } else resetConsent();
  }
  async function restore(key: string) {
    const next = await call("restore_folder", key);
    set(next);
    resetConsent();
  }
  const blocked = cfg.missing.some((k) => ["project", "source"].includes(k));
  if (panel === "clone") {
    return (
      <AddRepository
        parent={cfg.repository_parent}
        registered={registered}
        close={() => setPanel("libraries")}
      />
    );
  }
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
        {(["project", "source"] as const).map((k, i) => {
          const label = ["Project", "Codex history"][i];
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
                {k === "project" && (
                  <Fold title="Additional Git worktrees">
                    <small>
                      Include conversations from other worktrees of this
                      project.
                    </small>
                    {cfg.worktrees?.map((w) => (
                      <code key={w}>{w}</code>
                    ))}
                    <div className="actions">
                      <button
                        disabled={!cfg.project}
                        onClick={() => pick("worktree")}
                      >
                        Add worktree
                      </button>
                      {!!cfg.worktrees?.length && (
                        <button
                          onClick={async () => {
                            set(await call("settings", true));
                            resetConsent();
                          }}
                        >
                          Clear worktrees
                        </button>
                      )}
                    </div>
                  </Fold>
                )}
              </div>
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
        <h3>Registered skill sources</h3>
        {registrationSource &&
          (registeredTarget ? (
            <p role="status">
              <strong>{registrationSource}</strong> is registered.
            </p>
          ) : (
            <p>
              Add the repository or folder for{" "}
              <strong>{registrationSource}</strong>.
            </p>
          ))}
        <section className="skillDirectories">
          <div className="row">
            <div>
              <b>All projects</b>
              <small>
                Add a repository URL or select local folders. Obo detects Git
                checkouts automatically. Applied edits reach every project
                linked to that skill.
              </small>
              <small>Choose which skills to link in Deployments.</small>
            </div>
            <div className="repositoryActions">
              <button
                autoFocus={panel === "libraries"}
                disabled={registering}
                onClick={() => {
                  setAdded(undefined);
                  setPanel("clone");
                }}
              >
                <GitBranchPlus />
                Add repository
              </button>
              <button disabled={registering} onClick={register}>
                <FolderOpen /> Add local folder
              </button>
            </div>
          </div>
          {cfg.previous_folder &&
            !libraries.some((s) => s.folder === cfg.previous_folder) && (
              <div className="notice">
                To continue reviewing skills from your previous folder, register
                its checkout.
                <code>{cfg.previous_folder}</code>
              </div>
            )}
          {libraries.map((source) => (
            <div
              key={source.id}
              ref={added === source.id ? addedRow : undefined}
            >
              <SourceDetails source={source} />
            </div>
          ))}
        </section>
        <div className="row">
          <label htmlFor="connection">Model connection</label>
          <select
            id="connection"
            value={mode}
            onChange={(e) => {
              connect({ mode: e.target.value, api });
              resetConsent();
            }}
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
              Obo runs the local Codex CLI in read-only mode with its own
              instructions for each task. Codex can still add permissions and
              environment details. Your plan’s usage limits apply.
            </p>
          </>
        )}
        {mode === "api" && (
          <>
            <p>
              Analyse and chat messages use the configured API. Remote requests
              may incur charges.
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
                  onChange={(e) => {
                    connect({ mode, api: { ...api, [k]: e.target.value } });
                    resetConsent();
                  }}
                />
              </label>
            ))}
          </>
        )}
        <ScheduleSettings
          schedule={schedule}
          change={scheduleDiscovery}
          connected={mode !== "off"}
        />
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
              outcomes, undo copies, file attachments, discovery results, scan
              progress, run history, ratings, benchmark results, usage totals,
              discovery chats, diagnoses, dismissals, assessments and first-scan
              snapshots for {info.config.project}. Applied files stay unchanged.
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
            : schedule.mode === "automatic"
              ? "Saving authorises automatic model requests for pending history."
              : "Local data stays in your private state directory."}
        </span>
        <button
          className="primary"
          disabled={
            blocked ||
            !cfg.project ||
            !cfg.source ||
            (mode === "codex" && !login?.ready) ||
            (mode === "api" && (!api.endpoint.trim() || !api.model.trim()))
          }
          onClick={async () =>
            activate(
              await call(
                "configure",
                mode === "codex"
                  ? { provider: "codex" }
                  : mode === "api"
                    ? api
                    : empty,
                schedule.mode === "manual"
                  ? { ...draft.schedule, mode: "manual" }
                  : schedule.mode === "notify"
                    ? { ...schedule, daily: draft.schedule.daily }
                    : schedule,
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

export function ShareStep({
  step,
  checked,
  disabled,
  toggle,
  scope,
}: {
  step: string;
  checked: boolean;
  disabled: boolean;
  toggle: (next: boolean) => void;
  scope: "discussion" | "review";
}) {
  return (
    <div className="shareStep">
      <label>
        <input
          type="checkbox"
          checked={checked}
          disabled={disabled}
          onChange={(e) => toggle(e.target.checked)}
        />
        Include my saved next step in this {scope}
      </label>
      <Fold
        title={
          checked
            ? "Included in the model request"
            : "Saved next step · local only"
        }
      >
        <p className="plain">{step}</p>
      </Fold>
    </div>
  );
}
