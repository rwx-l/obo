import { useEffect, useState } from "react";
import {
  ArrowUpRight,
  ChevronRight,
  CircleCheck,
  ScanSearch,
  Sparkles,
} from "lucide-react";
import { call, type Info, type ProjectMetrics } from "./api";
import { ScheduleStatus } from "./automatic";
import type { Queue } from "./verification";
import type { DiscoveryFolder } from "./discoveries";
import { Benchmarks, percent } from "./benchmarks";

type Props = {
  report: NonNullable<Info["report"]>;
  remaining?: number;
  conversations: (day: string) => void;
  info: Info;
  verification?: Queue;
  resume: () => void;
  running: boolean;
  discoveries: (folder?: DiscoveryFolder) => void;
  improvements: () => void;
};

const dateLabel = new Intl.DateTimeFormat(undefined, {
  day: "numeric",
  month: "short",
  timeZone: "UTC",
});

function Activity({
  activity,
  open,
}: {
  activity: ProjectMetrics["activity"];
  open: Props["conversations"];
}) {
  const [range, setRange] = useState(30);
  const days = activity.slice(-range);
  const peak = Math.max(...days.map((d) => d.turns));
  const total = days.reduce((n, d) => n + d.turns, 0);
  const user = days.reduce((n, d) => n + d.requests, 0);
  return (
    <section className="activity" aria-label="Conversation activity">
      <div className="row">
        <div>
          <h3>Conversation activity</h3>
          <div className="legend">
            {total.toLocaleString()} turns
            <span> You · {user.toLocaleString()}</span>
            <span> Codex · {(total - user).toLocaleString()}</span>
          </div>
        </div>
        <div className="spacer" />
        {peak > 0 && <small>Select a bar to open conversations</small>}
        <div className="segment" aria-label="Activity period" role="group">
          {[7, 30].map((n) => (
            <button
              key={n}
              aria-pressed={range === n}
              onClick={() => setRange(n)}
            >
              {n} days
            </button>
          ))}
        </div>
      </div>
      {peak ? (
        <div className="turnChart">
          <div className="scale">
            <span>{peak.toLocaleString()}</span>
            <span>0</span>
          </div>
          {days.map(({ day, turns, requests }, i) => {
            const date = dateLabel.format(new Date(day));
            const description = `${date} · You ${requests} · Codex ${turns - requests}`;
            return (
              <button
                key={day}
                disabled={!turns}
                data-detail={description}
                aria-description={description}
                aria-label={`Open conversations for ${day} · ${turns} turns`}
                onClick={() => open(day)}
              >
                <span
                  style={{ height: (100 * (turns - requests)) / peak + "%" }}
                />
                <span style={{ height: (100 * requests) / peak + "%" }} />
                {(range === 7 || i % 5 === 0 || i === range - 1) && (
                  <small>{date}</small>
                )}
              </button>
            );
          })}
        </div>
      ) : (
        <div className="noActivity">No turns in the last {range} days.</div>
      )}
    </section>
  );
}

function duration(seconds: number | null) {
  if (seconds === null) return "—";
  if (seconds < 0.1) return "<0.1s";
  if (seconds < 60) return seconds.toFixed(1) + "s";
  return Math.floor(seconds / 60) + "m " + Math.floor(seconds % 60) + "s";
}

const minScans = 5;
const reviewMinutes = 5;
const reviewErrors = 2;

