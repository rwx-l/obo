import { useEffect, useLayoutEffect, useRef, useState } from "react";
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
import { Sources, Overview, Provenance, RegisterObserved } from "./inventory";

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

export const choices = {
  standing:
    "Review a standing rule for all linked projects · allow a proposed edit",
  exception: "Save a one-off exception locally",
  uncertain: "I’m unsure whether this skill applies · diagnosis only",
};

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
    inspectExternal: (ref: string, include: boolean) => void;
    registered: (id: string) => Promise<void>;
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
  inspectExternal,
  registered,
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
    const result = source.registered
      ? await call("skill", source.id, selected)
      : undefined;
    const read =
      source.registered || source.missing
        ? undefined
        : await call(
            "read_source",
            source.id,
            context?.ref || "",
            !!source.external,
          );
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
  const allowed = intent === "standing";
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
          <Overview
            {...inventory}
            open={open}
            inspectExternal={inspectExternal}
            choose={select}
          />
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
              {item.kind === "Skill" ? (
                <RegisterObserved
                  id={item.id}
                  path={item.absolute}
                  focus={context?.ref || ""}
                  external={item.external}
                  registered={registered}
                />
              ) : (
                <span>Local inspection only</span>
              )}
              {!item.external && (
                <button onClick={() => related(item)}>
                  <Search />
                  Find related turns
                </button>
              )}
            </footer>
          </>
        ) : (
          <>
            <header>
              <div>
                <h2>{skill.name}</h2>
                <small>{item.absolute}</small>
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
                  {skill.target.scope === "directory" ? (
                    "Local directory"
                  ) : (
                    <>
                      Git · {skill.revision || "No commit"} ·{" "}
                      {skill.staged ? "Staged · " : ""}
                      {skill.dirty ? "Local edits" : "Matches index"}
                    </>
                  )}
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
                  <p className="muted">
                    Applying an edit changes the registered file for every
                    project linked to it.
                  </p>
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

function AnalysisProgress({
  token,
  count,
  multiple,
  subscription,
}: {
  token: string;
  count?: number;
  multiple: boolean;
  subscription: boolean;
}) {
  const [started] = useState(Date.now);
  const [seconds, elapsed] = useState(0);
  const [phase, stage] = useState(count ? "checking" : "waiting");
  const [completed, saved] = useState(0);
  const [stopping, stop] = useState(false);
  useEffect(() => {
    let active = true;
    let timer: number;
    const clock = window.setInterval(
      () => elapsed(Math.floor((Date.now() - started) / 1000)),
      250,
    );
    async function poll() {
      try {
        const current = await call("scan_progress", token);
        if (active && current) {
          stage(current.phase);
          saved(current.completed);
        }
      } catch {
        if (active) stage("unknown");
      }
      if (active) timer = window.setTimeout(poll, 500);
    }
    if (count) poll();
    return () => {
      active = false;
      window.clearTimeout(timer);
      window.clearInterval(clock);
    };
  }, [token, count, started]);
  const provider = subscription ? "Codex" : "the model API";
  const message =
    phase === "checking"
      ? "Checking the selected exchanges…"
      : phase === "saving"
        ? "Validating the response and saving results…"
        : phase === "unknown"
          ? "Waiting for a status update…"
          : "Waiting for " + provider + "…";
  return (
    <Dialog
      title={
        count
          ? "Analysing " + count + (count === 1 ? " exchange" : " exchanges")
          : "Analysing request"
      }
    >
      <div className="pad">
        <div className="row">
          <strong role="status">{message}</strong>
          <small>{seconds}s elapsed</small>
        </div>
        <progress aria-label="Request activity" />
        {multiple && (
          <>
            <p>
              {completed} of {count} exchanges saved
            </p>
            <progress
              aria-label="Selection progress"
              value={completed}
              max={count}
            />
          </>
        )}
        <p>
          {subscription ? "Obo allows 120 seconds" : "Obo allows 45 seconds"}{" "}
          per request.
          {multiple && " Completed exchanges are saved as you go."}
        </p>
      </div>
      {multiple && (
        <footer>
          <button
            disabled={stopping}
            onClick={async () => {
              stop(true);
              try {
                if (!(await call("stop_scan", token))) stop(false);
              } catch (error) {
                stop(false);
                throw error;
              }
            }}
          >
            {stopping
              ? "Stopping after this request…"
              : "Stop after this request"}
          </button>
        </footer>
      )}
    </Dialog>
  );
}

export function ModelPreview({
  discovery,
  skillReview,
  preview,
  subscription,
  close,
  submit,
}: {
  preview: Preview;
  discovery?: number;
  skillReview?: { name: string; count: number };
  subscription: boolean;
  close: () => void;
  submit: () => Promise<void>;
}) {
  const [sending, send] = useState(false);
  const extra = preview.additional ?? [];
  async function analyse() {
    if (sending) return;
    send(true);
    try {
      await submit();
    } finally {
      close();
    }
  }
  if (sending)
    return (
      <AnalysisProgress
        token={preview.token}
        count={discovery}
        multiple={extra.length > 0}
        subscription={subscription}
      />
    );
  return (
    <Dialog title="Review model request">
      <div className="pad scroll">
        <b>
          {preview.data.model} ·{" "}
          {discovery
            ? "Semantic discovery"
            : preview.assessment
              ? "Discovery assessment"
              : preview.allowed
                ? "Edit permitted"
                : "Diagnosis only"}
        </b>
        <code>{preview.endpoint}</code>
        {preview.selection && (
          <p role="status" className="notice">
            History changed. Review the updated selection of{" "}
            {preview.selection.pending}{" "}
            {preview.selection.pending === 1 ? "exchange" : "exchanges"} before
            sending.
          </p>
        )}
        {extra.length > 0 ? (
          <div className="notice">
            <strong>
              {discovery} exchanges · {extra.length + 1} requests
            </strong>
            <p>
              Analyse sends all selected exchanges in sequence. Later requests
              can reuse pattern titles generated during this run to match
              related feedback.{" "}
              {subscription
                ? "Your ChatGPT plan’s usage limits apply."
                : "Each API request may be billable."}
            </p>
          </div>
        ) : (
          <p className="notice">
            {subscription
              ? "Analyse sends the material below to Codex for a read-only review using your ChatGPT plan."
              : "Analyse sends this material once. API use may be billable."}{" "}
            Go back to remove sensitive excerpts.
          </p>
        )}
        {skillReview && (
          <p>
            The request includes the entire <strong>{skillReview.name}</strong>{" "}
            skill and {skillReview.count} complete selected{" "}
            {skillReview.count === 1 ? "turn" : "turns"}, including text outside
            the excerpts. Check for sensitive information before sending.
          </p>
        )}
        <Fold title="Model instructions" open={!skillReview}>
          <pre>{preview.data.messages[0].content}</pre>
        </Fold>
        {extra.length > 0 ? (
          [preview.data.messages[1].content, ...extra].map((text, i) => (
            <Fold
              title={"Request " + (i + 1) + " of " + (extra.length + 1)}
              key={i}
            >
              <pre>{text}</pre>
            </Fold>
          ))
        ) : skillReview ? (
          <Fold title="Full request contents">
            <pre>{preview.data.messages[1].content}</pre>
          </Fold>
        ) : (
          <>
            <h3>Request contents</h3>
            <pre>{preview.data.messages[1].content}</pre>
          </>
        )}
        {preview.data.max_completion_tokens && (
          <small>
            Output limit · {preview.data.max_completion_tokens} tokens
          </small>
        )}
      </div>
      <footer>
        <button
          onClick={async () => {
            await call("discard");
            close();
          }}
        >
          <ArrowLeft />
          Back
        </button>
        <button className="primary" onClick={analyse}>
          Analyse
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
  const r = details?.review;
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
          <ReviewDetail
            {...{ details, inspect, open, selected, impact, restart }}
          />
        )}
      </main>
    </section>
  );
}

