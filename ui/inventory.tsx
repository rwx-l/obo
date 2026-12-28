import { useLayoutEffect, useRef, useState } from "react";
import { BookOpen, FileText, History, Layers3 } from "lucide-react";
import {
  call,
  type Catalog,
  type Summary,
  type Turn,
  type SessionContext,
} from "./api";
import { Fold } from "./common";

function signal(s: Summary) {
  if (s.events?.some((e) => e.event === "Skill block")) return "Skill block";
  if (s.events?.some((e) => e.event === "File read")) return "File read";
  if (s.events?.length) return "Listed";
  return "Unknown";
}

function change(s: Summary) {
  if (s.missing) return s.scopes.includes("Transcript") ? "" : "Unavailable";
  if (s.new) return "New since scan";
  if (s.previous && s.previous.sha256 !== s.sha256) return "Changed since scan";
  return "";
}

type Props = Catalog & {
  selected: string;
  choose: (item: Summary) => void;
  turns: Turn[];
  focusTurn: (ref: string) => void;
};

export function Sources({
  skills,
  warnings,
  context,
  selected,
  choose,
  turns,
  focusTurn,
}: Props) {
  const active = useRef<HTMLButtonElement>(null);
  useLayoutEffect(() => {
    active.current?.scrollIntoView({ block: "nearest" });
  }, [selected]);
  const [query, filter] = useState("");
  const [group, pick] = useState("All sources");
  const groups: Record<string, (s: Summary) => boolean> = {
    "All sources": () => true,
    "In transcript": (s) => !!s.events?.length,
    Library: (s) => s.managed,
    "Read only": (s) => s.kind === "Skill" && !s.managed,
    ...(context?.external
      ? { "External instructions": (s: Summary) => !!s.external }
      : {}),
    Instructions: (s) => s.kind === "Instructions",
    "Duplicate names": (s) => s.duplicate,
    Changes: (s) => !!change(s),
  };
  const matches = skills.filter(
    (s) =>
      groups[group](s) &&
      [s.name, s.description, s.absolute, ...s.aliases, ...s.scopes]
        .join(" ")
        .toLowerCase()
        .includes(query.toLowerCase()),
  );
  return (
    <aside>
      <div className="pad sources">
        <div className="row">
          <h2>Skills &amp; instructions</h2>
          <small>
            {matches.length} / {skills.length}
          </small>
        </div>
        {context && (
          <div className="scope">
            <div className="row">
              <b>
                <History />
                Through line {context.line}
              </b>
              {turns.some((t) => t.ref !== context.ref) && (
                <select
                  aria-label="Inspect turn"
                  value={context.ref}
                  onChange={(e) => focusTurn(e.target.value)}
                >
                  {!turns.some((t) => t.ref === context.ref) && (
                    <option value={context.ref}>Focused turn</option>
                  )}
                  {turns.map((t) => (
                    <option key={t.ref} value={t.ref}>
                      {t.session.slice(0, 8)} · L{t.line} · {t.role}
                    </option>
                  ))}
                </select>
              )}
            </div>
            <small title={context.path}>{context.session}</small>
            <small>
              {context.model || "Model unknown"} · Codex{" "}
              {context.cli || "version unknown"}
            </small>
          </div>
        )}
        <input
          type="search"
          placeholder="Filter skills and instructions"
          value={query}
          onChange={(e) => filter(e.target.value)}
        />
        <select
          aria-label="Filter sources"
          value={group}
          onChange={(e) => pick(e.target.value)}
        >
          {Object.entries(groups).map(([name, test]) => (
            <option key={name} value={name}>
              {name} ({skills.filter(test).length})
            </option>
          ))}
        </select>
      </div>
      <div className="scroll results">
        {matches.map((s) => (
          <button
            key={s.id}
            ref={s.id === selected ? active : null}
            className={"result " + (s.id === selected ? "active" : "")}
            onClick={() => choose(s)}
          >
            <b>
              {s.kind === "Skill" ? <BookOpen /> : <FileText />}
              {s.name}
            </b>
            <span className="sourceTags">
              <span className="badge">{s.scopes.join(" · ")}</span>
              {context && (
                <span className={s.events ? "signal" : "muted"}>
                  {signal(s)}
                </span>
              )}
              {s.kind === "Skill" && !s.managed && (
                <span className="muted">Read-only</span>
              )}
              {s.duplicate && <span className="caution">Same name</span>}
              {change(s) && <span className="caution">{change(s)}</span>}
            </span>
            {s.matched.length > 0 && (
              <small className="match">Matches {s.matched.join(", ")}</small>
            )}
            <small title={s.absolute}>
              {s.duplicate ? s.absolute : s.path}
            </small>
          </button>
        ))}
        {!matches.length && (
          <p className="pad">
            No matching sources. Check your filters and folders in Settings.
          </p>
        )}
        {warnings.length > 0 && (
          <p className="notice">
            Skipped unreadable, invalid or unapproved paths ·{" "}
            {warnings.join(", ")}
          </p>
        )}
      </div>
    </aside>
  );
}

