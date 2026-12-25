import { useLayoutEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  History,
  Search,
  Undo2,
  X,
} from "lucide-react";
import {
  call,
  label,
  type Config,
  type Details,
  type Entry,
  type Skill,
  type Preview,
  type Turn,
  type Summary,
  type Catalog,
  type Usage,
} from "./api";
import { Citation, Dialog, Diff, Fold } from "./common";
import { Sources, Overview, Provenance } from "./inventory";

function usageSummary(events?: Usage) {
  if (!events || events === "Unknown" || !events.length)
    return "Use unknown · Obo found no record of this skill up to this point.";
  const exposure = events.filter((e) => e.event !== "Listed").at(-1);
  if (!exposure)
    return "Listed only · The transcript lists this skill but shows no read or instruction block.";
  const action =
    exposure.event === "File read" ? "File read" : "Skill instructions present";
  return `${action} at line ${exposure.line}${exposure.via_alias ? " (linked path)" : ""} · Influence on the response is unknown.`;
}

type Shared = {
  impact: (path: string) => void;
  entries: Entry[];
  inspect: (id: string) => Promise<void>;
  open: (ref: string) => void;
  selected: string[];
};
type SkillsProps = Shared &
  Catalog & {
    config: Partial<Config>;
    skill?: Skill;
    setSkill: (skill?: Skill) => void;
    focusTurn: (ref: string) => void;
    related: (source?: Summary) => void;
    remove: (ref: string) => void;
    skip: () => void;
    turns: Turn[];
  };