export function ReviewDetail({
  details,
  inspect,
  open,
  selected,
  restart,
  impact,
  summary,
  verification,
}: Pick<Shared, "inspect" | "open" | "selected"> & {
  details: Details;
  restart?: DetailProps["restart"];
  impact?: Shared["impact"];
  summary?: React.ReactNode;
  verification?: boolean;
}) {
  const [editing, edit] = useState<"revise" | "reject" | null>(null);
  const [value, set] = useState("");
  const [outcome, record] = useState("");
  const [note, write] = useState<string>();
  const [follow, link] = useState<string>();
  const r = details.review;
  const p = r?.proposal;
  async function action(kind: string) {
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
  const change = r.diff && (
    <>
      <h3>Proposed change</h3>
      <Diff text={r.diff} />
    </>
  );
  const evidence = (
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
  );
  const reviewContext = (
    <>
      {r.reverse && (
        <Fold
          title="Reverse diff for manual recovery"
          open={!!details.errors.length}
        >
          <Diff text={r.reverse} />
        </Fold>
      )}
      {summary && change}
      {summary}
      <div className="row">
        <b>
          {r.intent === "standing"
            ? "Standing rule"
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
        {summary ? (
          <Fold title={"Reviewed evidence · " + details.evidence.length}>
            {evidence}
          </Fold>
        ) : (
          evidence
        )}
        <div>
          <h3>{p ? "Diagnosis" : "Local decision"}</h3>
          <p>{p?.reason || "This exception does not change the skill."}</p>
          {p && (
            <>
              <b>Current instruction or gap</b>
              <p className="plain">{p.instruction}</p>
              <b>Uncertainty</b>
              <p>{p.uncertainty}</p>
            </>
          )}
          {!summary && change}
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
    </>
  );
  return (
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
        {impact && (
          <button
            className="link"
            onClick={() => impact(r.target.skills + "/" + r.path)}
          >
            Check project impact
          </button>
        )}
        {restart && (
          <button onClick={() => restart(details.evidence.map((t) => t.ref))}>
            Review again
          </button>
        )}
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
        {verification ? (
          <Fold title="Review and evidence">{reviewContext}</Fold>
        ) : (
          reviewContext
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
              The file changed. A running agent may still be using an earlier
              version.
            </p>
            <div className="actions">
              <select
                aria-label="Outcome"
                value={outcome || r.outcome}
                onChange={(e) => record(e.target.value)}
              >
                {["untested", "worked", "recurred", "inconclusive"].map((v) => (
                  <option key={v}>{v}</option>
                ))}
              </select>
              <button
                onClick={() => link(selected.length === 1 ? selected[0] : "")}
                disabled={selected.length !== 1}
              >
                Link selected turn
              </button>
            </div>
            <p>
              Select one later turn in Conversations to link it, or enter a
              manual observation.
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
              ? "Apply updates all linked projects"
              : "Accept leaves the file unchanged"}
          </span>
          <button
            className="primary"
            disabled={!!details.errors.length}
            onClick={() => action(r.status === "accepted" ? "apply" : "accept")}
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
            editing === "reject" ? "Reason for rejection" : "Edit replacement"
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
  );
}