export function Overview({
  skills,
  context,
  open,
  inspectExternal,
  choose,
}: Catalog & {
  open: (ref: string) => void;
  inspectExternal: (ref: string, include: boolean) => void;
  choose: Props["choose"];
}) {
  const mentioned = skills.filter((s) => s.events?.length);
  const read = mentioned.filter((s) => signal(s) !== "Listed");
  const externalCount = skills.filter((s) => s.external).length;
  const readOnly = read.filter((s) => s.kind === "Skill" && !s.managed);
  const same = new Set(skills.filter((s) => s.duplicate).map((s) => s.name));
  return (
    <div className="scroll paper overview">
      <div className="eyebrow">
        {context ? "Selected turn" : "Current project"}
      </div>
      <h2>
        {context ? "What could have shaped this turn?" : "Instruction sources"}
      </h2>
      {context && (
        <>
          <button className="link" onClick={() => open(context.ref)}>
            {context.path} · Line {context.line}
          </button>
          <p className="plain">{context.excerpt}</p>
          <code>{context.cwd}</code>
          {context.commit && (
            <code>Recorded project revision · {context.commit}</code>
          )}
          <div className="metrics">
            <div>
              <strong>{read.length}</strong>Skill blocks or reads
            </div>
            <div>
              <strong>{mentioned.length - read.length}</strong>Listed only
            </div>
            <div>
              <strong>{skills.length - mentioned.length}</strong>Use unknown
            </div>
          </div>
          <p>
            A listing shows what the agent could select. A skill block or file
            read suggests the agent saw the instructions. Judge compliance
            against the response.
          </p>
          {readOnly.length > 0 && (
            <>
              <h3>Read-only skills in this conversation</h3>
              <small>Select a skill to check the evidence.</small>
              {readOnly.map((s) => (
                <div key={s.id}>
                  <button className="link" onClick={() => choose(s)}>
                    {s.name} · {signal(s)}
                  </button>
                  <code>{s.absolute}</code>
                </div>
              ))}
            </>
          )}
          <h3>External instructions</h3>
          <p>
            {context.external
              ? externalCount
                ? `Found ${externalCount} additional files. Filter by External instructions to see them. Their presence does not prove Codex used them.`
                : "No additional files found for this turn."
              : "Check personal and system skills, global instructions and cached plugins for conflicts. This read-only scan applies to this turn only."}
          </p>
          <button
            onClick={() => inspectExternal(context.ref, !context.external)}
          >
            {context.external
              ? "Hide external instructions"
              : "Inspect external instructions"}
          </button>
          {context.guidance.length > 0 && (
            <Fold title="Recorded AGENTS.md instructions" open>
              <p>
                These blocks can combine multiple files. Their original sources
                are uncertain.
              </p>
              {context.guidance.map((g) => (
                <code key={g.line + g.hash}>
                  Line {g.line} · SHA-256 {g.hash}
                </code>
              ))}
            </Fold>
          )}
          <h3>First observation</h3>
          <p>
            {context.observed
              ? "Obo first scanned this session directory on " +
                context.observed.slice(0, 16).replace("T", " ") +
                " UTC. Files may already have changed since the conversation."
              : "No first scan is available for this directory."}
            {context.partial
              ? " Some sources could not be read during that scan."
              : ""}
          </p>
        </>
      )}
      <h3>
        <Layers3 /> Current inventory
      </h3>
      <p>
        Choose a source to inspect its instructions, location and version. Only
        Library skills can be reviewed and edited. Matching words affect ranking
        only.
      </p>
      {!!same.size && (
        <p className="notice">
          Multiple sources share a name · {[...same].join(", ")}. Inspect their
          paths separately.
        </p>
      )}
    </div>
  );
}

export function Provenance({
  item: s,
  context,
}: {
  item: Summary;
  context?: SessionContext | null;
}) {
  const [judgement, set] = useState(s.assessment);
  return (
    <div className="provenance">
      <div className="row">
        <b>{s.scopes.join(" · ")}</b>
        <span className="badge">
          {s.managed ? "Review available" : "Read only"}
        </span>
      </div>
      {s.duplicate && (
        <p className="notice">
          Another file has this skill name. Check the path before attributing
          behaviour.
        </p>
      )}
      {context && (
        <>
          <div className="row">
            <b>
              {signal(s)} · through line {context.line}
            </b>
            <label>
              Your assessment{" "}
              <select
                aria-label="Your assessment"
                value={judgement}
                onChange={async (e) => {
                  const value = e.target.value;
                  await call("assess", s.id, context.ref, value, !!s.external);
                  set(value);
                }}
              >
                {[
                  "Unknown",
                  "Followed",
                  "Violated",
                  "Conflicting",
                  "Irrelevant",
                ].map((v) => (
                  <option key={v}>{v}</option>
                ))}
              </select>
            </label>
          </div>
          {s.events?.length ? (
            <Fold title={"Transcript evidence · " + s.events.length} open>
              {s.events.map((e, i) => (
                <div key={i}>
                  <code>
                    Line {e.line} · {e.event} · {e.path}
                  </code>
                  {e.hash && <code>Block SHA-256 · {e.hash}</code>}
                </div>
              ))}
              <small>
                Signals describe the log. They cannot establish compliance or
                the historical target of a link.
              </small>
            </Fold>
          ) : (
            <small>
              No recorded use through this turn. A missing signal is
              inconclusive.
            </small>
          )}
        </>
      )}
      {change(s) && <p className="caution">{change(s)}</p>}
      <Fold title="Source and version">
        {!s.missing && (
          <>
            <code>{s.absolute}</code>
            {s.aliases.map((a) => (
              <code key={a}>Linked from {a}</code>
            ))}
            <code>File SHA-256 · {s.sha256}</code>
          </>
        )}
        {s.previous && (
          <>
            <b>First scan · {context?.observed}</b>
            <code>File SHA-256 · {s.previous.sha256}</code>
            {s.previous.aliases.map((a) => (
              <code key={a}>Linked from {a}</code>
            ))}
          </>
        )}
        <small>
          Disk scans describe local files at observation time. Historical
          versions remain uncertain.
        </small>
      </Fold>
    </div>
  );
}
