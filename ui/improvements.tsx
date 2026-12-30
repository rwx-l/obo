import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { ChevronRight, CircleHelp, Search } from "lucide-react";
import {
  call,
  label,
  type Entry,
  type Info,
  type Pattern,
  type ScanBatch,
} from "./api";
import type { useVerification } from "./verification";
import { AnalysisHistory, Scan } from "./discoveries";
import { cardSummary } from "./manual";
import { ScheduleAlert } from "./automatic";

export type WorkProps = {
  info: Info;
  monitor: ReturnType<typeof useVerification>;
  open: (id: string) => void;
  inspect: (id: string) => void;
  running: boolean;
  resume: () => void;
  settings: () => void;
  evidence: () => void;
  refreshSchedule: () => void;
};
const states = {
  inbox: "Review change",
  verify: "Investigate",
  followup: "Verify fix",
  earlier: "Earlier analysis",
  dismissed: "Dismissed",
  resolved: "Resolved",
};

export function CardHeading({
  title,
  icon,
  action,
  count,
}: {
  title: string;
  icon?: ReactNode;
  action?: ReactNode;
  count?: number;
}) {
  const [expanded, setExpanded] = useState(false);
  const id = useId();
  const summary = cardSummary(title);
  const note = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (expanded) note.current?.scrollIntoView({ block: "nearest" });
  }, [expanded]);
  return (
    <>
      <div className="evHeading cardHeading">
        {icon}
        <h3>
          {title}
          {count != null && ` · ${count}`}
        </h3>
        <button
          className="icon"
          aria-label={"Explain " + title}
          aria-expanded={expanded}
          aria-controls={id}
          onClick={() => setExpanded(!expanded)}
          onKeyDown={(event) => {
            if (event.key === "Escape") setExpanded(false);
          }}
        >
          <CircleHelp />
        </button>
        {action}
      </div>
      <div
        role="note"
        className="cardHelp"
        ref={note}
        id={id}
        hidden={!expanded}
      >
        {expanded && summary}
      </div>
    </>
  );
}

function FindingRow({
  card: c,
  open,
}: {
  card: Pattern;
  open: WorkProps["open"];
}) {
  const result =
    c.bucket === "resolved"
      ? c.fix?.outcome === "worked"
        ? "Verified by user"
        : c.fix?.outcome === "judged"
          ? "Model judgment"
          : c.reason
      : c.action || c.reason;
  return (
    <button className="finding" onClick={() => open(c.id)}>
      <span>
        {c.title}
        <small>{result}</small>
      </span>
      <span className="next">
        {states[c.bucket]}
        <ChevronRight />
      </span>
    </button>
  );
}

function ReviewRow({
  entry,
  inspect,
}: {
  entry: Entry & { matches?: boolean };
  inspect: WorkProps["inspect"];
}) {
  return (
    <button className="finding" onClick={() => inspect(entry.id)}>
      <span>
        {entry.name}
        <small>
          {entry.created.slice(0, 10)} · {entry.classification}
          {entry.matches === false && " · File changed"}
        </small>
      </span>
      <span className="next">
        {label(entry.status === "applied" ? entry.outcome : entry.status)}
        <ChevronRight />
      </span>
    </button>
  );
}

