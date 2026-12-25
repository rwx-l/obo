import { useState, type ReactNode } from "react";
import { ArrowUpRight, ChevronRight, FolderOpen, X } from "lucide-react";
import {
  call,
  type Turn,
  type Config,
  type Connection,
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
  const [personal, setPersonal] = useState(
    cfg.personal ?? !info.config.project,
  );
  const [scope, setScope] = useState(cfg.scope || "");
  const [conn, connect] = useState<Connection>({ ...empty, ...cfg.connection });
  const [erase, confirm] = useState("");
  const first = !info.config.project;
  async function pick(k: string) {
    const next = await call("choose", k);
    if (!next) return;
    set(next);
    if (k === "project") {
      setScope(next.scope || "");
      setPersonal(next.personal ?? !next.source);
      connect({ ...empty, ...next.connection });
    }
  }
  return (
    <Dialog
      title={first ? "Set up Obo" : "Project settings"}
      close={first ? undefined : close}
    >
      <div className="scroll pad">
        <p>
          Choose a project and its Codex sessions. Obo finds project skills and
          instructions automatically. Choose a Git folder to review tracked
          skills.
        </p>
        {(["project", "source", "skills"] as const).map((k, i) => (
          <div key={k} className="path">
            <div>
              <b>
                {["Project", "Codex history", "Review folder · optional"][i]}
              </b>
              <code>
                {cfg[k] ||
                  [
                    "Project root",
                    "Usually ~/.codex/sessions",
                    "Folder with tracked SKILL.md files",
                  ][i]}
              </code>
            </div>
            {k === "skills" && cfg.skills && (
              <button
                aria-label="Remove review folder"
                onClick={async () =>
                  set(await call("remove_folder", "skills", 0))
                }
              >
                <X />
              </button>
            )}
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
            disabled={!cfg.skills}
            value={scope}
            onChange={(e) => setScope(e.target.value)}
          >
            <option value="">Choose scope…</option>
            <option value="project">Project only</option>
            <option value="shared">Shared · diagnosis only</option>
          </select>
        </div>
        <h3>Read-only sources</h3>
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
        <Fold title={"Additional skill folders · " + (cfg.extra?.length || 0)}>
          {cfg.extra?.map((folder, i) => (
            <div className="row" key={folder}>
              <code>{folder}</code>
              <button
                onClick={async () =>
                  set(await call("remove_folder", "extra", i))
                }
              >
                Remove
              </button>
            </div>
          ))}
          <button disabled={!cfg.project} onClick={() => pick("extra")}>
            <FolderOpen />
            Add folder
          </button>
        </Fold>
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
        <Fold title="Model connection · optional" open={!!conn.endpoint}>
          <p>
            Only Analyse sends the previewed text. Remote requests may incur
            charges. Leave all fields blank to disable.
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
                value={conn[k]}
                placeholder={
                  ["https://…/v1/chat/completions", "Model ID", "OBO_API_KEY"][
                    i
                  ]
                }
                onChange={(e) => connect({ ...conn, [k]: e.target.value })}
              />
            </label>
          ))}
        </Fold>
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
              outcomes, undo copies, assessments and first-scan snapshots for{" "}
              {info.config.project}. Applied files stay unchanged.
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
          disabled={!cfg.project || !cfg.source || (!!cfg.skills && !scope)}
          onClick={async () =>
            activate(await call("configure", scope, conn, personal))
          }
        >
          Save and index
        </button>
      </footer>
    </Dialog>
  );
}