export function Skills({
  config,
  impact,
  skills,
  warnings,
  skill,
  setSkill,
  context,
  focusTurn,
  related,
  remove,
  skip,
  turns,
  entries,
  inspect,
  open,
  selected,
}: SkillsProps) {
  const [readOnlyId, setReadOnlyId] = useState("");
  const key = skill?.id || readOnlyId;
  const evidence = useRef<HTMLDivElement>(null);
  const item = skills.find((s) => s.id === key);
  const [readOnly, showText] = useState("");
  const inventory = { skills, warnings, context };
  const [stale, warn] = useState(false);
  const [intent, decide] = useState("");
  const [contrary, flag] = useState<string[]>([]);
  const [preview, setPreview] = useState<Preview>();
  useLayoutEffect(() => {
    if (selected.length) evidence.current?.scrollIntoView({ block: "start" });
  }, [key]);
  function overview() {
    setSkill(undefined);
    setReadOnlyId("");
    warn(false);
  }
  async function select(source: Summary) {
    const result = source.tracked
      ? await call("skill", source.id, selected)
      : undefined;
    const read =
      source.tracked || source.missing
        ? undefined
        : await call("read_source", source.id, context?.ref || "");
    if (
      (read && read.sha256 !== source.sha256) ||
      (result && result.sha256 !== source.sha256)
    ) {
      warn(true);
      return;
    }
    warn(false);
    setReadOnlyId(result ? "" : source.id);
    setSkill(result);
    showText(read?.text || "");
    decide("");
  }
  async function prepare() {
    const p = await call(
      "preview",
      selected,
      contrary.filter((r) => selected.includes(r)),
      key,
      intent,
    );
    if ("saved" in p) await inspect(p.saved);
    else setPreview(p);
  }
  const history = entries.filter((e) => e.skill === key);
  const shown = turns.filter((t) => selected.includes(t.ref));
  const allowed = intent === "standing" && config.scope === "project";
  const choices = {
    standing:
      config.scope === "shared"
        ? "Check a standing rule for this project · diagnosis only"
        : "Review a standing rule for this project · allow a proposed edit",
    exception: "Save a one-off exception locally",
    uncertain: "I’m unsure whether this skill applies · diagnosis only",
  };
  return (
    <section className="split">
      <Sources
        {...inventory}
        selected={key}
        choose={select}
        turns={shown}
        focusTurn={focusTurn}
      />
      <main>
        {stale && (
          <p className="notice">
            The file has changed. Refresh before reviewing it.
          </p>
        )}
        {!item ? (
          <Overview {...inventory} open={open} />
        ) : !skill ? (
          <>
            <header>
              <div>
                <h2>{item.name}</h2>
                <small>{item.absolute}</small>
              </div>
              <button onClick={overview}>Overview</button>
            </header>
            <div className="scroll paper" key={key}>
              <Provenance item={item} context={context} impact={impact} />
              {item.missing ? (
                <p>
                  This source is absent from the current inventory. Transcript
                  paths are never opened directly.
                </p>
              ) : (
                <>
                  <h3>Current instructions</h3>
                  <pre>{readOnly}</pre>
                </>
              )}
            </div>
            <footer>
              <span>Local inspection only</span>
              <button onClick={() => related(item)}>
                <Search />
                Find related turns
              </button>
            </footer>
          </>
        ) : (
          <>
            <header>
              <div>
                <h2>{skill.name}</h2>
                <small>
                  {config.skills}/{skill.path}
                </small>
              </div>
              <div className="actions">
                <button onClick={overview}>Overview</button>
                <button onClick={() => related(item)}>
                  <Search />
                  Find related turns
                </button>
              </div>
            </header>
            <div className="scroll paper" key={key}>
              <Provenance item={item} context={context} impact={impact} />
              <div className="row">
                <b>Working copy</b>
                <small>
                  {config.scope} · {skill.revision || "No commit"} ·{" "}
                  {skill.staged ? "Staged · " : ""}
                  {skill.dirty ? "Local edits" : "Matches index"}
                </small>
              </div>
              {!!skill.local && (
                <Fold title="Local changes from HEAD">
                  <Diff text={skill.local} />
                </Fold>
              )}
              <pre>{skill.text}</pre>
              {!!history.length && (
                <Fold title={"Earlier reviews · " + history.length}>
                  {history.map((e) => (
                    <button
                      key={e.id}
                      className="link"
                      onClick={() => inspect(e.id)}
                    >
                      {e.created.slice(0, 10)} · {label(e.status)}
                    </button>
                  ))}
                </Fold>
              )}
              {!!shown.length && (
                <div ref={evidence} className="reviewContext">
                  <h3>Would clearer instructions have changed the response?</h3>
                  <p>
                    You selected <strong>{skill.name}</strong>. Obo keeps that
                    choice while you browse conversations.
                  </p>
                  <p className="snippet">
                    <strong>Skill purpose</strong> · {skill.description}
                  </p>
                  <p>
                    Check the record under each message. If this skill doesn’t
                    apply, choose another or skip the review.
                  </p>
                </div>
              )}
              <div className="row">
                <h3>Selected evidence · {shown.length}</h3>
                <button className="link" onClick={() => related()}>
                  Browse conversations
                </button>
              </div>
              {shown.map((t) => (
                <Citation key={t.ref} turn={t} open={open}>
                  <small>{usageSummary(skill.usage?.[t.ref])}</small>
                  <div className="row">
                    <label>
                      <input
                        type="checkbox"
                        checked={contrary.includes(t.ref)}
                        onChange={(e) =>
                          flag(
                            e.target.checked
                              ? [...contrary, t.ref]
                              : contrary.filter((v) => v !== t.ref),
                          )
                        }
                      />{" "}
                      Counterexample
                    </label>
                    <button className="link" onClick={() => remove(t.ref)}>
                      <X />
                      Remove
                    </button>
                  </div>
                </Citation>
              ))}
              {!shown.length && (
                <p>
                  Find and select turns in Conversations, then choose Review
                  skill.
                </p>
              )}
              {!!shown.length && (
                <>
                  <h3>What would you like to do?</h3>
                  {config.scope === "shared" && (
                    <p className="muted">
                      This shared skill is read-only. To propose edits, choose a
                      project skill folder in Settings.
                    </p>
                  )}
                  {Object.entries(choices).map(([v, title]) => (
                    <label className="radio" key={v}>
                      <input
                        name="intent"
                        type="radio"
                        checked={intent === v}
                        onChange={() => decide(v)}
                      />
                      {title}
                    </label>
                  ))}
                  {!config.connection?.model && (
                    <p className="notice">
                      Analysis is off. Configure a model in Settings or record a
                      local exception.
                    </p>
                  )}
                </>
              )}
            </div>
            <footer>
              {!!shown.length && (
                <button
                  onClick={skip}
                  title="Clear the selection and return to Conversations without saving"
                >
                  Skip review
                </button>
              )}
              <span>
                {!intent
                  ? "No review started"
                  : intent === "exception"
                    ? "No model request"
                    : allowed
                      ? "Review the request before sending"
                      : "Diagnosis only"}
              </span>
              <button
                className="primary"
                disabled={
                  stale ||
                  !intent ||
                  !shown.length ||
                  shown.every((t) => contrary.includes(t.ref)) ||
                  (!config.connection?.model && intent !== "exception")
                }
                onClick={prepare}
              >
                {intent === "exception"
                  ? "Record exception"
                  : "Preview request"}
                <ArrowRight />
              </button>
            </footer>
          </>
        )}
      </main>
      {preview && (
        <ModelPreview
          preview={preview}
          subscription={config.connection?.provider === "codex"}
          close={() => setPreview(undefined)}
          submit={async () => inspect(await call("analyse", preview.token))}
        />
      )}
    </section>
  );
}