export function Improvements({
  info,
  monitor,
  open,
  inspect,
  running,
  resume,
  settings,
  evidence,
  refreshSchedule,
  history,
  refresh,
}: WorkProps & { history: boolean; refresh: () => void }) {
  const [batch, queue] = useState<ScanBatch>();
  const entries = monitor.snapshot?.entries ?? [];
  const [selection, choose] = useState<{
    batch: ScanBatch;
    recheck: boolean;
  }>();
  const [message, announce] = useState("");
  const [revision, bump] = useState(0);
  const [limit, more] = useState(20);
  const [query, search] = useState("");
  const { snapshot, check, error } = monitor;
  const cards = snapshot?.cards ?? [];
  const pending = batch?.pending ?? 0;
  const model = info.config.connection?.model;
  useEffect(() => {
    let active = true;
    call("scan_batch").then((b) => {
      if (active) {
        queue(b);
      }
    });
    return () => {
      active = false;
    };
  }, [info, revision, snapshot]);
  useEffect(() => {
    if (!message) return;
    const timer = window.setTimeout(() => announce(""), 6000);
    return () => window.clearTimeout(timer);
  }, [message]);
  async function finished() {
    choose(undefined);
    refreshSchedule();
    refresh();
    const next = await check();
    if (!next) return;
    const prior = new Set(cards.map((c) => c.id));
    const added = next.cards.filter((c) => !prior.has(c.id));
    const completed = (await call("scan_batch")).runs[0]?.completed ?? 0;
    announce(
      "Analysed " +
        completed +
        (completed === 1 ? " exchange. " : " exchanges. ") +
        (added.length
          ? added.length +
            " new " +
            (added.length === 1 ? "discovery." : "discoveries.")
          : "No new discoveries."),
    );
  }
  const { ready, decisions, follow, resolved, checks } = monitor.work;
  const filter = query.trim().toLowerCase();
  const matches = (...values: (string | undefined | null)[]) =>
    values.join(" ").toLowerCase().includes(filter);
  const rows = history
    ? cards.filter((c) =>
        matches(
          c.title,
          c.target,
          c.reason,
          c.action,
          c.previous_action,
          c.fix?.path,
          c.fix?.note,
          c.classification,
          states[c.bucket],
        ),
      )
    : ready;
  const reviews = history
    ? entries.filter((e) =>
        matches(e.name, e.classification, e.status, e.outcome),
      )
    : decisions;
  const last = batch?.runs[0];
  if (history)
    return (
      <section>
        <div className="evHeading">
          <h3>Findings and file changes</h3>
          <input
            type="search"
            aria-label="Search improvements"
            placeholder="Search improvements"
            value={query}
            onChange={(e) => {
              search(e.target.value);
              more(20);
            }}
          />
        </div>
        {!reviews.length && !rows.length && (
          <p>{filter ? "No matches." : "No findings or changes yet."}</p>
        )}
        {reviews.slice(0, limit).map((entry) => (
          <ReviewRow key={entry.id} entry={entry} inspect={inspect} />
        ))}
        {rows.slice(0, limit).map((card) => (
          <FindingRow key={card.id} card={card} open={open} />
        ))}
        {(rows.length > limit || reviews.length > limit) && (
          <button onClick={() => more(limit + 20)}>
            Show more improvements
          </button>
        )}
        {batch && <AnalysisHistory batch={batch} />}
      </section>
    );
  return (
    <>
      <section>
        <CardHeading
          title="Needs attention"
          action={
            <button className="link" onClick={evidence}>
              <Search />
              Find evidence
            </button>
          }
        />
        {(!batch || !snapshot) && !error && (
          <small>Checking for decisions…</small>
        )}
        <ScheduleAlert info={info} resume={resume} running={running} />
        {error && <p role="alert">{error}</p>}
        {last &&
          last.state !== "complete" &&
          last.state !== "running" &&
          !info.schedule_status?.paused && (
            <p className="notice">
              <strong>Analysis {last.state}</strong> {last.error} Unfinished
              exchanges stay pending.
            </p>
          )}
        {message && <p role="status">{message}</p>}
        {batch &&
          pending > 0 &&
          info.config.schedule?.mode !== "automatic" &&
          (model ? (
            <button
              className="finding"
              disabled={running}
              onClick={() => choose({ batch, recheck: false })}
            >
              Review {pending} pending{" "}
              {pending === 1 ? "exchange" : "exchanges"}
              <ChevronRight />
            </button>
          ) : (
            <button onClick={settings}>Connect a model</button>
          ))}
        {rows.map((card) => (
          <FindingRow key={card.id} card={card} open={open} />
        ))}
        {reviews.map((entry) => (
          <ReviewRow key={entry.id} entry={entry} inspect={inspect} />
        ))}
        {!rows.length &&
          !reviews.length &&
          snapshot &&
          batch &&
          (!pending || info.config.schedule?.mode === "automatic") &&
          !error &&
          !info.schedule_status?.paused && <p>No findings need a decision.</p>}
      </section>
      {(follow.length > 0 || checks.length > 0) && (
        <section>
          <CardHeading title="Awaiting verification" />
          {follow.map((card) => (
            <FindingRow key={card.id} card={card} open={open} />
          ))}
          {checks.map((entry) => (
            <ReviewRow key={entry.id} entry={entry} inspect={inspect} />
          ))}
        </section>
      )}
      {!!resolved.length && (
        <section>
          <CardHeading title="Resolved findings" />
          {resolved.slice(0, 3).map((card) => (
            <FindingRow key={card.id} card={card} open={open} />
          ))}
        </section>
      )}
      {batch &&
        (!!batch.scanned ||
          (pending > 0 && info.config.schedule?.mode === "automatic")) &&
        model && (
          <details>
            <summary>
              Analysis · {batch.scanned} of {batch.scanned + pending} exchanges
              reviewed
            </summary>
            {batch.scanned > 0 && (
              <button
                disabled={running}
                onClick={async () => {
                  const next = await call("scan_batch", 0, true);
                  if (next.pending) choose({ batch: next, recheck: true });
                  else announce("No unmatched exchanges to recheck.");
                }}
              >
                Recheck unmatched exchanges
              </button>
            )}
            {pending > 0 && info.config.schedule?.mode === "automatic" && (
              <button
                disabled={running}
                onClick={() => choose({ batch, recheck: false })}
              >
                Review pending exchanges
              </button>
            )}
          </details>
        )}
      {selection && (
        <Scan
          initial={selection.batch}
          recheck={selection.recheck}
          subscription={info.config.connection?.provider === "codex"}
          close={() => choose(undefined)}
          failed={() => bump((n) => n + 1)}
          done={finished}
        />
      )}
    </>
  );
}