function Performance({
  data: { performance: p, pending },
  remaining,
  expanded,
}: { data: ProjectMetrics; expanded?: boolean } & Pick<Props, "remaining">) {
  const ready = p.completed >= minScans && p.per_minute !== null;
  const backlog = !pending
    ? 0
    : ready && p.per_minute
      ? (pending * 60) / p.per_minute
      : null;
  const busy = p.peak_seconds >= reviewMinutes * 60;
  const slow = backlog !== null && backlog >= reviewMinutes * 60;
  const limited = p.limits >= reviewErrors;
  const evaluate = busy || slow || limited;
  return (
    <details className="scanPerformance" open={expanded}>
      <summary>
        <ChevronRight />
        Scan performance
        <span className="spacer" />
        {p.completed > 0 && (
          <span>
            {p.completed} complete · {duration(p.median_seconds)} median
          </span>
        )}
        <strong className={evaluate ? "caution" : ""}>
          {evaluate
            ? "Benchmark MiniLM"
            : ready
              ? "Below review thresholds"
              : "Collecting data"}
        </strong>
      </summary>
      <p>
        {p.provider ?? "All providers"} · Last 7 UTC days within the 20 most
        recent attempts · {p.completed} complete · {p.failures} failed ·{" "}
        {p.exchanges.toLocaleString()} exchanges in completed scans
      </p>
      <dl>
        <div>
          <dt>Exchanges / min</dt>
          <dd>
            {p.per_minute?.toLocaleString(undefined, {
              maximumFractionDigits: 1,
            }) ?? "—"}
          </dd>
        </div>
        <div>
          <dt>Peak daily scan time</dt>
          <dd className={busy ? "caution" : ""}>
            {p.completed ? duration(p.peak_seconds) : "—"} / {reviewMinutes}m
          </dd>
        </div>
        <div>
          <dt>Est. time for {pending.toLocaleString()} pending</dt>
          <dd className={slow ? "caution" : ""}>
            {pending ? duration(backlog) : "0s"} / {reviewMinutes}m
          </dd>
        </div>
        <div>
          <dt>Quota or rate errors</dt>
          <dd className={limited ? "caution" : ""}>
            {p.limits} / {reviewErrors}
          </dd>
        </div>
      </dl>
      <dl>
        <div>
          <dt>P95 scan time</dt>
          <dd>{duration(p.p95_seconds)}</dd>
        </div>
        <div>
          <dt>Requests / 100 exchanges</dt>
          <dd>
            {p.counted ? ((100 * p.requests) / p.counted).toFixed(1) : "—"}
          </dd>
        </div>
        <div>
          <dt>Input tokens</dt>
          <dd>{p.metered ? p.inputs.toLocaleString() : "—"}</dd>
        </div>
        <div>
          <dt>Output tokens</dt>
          <dd>{p.metered ? p.outputs.toLocaleString() : "—"}</dd>
        </div>
      </dl>
      <p>
        Request counts cover {p.counted} of {p.exchanges} completed exchanges.
        Token totals cover {p.metered} of {p.requests} recorded requests.
      </p>
      <p>
        Minimum requests for pending exchanges ·{" "}
        {p.pending_requests.toLocaleString()}
        {remaining !== undefined &&
          ` · ${remaining.toLocaleString()} automatic requests left today (UTC)`}
      </p>
      <p>
        If any threshold is reached, test whether MiniLM can reduce scan time or
        requests without missing discoveries. Backlog estimates use average
        throughput after {minScans} completed scans. Check Codex usage in the
        bottom bar for subscription limits. Actual charges are unknown.
      </p>
    </details>
  );
}

function Quality({ data }: { data: ProjectMetrics }) {
  const { quality: q, outcomes: o, discoveries: cards } = data;
  const total = Object.values(cards).reduce((a, b) => a + b, 0);
  const earlier = [
    ["Model", q.ratings],
    ["Manual", q.manual_ratings],
  ] as const;
  const tested = (o.worked ?? 0) + (o.recurred ?? 0);
  function rate(label: string, n: number, d: number) {
    return (
      <div>
        <dt>{label}</dt>
        <dd>
          {d ? percent(n / d) : "—"}{" "}
          <small>
            {n} of {d}
          </small>
        </dd>
      </div>
    );
  }
  return (
    <div className="quality">
      <section>
        <h3>Review and fix outcomes</h3>
        <dl>
          {rate("Edits accepted", q.accepted, q.accepted + q.rejected)}
          {rate("Fixes that worked", o.worked ?? 0, tested)}
          {rate("Issues that recurred", o.recurred ?? 0, tested)}
          <div>
            <dt>Median time to resolution</dt>
            <dd>
              {q.resolution_seconds === null
                ? "—"
                : q.resolution_seconds >= 3600
                  ? (q.resolution_seconds / 3600).toFixed(1) + "h"
                  : duration(q.resolution_seconds)}{" "}
              <small>{q.resolutions} timed</small>
            </dd>
          </div>
        </dl>
        <p>
          {cards.dismissed ?? 0} of {total} discoveries dismissed. Use
          Benchmarks to compare discovery results against labelled examples.
        </p>
        <p>
          Acceptance covers decided edits, including undone changes. Fix rates
          use applied edits with a conclusive outcome. {o.untested ?? 0}{" "}
          untested · {o.inconclusive ?? 0} inconclusive.
        </p>
        <p>
          Resolution time runs from the latest assessment to a recorded
          resolution for currently resolved discoveries.
        </p>
      </section>
      {earlier.some(([, counts]) => Object.keys(counts).length > 0) && (
        <details>
          <summary>
            <ChevronRight />
            Earlier ratings
          </summary>
          {earlier.map(
            ([label, counts]) =>
              Object.keys(counts).length > 0 && (
                <p key={label}>
                  <strong>{label}</strong> ·{" "}
                  {Object.entries(counts)
                    .map(([name, n]) => name + " · " + n)
                    .join(" / ")}
                </p>
              ),
          )}
        </details>
      )}
    </div>
  );
}

function Counts({
  rows,
  actions,
}: {
  rows: Record<string, number | undefined>;
  actions?: Record<string, () => void>;
}) {
  return (
    <dl>
      {Object.entries(rows).map(([name, value]) => (
        <div className="row" key={name}>
          <dt>
            {actions?.[name] ? (
              <button className="metricLink" onClick={actions[name]}>
                {name}
                <ArrowUpRight />
              </button>
            ) : (
              name
            )}
          </dt>
          <dd>{(value ?? 0).toLocaleString()}</dd>
        </div>
      ))}
    </dl>
  );
}