export function ModelPreview({
  preview,
  subscription,
  close,
  submit,
}: {
  preview: Preview;
  subscription: boolean;
  close: () => void;
  submit: () => Promise<void>;
}) {
  const [sending, send] = useState(false);
  async function analyse() {
    if (sending) return;
    send(true);
    try {
      await submit();
    } finally {
      close();
    }
  }
  return (
    <Dialog title="Review model request">
      <div className="pad scroll">
        <b>
          {preview.data.model} ·{" "}
          {preview.allowed ? "Edit permitted" : "Diagnosis only"}
        </b>
        <code>{preview.endpoint}</code>
        <p className="notice">
          {subscription
            ? "Analyse sends the material below to Codex for a read-only review using your ChatGPT plan."
            : "Analyse sends this material once. API use may be billable."}{" "}
          Go back to remove sensitive excerpts.
        </p>
        <Fold title="Model instructions" open>
          <pre>{preview.data.messages[0].content}</pre>
        </Fold>
        <h3>Request contents</h3>
        <pre>{preview.data.messages[1].content}</pre>
        {preview.data.max_completion_tokens && (
          <small>
            Output limit · {preview.data.max_completion_tokens} tokens
          </small>
        )}
      </div>
      <footer>
        <button
          disabled={sending}
          onClick={async () => {
            await call("discard");
            close();
          }}
        >
          <ArrowLeft />
          Back
        </button>
        <button disabled={sending} className="primary" onClick={analyse}>
          {sending ? "Analysing…" : "Analyse"}
        </button>
      </footer>
    </Dialog>
  );
}

function signalLabel(signals?: Usage) {
  if (!signals || signals === "Unknown") return "Historical skill use unknown";
  return signals
    .map(
      (s) => s.event + " · L" + s.line + (s.via_alias ? " (linked path)" : ""),
    )
    .join(", ");
}

