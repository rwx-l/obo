import { useEffect, useState, type ReactNode } from "react";
import { ChevronRight, FolderOpen, X } from "lucide-react";
import {
  call,
  type Turn,
  type Config,
  type Draft,
  type CodexStatus,
  type Info,
} from "./api";
import { Help } from "./about";
import { ScheduleSettings, scheduledTests } from "./automatic";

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
        </button>
      </div>
      <p className="plain">{turn.text}</p>
      {children}
    </article>
  );
}

const empty = { endpoint: "", model: "", secret: "" };

function connection(c: Config["connection"] | undefined) {
  if (c?.provider === "codex") return { mode: "codex", api: empty };
  return { mode: c?.endpoint ? "api" : "off", api: { ...empty, ...c } };
}

function request({ mode, api }: ReturnType<typeof connection>) {
  return mode === "codex"
    ? { provider: "codex" }
    : mode === "api"
      ? api
      : empty;
}

function ApiFields({
  api,
  change,
  prefix = "",
}: {
  api: typeof empty;
  change: (api: typeof empty) => void;
  prefix?: string;
}) {
  return (
    <>
      {(["endpoint", "model", "secret"] as const).map((k, i) => (
        <label className="field" key={k}>
          {prefix +
            [
              "Chat Completions URL",
              "Model ID",
              "Environment variable name · optional",
            ][i]}
          <input
            autoComplete="off"
            spellCheck={false}
            value={api[k]}
            placeholder={
              ["https://…/v1/chat/completions", "Model ID", "OBO_API_KEY"][i]
            }
            onChange={(e) => change({ ...api, [k]: e.target.value })}
          />
        </label>
      ))}
    </>
  );
}

export function Settings({
  info,
  tutorial,
  draft,
  close,
  activate,
  deleted,
  files,
  report,
}: {
  tutorial: () => void;
  files: () => void;
  report: () => void;
  info: Info;
  draft: Draft;
  close: () => void;
  activate: (i: Info) => void;
  deleted: () => void;
}) {
  const [cfg, set] = useState(draft);
  const [schedule, scheduleDiscovery] = useState(draft.schedule);
  function resetConsent() {
    scheduleDiscovery((s) => ({
      ...s,
      mode: "manual",
      review: "off",
      evaluate: false,
      audit: false,
      recheck_empty: false,
      experiments: "adopt",
    }));
  }
  const [{ mode, api }, connect] = useState(() => connection(cfg.connection));
  const [check, setCheck] = useState(() => connection(cfg.check));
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
  const first = !info.config.project;
  async function pick(k: string) {
    const next = await call("choose", k);
    if (!next) return;
    set(next);
    if (k === "project") {
      connect(connection(next.connection));
      setCheck(connection(next.check));
      scheduleDiscovery(next.schedule);
    } else resetConsent();
  }
  async function restore(key: string) {
    const next = await call("restore_folder", key);
    set(next);
    resetConsent();
  }
  const blocked = cfg.missing.some((k) => ["project", "source"].includes(k));
  const permissions = [];
  if (schedule.mode === "automatic") {
    permissions.push("automatic scans");
    if (schedule.review && schedule.review !== "off")
      permissions.push("source reviews");
  }
  if (schedule.evaluate) permissions.push("synthetic evaluations");
  if (schedule.audit)
    permissions.push("live audits of sampled inputs and replies");
  if (schedule.experiments && schedule.experiments !== "off")
    permissions.push("scheduled problem reviews and model comparisons");
  if (schedule.recheck_empty)
    permissions.push("rechecking previously scanned exchanges");
  if (
    schedule.experiments &&
    schedule.experiments !== "off" &&
    schedule.practice !== false
  )
    permissions.push("synthetic practice cases");
  const practice =
    schedule.experiments &&
    schedule.experiments !== "off" &&
    schedule.practice !== false;
  if (practice && check.mode !== "off")
    permissions.push("practice checks by a second model");
  if (schedule.experiments === "adopt")
    permissions.push("adopting supported Discovery changes");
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
        <button className="link" onClick={tutorial}>
          Start tutorial <ChevronRight />
        </button>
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
        {!first && (
          <div className="row">
            <button onClick={files}>Agent files</button>
            <small>
              Inspect instructions, manage harnesses and check integrity for the
              active project.
            </small>
          </div>
        )}
        <h3>Local Library</h3>
        <p>
          Obo keeps skills here across projects. Project copies are separate.
        </p>
        <code>{cfg.skill_folder}</code>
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
            <ApiFields
              api={api}
              change={(next) => {
                connect({ mode, api: next });
                resetConsent();
              }}
            />
          </>
        )}
        <ScheduleSettings
          schedule={schedule}
          change={scheduleDiscovery}
          connected={mode !== "off"}
          practiceCheck={
            <>
              <div className="row">
                <label htmlFor="checkModel">Practice check model</label>
                <select
                  id="checkModel"
                  value={check.mode}
                  onChange={(e) =>
                    setCheck({ mode: e.target.value, api: check.api })
                  }
                >
                  <option value="off">Same model</option>
                  {mode !== "codex" && (
                    <option value="codex">Codex subscription</option>
                  )}
                  <option value="api">Chat Completions API</option>
                </select>
              </div>
              {check.mode === "api" && (
                <ApiFields
                  api={check.api}
                  prefix="Check · "
                  change={(next) => setCheck({ mode: "api", api: next })}
                />
              )}
              <small>
                {check.mode === "off"
                  ? "The model that writes a case also checks it, so its agreement is weak evidence."
                  : "This model decides each practice item without the answer key. Obo sends it the synthetic case and control only. Agreement between two models is still not an independent label."}
              </small>
            </>
          }
        />
        {!first && <Help info={info} report={report} library={files} />}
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
              Evolution history, live audits, experiments, mandates, discovery
              chats, diagnoses, dismissals, assessments and first-scan snapshots
              for {info.config.project}. Applied files stay unchanged.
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
            : permissions.length
              ? "Saving allows " + permissions.join(", ") + "."
              : "Local data stays in your private state directory."}
        </span>
        <button
          className="primary"
          disabled={
            blocked ||
            !cfg.project ||
            !cfg.source ||
            (mode === "codex" && !login?.ready) ||
            (mode === "api" && (!api.endpoint.trim() || !api.model.trim())) ||
            (practice &&
              check.mode === "api" &&
              (!check.api.endpoint.trim() || !check.api.model.trim()))
          }
          onClick={async () =>
            activate(
              await call(
                "configure",
                request({ mode, api }),
                {
                  ...(schedule.mode === "manual"
                    ? { ...cfg.schedule, mode: "manual" }
                    : schedule),
                  evaluate: !!schedule.evaluate,
                  audit: !!schedule.audit,
                  recheck_empty: !!schedule.recheck_empty,
                  practice: schedule.practice !== false,
                  // Experiments need a model. With one, L3 is the default.
                  experiments:
                    mode === "off" ? "off" : (schedule.experiments ?? "adopt"),
                  daily:
                    schedule.mode === "automatic" || scheduledTests(schedule)
                      ? schedule.daily
                      : cfg.schedule.daily,
                },
                practice && mode !== "off" && check.mode !== "off"
                  ? request(check)
                  : null,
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
