import { useEffect, useState } from "react";
import {
  ArrowRight,
  CheckCircle2,
  ChevronRight,
  Clock3,
  FlaskConical,
} from "lucide-react";
import { call, type Info } from "./api";
import { ScheduleAlert } from "./automatic";
import "./overview.css";
import { Evaluations, type LocalReport, type Watch } from "./evaluations";

type Operation = {
  operation: string;
  attempts: number;
  completed: number;
  failed: number;
  met: number;
  missed: number;
  seconds: number | null;
  units: number;
};
type Period = { operations: Operation[]; actions: Record<string, number> };
type Plan = {
  signature: string;
  base: number;
  size: number;
  seconds: number;
  requests: number;
  samples: number;
  splits: number;
  baseline: string;
  candidate: string;
  model: string;
  executions: number[];
};
type Score = {
  matched: number;
  extra: number;
  tokens: number | null;
  seconds: number;
  requests: number;
  missing: [string, number[]][];
  unexpected: [string | null, number[]][];
};
type Release = {
  id: number;
  state: string;
  created: string;
  live: {
    larger: number;
    requests: number;
    seconds: number | null;
    exchanges: number;
  };
  data: Plan & {
    events: { created: string; state: string; reason: string }[];
    trials: { name: string; baseline: Score; candidate: Score }[];
    suite: string;
    fixtures: Record<string, [string, string, string, string | null][]>;
  };
};
export type Dashboard = {
  evaluations: Watch | null;
  scanned: number;
  pending: number;
  current: Period;
  previous: Period;
  findings: {
    id: string;
    bucket: string;
    reason: string;
    title: string;
    outcome: string | null;
  }[];
  executions: {
    id: number;
    started: string;
    operation: string;
    units: number;
    state: string;
    seconds: number | null;
    release: number | null;
    data: {
      version: string;
      prompt: string;
      components: Record<string, string>;
      contract: string;
      dependencies: string;
      assets: string | null;
      input: string;
      model: string;
      provider: string;
      automatic: boolean;
      result?: string;
      verdict?: string;
      refs?: string[];
      tokens?: number;
      settings: Record<string, number>;
      patterns: string[];
    };
  }[];
  decisions: {
    created: string;
    pattern: string | null;
    execution: number | null;
    action: string;
  }[];
  pilot: { history: Release[]; proposal: Plan | null };
};
type Props = {
  local?: LocalReport | null;
  check: () => void;
  activate: (data: Info) => void;
  integrity: () => void;
  info: Info;
  running: boolean;
  resume: () => void;
  open: (id?: string) => void;
  conversation: (id: string) => void;
  metrics: () => void;
  settings: () => void;
};
function duration(n: number | null) {
  return n == null
    ? "—"
    : n < 1
      ? Math.round(n * 1000) + " ms"
      : n < 60
        ? n.toFixed(1) + " s"
        : (n / 60).toFixed(1) + " min";
}
const stamp = (s: string) => s.slice(0, 16).replace("T", " ");
function summary(p: Period) {
  const { worked = 0, recurred = 0 } = p.actions;
  const met = p.operations.reduce((n, r) => n + r.met, 0);
  const rated = p.operations.reduce((n, r) => n + r.met + r.missed, 0);
  const attempts = p.operations.reduce((n, r) => n + r.attempts, 0);
  const scan = p.operations.find((r) => r.operation === "scan");
  return {
    goals: rated ? met + " / " + rated : "—",
    checks: worked + recurred ? worked + " / " + (worked + recurred) : "—",
    actions: Object.values(p.actions).reduce((n, x) => n + x, 0),
    failed: p.operations.reduce((n, r) => n + r.failed, 0),
    attempts,
    seconds: scan?.units ? duration((scan.seconds ?? 0) / scan.units) : "—",
  };
}
function ScoreCell({ value }: { value: Score }) {
  return (
    <td>
      {value.matched}/5 · {value.extra} extra · {value.requests} calls ·{" "}
      {duration(value.seconds)}
      <small>
        {value.tokens == null ? "Tokens unknown" : value.tokens + " tokens"}
      </small>
      {[...value.missing, ...value.unexpected].map(([label, ids], i) => (
        <small key={i}>
          {i < value.missing.length ? "Missed" : "Extra"} ·{" "}
          {label ?? "Unclassified"} ·{" "}
          {ids.map((id) => "E" + (id + 1)).join(", ")}
        </small>
      ))}
    </td>
  );
}
function Evidence({ release: r }: { release: Release }) {
  return (
    <details className="audit">
      <summary>
        Evaluation #{r.id} · {stamp(r.created)} UTC · {r.state}
      </summary>
      <p>
        {r.data.model} · Batch {r.data.base} → {r.data.size} · Suite{" "}
        {r.data.suite.slice(0, 10)}
      </p>
      <p>
        Baseline from requests{" "}
        {r.data.executions.map((id) => "#" + id).join(", ")} · Median{" "}
        {duration(r.data.seconds)} per exchange.
      </p>
      <table>
        <thead>
          <tr>
            <th>Exact groups</th>
            <th>Baseline · {r.data.baseline.slice(0, 8)}</th>
            <th>Candidate · {r.data.candidate.slice(0, 8)}</th>
          </tr>
        </thead>
        <tbody>
          {r.data.trials.map((t) => (
            <tr key={t.name}>
              <td>{t.name}</td>
              <ScoreCell value={t.baseline} />
              <ScoreCell value={t.candidate} />
            </tr>
          ))}
        </tbody>
      </table>
      {Object.entries(r.data.fixtures).map(([name, cases]) => (
        <details key={name}>
          <summary>
            {name} · {cases.length} synthetic exchanges and answer key
          </summary>
          <p>
            The first ID applies to the original order and the second to the
            reversed replay. Each pair with the same category should form one
            finding.
          </p>
          <table>
            <thead>
              <tr>
                <th>IDs</th>
                <th>Request</th>
                <th>Reply</th>
                <th>Follow-up</th>
                <th>Expected</th>
              </tr>
            </thead>
            <tbody>
              {cases.map(([request, reply, follow, expected], i) => (
                <tr key={i}>
                  <td>
                    E{i + 1} / E{cases.length - i}
                  </td>
                  <td>{request}</td>
                  <td>{reply}</td>
                  <td>{follow}</td>
                  <td>{expected ?? "No finding"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      ))}
      {r.data.events.map((e) => (
        <p key={e.state}>
          <strong>
            {stamp(e.created)} · {e.state}
          </strong>{" "}
          {e.reason}
        </p>
      ))}
      <p>
        Live use · {r.live.exchanges} exchanges in {r.live.requests} completed
        requests · {duration(r.live.seconds)}
        {r.live.seconds != null && r.live.exchanges > 0 && (
          <> · {duration(r.live.seconds / r.live.exchanges)} per exchange</>
        )}
      </p>
    </details>
  );
}
function Pilot({
  view,
  info,
  running,
  settings,
  update,
}: { view: Dashboard; update: (d: Dashboard) => void } & Pick<
  Props,
  "info" | "running" | "settings"
>) {
  const { history, proposal } = view.pilot;
  const latest = history[0];
  const active = latest && ["trial", "deployed"].includes(latest.state);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState<number>();
  const disabled = busy || running;
  async function evaluate(plan: Plan) {
    setBusy(true);
    setProgress(0);
    const timer = window.setInterval(async () => {
      const p = await call("scan_progress", plan.signature);
      if (p) setProgress(p.completed);
    }, 700);
    try {
      update(await call("evaluate_pilot", plan.signature));
    } finally {
      window.clearInterval(timer);
      setProgress(undefined);
      setBusy(false);
    }
  }
  async function delegate(enable: boolean) {
    setBusy(true);
    try {
      update(await call("delegate_pilot", latest.id, enable));
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="pilot">
      <div className="row">
        <FlaskConical />
        <h3>Scheduled scan improvements</h3>
        <span className="spacer" />
        <strong>
          {active
            ? latest.state === "trial"
              ? "Trial · " + latest.live.larger + "/3"
              : "Deployed"
            : "Delegation off"}
        </strong>
      </div>
      {latest && (
        <p
          className={
            ["reverted", "blocked"].includes(latest.state) ? "attention" : ""
          }
        >
          {latest.data.events.at(-1)?.reason}
        </p>
      )}
      {active ? (
        <>
          <p>
            Scheduled limit increased from {latest.data.base} to{" "}
            {latest.data.size}. {latest.live.exchanges} exchanges in{" "}
            {latest.live.requests} completed requests.
          </p>
          <button disabled={disabled} onClick={() => delegate(false)}>
            Restore original limit
          </button>
        </>
      ) : proposal ? (
        <>
          <p>
            {proposal.splits} of {proposal.samples} full requests left exchanges
            waiting. Test a limit of{" "}
            <strong>
              {proposal.size} instead of {proposal.base}
            </strong>{" "}
            to reduce requests while preserving findings.
          </p>
          {latest?.state === "passed" &&
            info.config.schedule?.mode === "automatic" && (
              <>
                <p>
                  Delegate one batch of up to {latest.data.size} exchanges per
                  check for three larger batches, then all eligible scheduled
                  scans. Daily limits still apply. A missed goal, failed or
                  interrupted request or excessive latency restores the original
                  limit. Approval expires 30 days after evaluation.
                </p>
                <button
                  className="primary"
                  disabled={disabled}
                  onClick={() => delegate(true)}
                >
                  Delegate scheduled scans
                </button>
              </>
            )}
          {latest?.state === "passed" &&
            info.config.schedule?.mode !== "automatic" && (
              <p>
                Delegation requires automatic discovery. Changing the schedule
                requires a new evaluation.{" "}
                <button className="link" onClick={settings}>
                  Open settings
                </button>
              </p>
            )}
          <details open={busy || !latest}>
            <summary>Compare with the baseline</summary>
            <p>
              Send synthetic exchanges, earlier synthetic titles and the menu to{" "}
              {proposal.model}. The {proposal.requests} manual requests may
              incur charges. Project history and answer keys stay local.
            </p>
            {busy && progress !== undefined ? (
              <button onClick={() => call("stop_scan", proposal.signature)}>
                Stop after this request · {progress}/{proposal.requests}
              </button>
            ) : (
              <button disabled={disabled} onClick={() => evaluate(proposal)}>
                Run evaluation · {proposal.requests} requests
              </button>
            )}
          </details>
        </>
      ) : (
        <p>
          {!info.config.connection?.model
            ? "Connect a model to begin collecting a baseline."
            : "Waiting for two full scan requests and at least one split in the last 30 days. Eligible batch limits are 6–23."}
        </p>
      )}
      <details>
        <summary>What can Obo change?</summary>
        <p>
          Only the scheduled batch limit can increase, up to 24. Manual previews
          and project files stay unchanged. Obo checks five labelled pairs and
          one-off requests on reference and held-out cases in both orders. All
          candidate groups must match exactly with no extras and fewer requests.
          Total replay time may reach 125% of baseline or one second, whichever
          is higher.
        </p>
        <p>
          Live requests may take up to 150% of baseline time per exchange, with
          a one-second minimum allowance per request. A new model, schedule,
          workspace or harness voids approval. Synthetic scores cannot establish
          real-world accuracy.
        </p>
      </details>
      {history.map((r) => (
        <Evidence key={r.id} release={r} />
      ))}
    </section>
  );
}
export function Overview({
  local,
  check,
  activate,
  integrity,
  info,
  open,
  conversation,
  running,
  resume,
  metrics,
  settings,
}: Props) {
  const [view, setView] = useState<Dashboard>();
  function update(next: Dashboard) {
    setView(next);
    check();
  }
  useEffect(() => {
    let active = true;
    call("overview").then((data) => {
      if (active) setView(data);
    });
    return () => {
      active = false;
    };
  }, [info]);
  if (!view) return <main className="pad">Loading Overview…</main>;
  const current = summary(view.current),
    prior = summary(view.previous);
  const attention = view.findings.filter((c) =>
    ["verify", "followup", "inbox"].includes(c.bucket),
  );
  const resolved = view.findings.filter((c) => c.bucket === "resolved");
  const total = view.scanned + view.pending;
  const lookup = new Map(view.findings.map((c) => [c.id, c]));
  const peak = Math.max(
    ...view.current.operations.map((o) => o.seconds ?? 0),
    0.001,
  );
  return (
    <main className="overview scroll">
      <div className="overviewBody">
        <div className="row">
          <div>
            <h2>Discovery overview</h2>
            <p>
              {total
                ? view.scanned + " of " + total + " exchanges analysed"
                : "No exchanges indexed yet"}{" "}
              · Current project
              {local && (
                <>
                  {" "}
                  · Improvement check{" "}
                  {new Date(local.review.checked).toLocaleTimeString([], {
                    hour: "2-digit",
                    minute: "2-digit",
                  })}
                </>
              )}
            </p>
          </div>
          <span className="spacer" />
          <button onClick={metrics}>
            All metrics <ArrowRight />
          </button>
        </div>
        <ScheduleAlert info={info} resume={resume} running={running} />
        <Evaluations
          update={activate}
          local={local}
          open={integrity}
          watch={view.evaluations}
          status={info.schedule_status}
        />
        <section className="scoreboard">
          <div className="row">
            <h3>Last 7 days</h3>
            <span className="spacer" />
            <small>Compared with the previous 7 days · UTC</small>
          </div>
          <div className="scores">
            {[
              ["Goals met", current.goals, prior.goals],
              ["Successful fix checks", current.checks, prior.checks],
              ["Human decisions", current.actions, prior.actions],
              ["Time per exchange", current.seconds, prior.seconds],
              [
                "Failed or interrupted",
                current.attempts
                  ? current.failed + " / " + current.attempts
                  : "—",
                prior.attempts ? prior.failed + " / " + prior.attempts : "—",
              ],
            ].map(([label, value, previous]) => (
              <div key={label}>
                <span>{label}</span>
                <strong>{value}</strong>
                <small>Previously {previous}</small>
              </div>
            ))}
          </div>
          <small>
            Goals count rated requests only. Fix checks count reported successes
            out of successes and recurrences. Model judgments are separate. Scan
            time includes failed attempts.
          </small>
        </section>
        <div className="overviewGrid">
          <section>
            <div className="row">
              <h3>Needs attention</h3>
              <span className="spacer" />
              <button className="link" onClick={() => open()}>
                All discoveries <ArrowRight />
              </button>
            </div>
            {view.pending > 0 && info.config.schedule?.mode !== "automatic" && (
              <button className="finding" onClick={() => open()}>
                {view.pending} pending{" "}
                {view.pending === 1 ? "exchange" : "exchanges"}
                <ChevronRight />
              </button>
            )}
            {!attention.length &&
              (!view.pending || info.config.schedule?.mode === "automatic") && (
                <p>No findings need a decision.</p>
              )}
            {attention.slice(0, 4).map((c) => (
              <button key={c.id} className="finding" onClick={() => open(c.id)}>
                <span>
                  {c.title}
                  <small>{c.reason || "Review the next step"}</small>
                </span>
                <ChevronRight />
              </button>
            ))}
            {attention.length > 4 && (
              <button className="link" onClick={() => open()}>
                View all {attention.length} open findings
              </button>
            )}
          </section>
          <section>
            <div className="row">
              <Clock3 />
              <h3>Time by operation</h3>
            </div>
            {!view.current.operations.length && (
              <p>Run Discovery to start measuring request time.</p>
            )}
            {view.current.operations.map((o) => (
              <div key={o.operation} className="timeRow">
                <div className="row">
                  <strong>{o.operation}</strong>
                  <span className="spacer" />
                  {o.completed}/{o.attempts} complete · {duration(o.seconds)}
                </div>
                <div>
                  <span
                    style={{ width: (100 * (o.seconds ?? 0)) / peak + "%" }}
                  />
                </div>
              </div>
            ))}
            <small>Last 7 days · Request through validation and saving</small>
          </section>
        </div>
        <section>
          <div className="row">
            <CheckCircle2 />
            <h3>Resolved findings · {resolved.length}</h3>
          </div>
          {!resolved.length && (
            <p>
              No resolved findings yet. Check a fix in a fresh session to record
              the outcome.
            </p>
          )}
          {resolved.map((c) => (
            <button key={c.id} className="finding" onClick={() => open(c.id)}>
              <span>
                {c.title}
                <small>
                  {c.outcome === "worked"
                    ? "Verified by user"
                    : c.outcome === "judged"
                      ? "Model judgment"
                      : c.reason}
                </small>
              </span>
              <ChevronRight />
            </button>
          ))}
        </section>
        <Pilot
          view={view}
          update={update}
          info={info}
          running={running}
          settings={settings}
        />
        <section>
          <h3>Evidence</h3>
          <details>
            <summary>Live requests · Latest {view.executions.length}</summary>
            {view.executions.map((r) => (
              <details key={r.id}>
                <summary>
                  #{r.id} · {stamp(r.started)} UTC · {r.operation} ·{" "}
                  {r.data.result ?? r.state} · {duration(r.seconds)}
                </summary>
                <p>
                  {r.data.automatic ? "Scheduled" : "Manual"} ·{" "}
                  {r.data.provider} · {r.data.model} · {r.units} examples ·{" "}
                  {r.data.tokens == null
                    ? "Tokens unknown"
                    : r.data.tokens + " tokens"}{" "}
                  {r.release
                    ? (r.operation === "discussion"
                        ? "· History trial · Study #"
                        : "· Evaluation #") + r.release
                    : ""}
                </p>
                {r.data.patterns.map(
                  (key) =>
                    lookup.has(key) && (
                      <button
                        key={key}
                        className="link"
                        onClick={() => open(key)}
                      >
                        {lookup.get(key)?.title}
                      </button>
                    ),
                )}
                {r.data.refs && (
                  <details>
                    <summary>Source exchanges</summary>
                    <div className="row refs">
                      {r.data.refs.map((ref, index) => (
                        <button
                          className="link"
                          key={ref}
                          onClick={() => conversation(ref)}
                        >
                          E{index + 1}
                        </button>
                      ))}
                    </div>
                  </details>
                )}
                {r.state === "complete" && (
                  <div className="row rating">
                    <label htmlFor={"verdict" + r.id}>
                      Did this request meet its goal?
                    </label>
                    <select
                      id={"verdict" + r.id}
                      disabled={running}
                      value={r.data.verdict ?? "unknown"}
                      onChange={async (event) =>
                        update(
                          await call(
                            "rate_execution",
                            r.id,
                            event.target.value,
                          ),
                        )
                      }
                    >
                      <option value="unknown">Unknown</option>
                      <option value="met">Goal met</option>
                      <option value="missed">Missed goal</option>
                    </select>
                    {r.release && r.operation === "discussion" && (
                      <small>
                        A missed goal stops an active history trial.
                      </small>
                    )}
                    {r.release &&
                      r.operation === "scan" &&
                      view.pilot.history.some(
                        (p) =>
                          p.id === r.release &&
                          ["trial", "deployed"].includes(p.state),
                      ) && (
                        <small>A miss restores the original batch limit.</small>
                      )}
                  </div>
                )}
                <dl>
                  {(
                    [
                      "version",
                      "dependencies",
                      "prompt",
                      "contract",
                      "input",
                      "assets",
                    ] as const
                  ).map(
                    (key) =>
                      r.data[key] && (
                        <div key={key}>
                          <dt>{key}</dt>
                          <dd>
                            <code>{r.data[key]}</code>
                          </dd>
                        </div>
                      ),
                  )}
                </dl>
                <details>
                  <summary>Component versions and settings</summary>
                  <table>
                    <tbody>
                      {Object.entries(r.data.components).map(([name, hash]) => (
                        <tr key={name}>
                          <td>{name}</td>
                          <td>
                            <code>{hash}</code>
                          </td>
                        </tr>
                      ))}
                      {Object.entries(r.data.settings).map(([name, value]) => (
                        <tr key={name}>
                          <td>{name.replaceAll("_", " ")}</td>
                          <td>{value}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </details>
              </details>
            ))}
          </details>
          <details>
            <summary>Human decisions · Latest {view.decisions.length}</summary>
            <p>
              Request numbers link to the last operation involving the finding.
            </p>
            {view.decisions.map((d, i) => (
              <button
                className="finding"
                key={i}
                disabled={!d.pattern || !lookup.has(d.pattern)}
                onClick={() => d.pattern && open(d.pattern)}
              >
                {stamp(d.created)} UTC · {d.action} ·{" "}
                {d.pattern
                  ? (lookup.get(d.pattern)?.title ?? "Earlier finding")
                  : "Request feedback"}{" "}
                {d.execution ? "· #" + d.execution : ""}
              </button>
            ))}
          </details>
        </section>
      </div>
    </main>
  );
}