function Overview({
  data,
  discoveries,
  improvements,
}: {
  data: ProjectMetrics;
} & Pick<Props, "discoveries" | "improvements">) {
  const { scanned, pending, candidates, discoveries: cards, outcomes } = data;
  const total = scanned + pending;
  const percent = total
    ? (scanned / total).toLocaleString(undefined, {
        style: "percent",
        maximumFractionDigits: 1,
      })
    : "—";
  return (
    <div className="projectTotals">
      <section>
        <h3>
          <ScanSearch /> Analysis coverage
        </h3>
        <strong>{percent}</strong>
        <div>
          {scanned.toLocaleString()} of {total.toLocaleString()} exchanges
          analysed
        </div>
        <progress
          aria-label="Analysed exchanges"
          value={scanned}
          max={total || 1}
        />
        <Counts
          rows={{
            "Pending exchanges": pending,
            "Awaiting more evidence": candidates,
          }}
        />
        {!total && (
          <small>Exchanges need a request, a reply and a follow-up.</small>
        )}
      </section>
      <section>
        <h3>
          <Sparkles /> Discoveries
        </h3>
        <strong>
          {Object.values(cards)
            .reduce((n, v) => n + v, 0)
            .toLocaleString()}
        </strong>
        <Counts
          rows={{
            "Suggested Improvements": cards.inbox,
            "Problems encountered": cards.verify,
            "Verification queue":
              (cards.followup ?? 0) + data.standalone_pending,
            Resolved: cards.resolved,
            Dismissed: cards.dismissed,
            "Earlier analysis": cards.earlier,
          }}
          actions={{
            "Verification queue": () => discoveries("followup"),
            Resolved: () => discoveries("resolved"),
          }}
        />
        {data.standalone_pending > 0 && (
          <small>
            Queue includes {data.standalone_pending}{" "}
            {data.standalone_pending === 1 ? "review" : "reviews"} outside
            Discoveries.
          </small>
        )}
        <button className="link" onClick={() => discoveries()}>
          Open Discoveries <ArrowUpRight />
        </button>
      </section>
      <section>
        <h3>
          <CircleCheck /> Applied fixes
        </h3>
        <strong>
          {Object.values(outcomes)
            .reduce((n, v) => n + v, 0)
            .toLocaleString()}
        </strong>
        <Counts
          rows={{
            Worked: outcomes.worked,
            Recurred: outcomes.recurred,
            Inconclusive: outcomes.inconclusive,
            Untested: outcomes.untested,
          }}
        />
        <button className="link" onClick={improvements}>
          Improvement history <ArrowUpRight />
        </button>
      </section>
    </div>
  );
}

export function Metrics({
  info,
  resume,
  running,
  verification,
  report,
  remaining,
  conversations,
  discoveries,
  improvements,
}: Props) {
  const [data, setData] = useState<ProjectMetrics>();
  const [tab, select] = useState("Overview");
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    call("metrics").then(
      (result) => {
        if (active) {
          setData(result);
          setError("");
        }
      },
      (e) => {
        if (active) setError(e.message);
      },
    );
    return () => {
      active = false;
    };
  }, [report, verification]);
  return (
    <main className="scroll projectMetrics">
      <div>
        <div className="row">
          <h2>Metrics</h2>
          <div
            role="group"
            aria-label="Metric views"
            className="segment metricViews"
          >
            {["Overview", "Performance", "Quality", "Benchmarks"].map(
              (name) => (
                <button
                  key={name}
                  aria-pressed={tab === name}
                  onClick={() => select(name)}
                >
                  {name}
                </button>
              ),
            )}
          </div>
          {report.available && (
            <span>
              {report.count.toLocaleString()} indexed turns ·{" "}
              {report.sessions.toLocaleString()}{" "}
              {report.sessions === 1 ? "session" : "sessions"}
            </span>
          )}
        </div>
        {!report.available ? (
          <p className="notice">
            History unavailable. Check the history folder in Settings.
          </p>
        ) : error ? (
          <p className="notice" role="alert">
            {error} Try refreshing the project.
          </p>
        ) : data && tab === "Benchmarks" ? (
          <Benchmarks
            runs={data.benchmarks}
            saved={(benchmarks) => setData({ ...data, benchmarks })}
          />
        ) : data && tab === "Quality" ? (
          <Quality data={data} />
        ) : data && tab === "Performance" ? (
          <Performance
            key="performance"
            data={data}
            remaining={remaining}
            expanded
          />
        ) : data ? (
          <>
            <div
              className={info.schedule_status ? "scheduledActivity" : undefined}
            >
              <Activity activity={data.activity} open={conversations} />
              <ScheduleStatus
                info={info}
                last={data.last_run}
                resume={resume}
                running={running}
              />
            </div>
            <Performance data={data} remaining={remaining} />
            <h3 className="eyebrow">Project totals</h3>
            <Overview
              data={data}
              discoveries={discoveries}
              improvements={improvements}
            />
          </>
        ) : (
          <p role="status">Loading metrics…</p>
        )}
      </div>
    </main>
  );
}
