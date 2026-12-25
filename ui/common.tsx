import { useEffect, useState, type ReactNode } from "react";
import { ArrowUpRight, ChevronRight, FolderOpen, X } from "lucide-react";
import {
  call,
  type Turn,
  type Config,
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

export function Settings({
  info,
  close,
  activate,
  deleted,
}: {
  info: Info;
  close: () => void;
  activate: (i: Info) => void;
  deleted: () => void;
}) {
  const [cfg, set] = useState<Partial<Config>>(info.config);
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
  const first = !info.config.project;
  async function pick(k: string) {
    const next = await call("choose", k);
    if (!next) return;
    set(next);
    if (k === "project") {
      setScope(next.scope || "");
      connect(connection(next));
    }
  }
  return (
    <Dialog
      title={first ? "Set up Obo" : "Project settings"}
      close={first ? undefined : close}
    >
      <div className="scroll pad">
        <p>
          Choose a project, its Codex sessions and a Git folder containing your
          skills. Check the resolved paths before indexing. Search works
          offline.
        </p>
        {(["project", "source", "skills"] as const).map((k, i) => (
          <div key={k} className="path">
            <div>
              <b>{["Project", "Codex history", "Skills"][i]}</b>
              <code>
                {cfg[k] ||
                  [
                    "Project root",
                    "Usually ~/.codex/sessions",
                    "Folder with tracked SKILL.md files",
                  ][i]}
              </code>
            </div>
            <button disabled={!cfg.project && i > 0} onClick={() => pick(k)}>
              <FolderOpen />
              {cfg[k] ? "Change" : "Choose"}
            </button>
          </div>
        ))}
        <div className="row">
          <label>Skill scope</label>
          <select
            aria-label="Skill scope"
            value={scope}
            onChange={(e) => setScope(e.target.value)}
          >
            <option value="">Choose scope…</option>
            <option value="project">Project only</option>
            <option value="shared">Shared · diagnosis only</option>
          </select>
        </div>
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
              Deleting reviews permanently removes all saved decisions, outcomes
              and undo copies for {info.config.project}. Applied files stay
              unchanged.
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
        <span>Local data stays in your private state directory.</span>
        <button
          className="primary"
          disabled={
            !scope ||
            !cfg.project ||
            !cfg.source ||
            !cfg.skills ||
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