type DetailProps = Shared & {
  details?: Details;
  restart: (r: string[]) => void;
};
export function Improvements({
  impact,
  details,
  entries,
  inspect,
  open,
  selected,
  restart,
}: DetailProps) {
  const [editing, edit] = useState<"revise" | "reject" | null>(null);
  const [value, set] = useState("");
  const [outcome, record] = useState("");
  const [note, write] = useState<string>();
  const [follow, link] = useState<string>();
  const r = details?.review;
  const p = r?.proposal;
  async function action(kind: string) {
    if (!r) return;
    try {
      if (kind === "apply" || kind === "undo")
        await call("change", r.id, kind === "undo");
      else if (kind === "follow")
        await call(
          "follow",
          r.id,
          outcome || r.outcome,
          note ?? r.note ?? "",
          follow ?? r.follow_ref ?? "",
        );
      else await call("decide", r.id, kind, value);
      edit(null);
    } finally {
      await inspect(r.id);
    }
  }
  return (
    <section className="split">
      <aside>
        <div className="pad">
          <h2>Improvements</h2>
          <small>{entries.length} saved reviews</small>
        </div>
        <div className="scroll results">
          {entries.map((e) => (
            <button
              key={e.id}
              className={"result " + (r?.id === e.id ? "active" : "")}
              onClick={() => inspect(e.id)}
            >
              <div className="row">
                <b>{e.name}</b>
                <span className="badge">{label(e.status)}</span>
              </div>
              <small>
                {e.created.slice(0, 16).replace("T", " ")} UTC ·{" "}
                {e.status === "applied" ? e.outcome : e.intent}
              </small>
            </button>
          ))}
        </div>
      </aside>
      <main>
        {!r || !details ? (
          <div className="empty">
            <History />
            <h2>{entries.length ? "Open a review" : "No reviews yet"}</h2>
            <p>
              Select turns in Conversations and choose Review skill to get
              started.
            </p>
          </div>
        ) : (
          <>
            <header>
              <div>
                <h2>
                  {r.name} <span className="badge">{label(r.status)}</span>
                </h2>
                <small>
                  {r.target.skills}/{r.path}
                </small>
              </div>
              <button
                className="link"
                onClick={() => impact(r.target.skills + "/" + r.path)}
              >
                Check project impact
              </button>
              <button
                onClick={() => restart(details.evidence.map((t) => t.ref))}
              >
                Review again
              </button>
            </header>
            <div className="scroll paper">
              {details.errors.map((err) => (
                <p key={err} className="notice">
                  {err}
                </p>
              ))}
              {r.external && (
                <Fold title="External changes" open>
                  <Diff text={r.external} />
                </Fold>
              )}
              {r.reverse && (
                <Fold
                  title="Reverse diff for manual recovery"
                  open={!!details.errors.length}
                >
                  <Diff text={r.reverse} />
                </Fold>
              )}
              <div className="row">
                <b>
                  {r.intent === "standing"
                    ? "Project rule"
                    : r.intent === "exception"
                      ? "One-off exception"
                      : "Uncertain"}{" "}
                  · {r.target.scope}
                </b>
                <small>
                  {r.model ? [r.model, r.prompt].join(" · ") : "Local only"}
                </small>
              </div>
              <div className="reviewGrid">
                <div>
                  <h3>Evidence</h3>
                  {details.evidence.map((t) => (
                    <Citation key={t.ref} turn={t} open={open}>
                      {r.contrary.includes(t.ref) && <b>Counterexample</b>}
                      <small>{signalLabel(r.usage?.[t.ref])}</small>
                    </Citation>
                  ))}
                  <small>These signals cannot establish compliance.</small>
                </div>
                <div>
                  <h3>{p ? "Diagnosis" : "Local decision"}</h3>
                  <p>
                    {p?.reason || "This exception does not change the skill."}
                  </p>
                  {p && (
                    <>
                      <b>Current instruction or gap</b>
                      <p className="plain">{p.instruction}</p>
                      <b>Uncertainty</b>
                      <p>{p.uncertainty}</p>
                    </>
                  )}
                  {r.diff && (
                    <>
                      <h3>Proposed change</h3>
                      <Diff text={r.diff} />
                    </>
                  )}
                  {r.reason && <p>Rejected · {r.reason}</p>}
                </div>
              </div>
              <Fold title="Skill at review time">
                <pre>{r.before}</pre>
              </Fold>
              {details.current?.local && (
                <Fold title="Working copy changes from HEAD">
                  <Diff text={details.current.local} />
                </Fold>
              )}
              {p && (
                <>
                  <h3>Check in a fresh session</h3>
                  <p>{p.task}</p>
                  <b>Expected result</b>
                  <p>{p.expected}</p>
                  <b>Preserve</b>
                  <p>{p.preserve}</p>
                </>
              )}
              {r.status === "applied" && (
                <>
                  <h3>Follow-up · {r.outcome}</h3>
                  <p>
                    The file changed. A running agent may still be using an
                    earlier version.
                  </p>
                  <div className="actions">
                    <select
                      aria-label="Outcome"
                      value={outcome || r.outcome}
                      onChange={(e) => record(e.target.value)}
                    >
                      {["untested", "worked", "recurred", "inconclusive"].map(
                        (v) => (
                          <option key={v}>{v}</option>
                        ),
                      )}
                    </select>
                    <button
                      onClick={() =>
                        link(selected.length === 1 ? selected[0] : "")
                      }
                      disabled={selected.length !== 1}
                    >
                      Link selected turn
                    </button>
                  </div>
                  <p>
                    Select one later turn in Conversations to link it, or enter
                    a manual observation.
                  </p>
                  {(follow ?? r.follow_ref) && (
                    <div className="actions">
                      <button
                        className="link"
                        onClick={() => open((follow ?? r.follow_ref)!)}
                      >
                        Open linked turn
                      </button>
                      <button onClick={() => link("")}>Unlink</button>
                    </div>
                  )}
                  <textarea
                    placeholder="Observation"
                    value={note ?? r.note ?? ""}
                    onChange={(e) => write(e.target.value)}
                  />
                  <button onClick={() => action("follow")}>Save outcome</button>
                </>
              )}
            </div>
            {["proposed", "accepted"].includes(r.status) && (
              <footer>
                <div className="actions">
                  <button
                    onClick={() => {
                      set("");
                      edit("reject");
                    }}
                  >
                    Reject
                  </button>
                  <button
                    onClick={() => {
                      set(p?.replacement || "");
                      edit("revise");
                    }}
                  >
                    Revise
                  </button>
                </div>
                <span>
                  {r.status === "accepted"
                    ? "Apply writes one file"
                    : "Accept leaves the file unchanged"}
                </span>
                <button
                  className="primary"
                  disabled={!!details.errors.length}
                  onClick={() =>
                    action(r.status === "accepted" ? "apply" : "accept")
                  }
                >
                  <Check />
                  {r.status === "accepted" ? "Apply" : "Accept"}
                </button>
              </footer>
            )}
            {r.status === "applied" && (
              <footer>
                <b>Applied to working copy</b>
                <button onClick={() => action("undo")}>
                  <Undo2 />
                  Undo
                </button>
              </footer>
            )}
            {editing && (
              <Dialog
                title={
                  editing === "reject"
                    ? "Reason for rejection"
                    : "Edit replacement"
                }
                close={() => edit(null)}
              >
                <div className="pad">
                  <textarea
                    autoFocus
                    value={value}
                    onChange={(e) => set(e.target.value)}
                  />
                </div>
                <footer>
                  <span>
                    {editing === "revise"
                      ? "Regenerating the diff clears acceptance."
                      : ""}
                  </span>
                  <button className="primary" onClick={() => action(editing)}>
                    {editing === "reject" ? "Reject" : "Update diff"}
                  </button>
                </footer>
              </Dialog>
            )}
          </>
        )}
      </main>
    </section>
  );
}
