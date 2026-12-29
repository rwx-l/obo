import { useEffect, useRef, useState } from "react";
import {
  ArrowDown,
  ArrowUp,
  ArrowUpRight,
  Compass,
  RefreshCw,
} from "lucide-react";
import { call, label, type Info, type HarnessSettings } from "./api";
import { DiscoveryHarness } from "./discoveryHarness";
import type { LocalReport, Watch } from "./evaluations";
import { LiveAudits, issues, type Audit } from "./liveAudits";
import "./evolution.css";

type Priority = { id: string; enabled: boolean };
type Objective = {
  key: string;
  title: string;
  evidence: string;
  action: string;
  criteria: string;
  goal: string;
  status: string;
  usage?: Usage;
  settings?: HarnessSettings;
};
type Week = {
  start: string;
  attempts: number;
  met: number;
  missed: number;
  actions: number;
  failed: number;
  worked: number;
  recurred: number;
  seconds: number | null;
};
type Usage = {
  runs: number;
  requests: number;
  seconds: number;
  tokens: number | null;
};
type Sample = {
  flagged: number[];
  audited?: number;
  audit_flags?: number;
  requests: number;
  units: number;
  met: number;
  missed: number;
  unknown: number;
  failed: number;
  corrections: number;
  recurred: number;
  seconds: number | null;
  tokens: number | null;
};
type FollowUp = {
  study?: number;
  expires?: string;
  ratings?: { id: number; turns: number; verdict: string }[];
  suggested?: HarnessSettings;
  key: string;
  title: string;
  created: string;
  updated: string;
  phase: string;
  status: string;
  job: string;
  action: string;
  watches?: { study: number; issue: keyof typeof issues; examples: number[] }[];
  baseline: Sample;
  live: Sample;
};
type Scores = Record<string, number | null>;
type Evidence = {
  issue?: keyof typeof issues | null;
  reopens?: number | null;
  hypothesis?: string;
  validation?: { before?: Scores; after?: Scores };
  before?: Scores;
  after?: Scores;
  reason?: string;
};
type Study = Evidence & {
  id: number;
  key: string;
  state: string;
  title: string;
  evidence: string;
  goal: string;
  baseline: string;
  field?: string;
  value?: number;
  settings?: HarnessSettings;
  done: number;
  total: number;
  probe?: {
    field: string;
    candidates: [number, number][];
    unit: string;
  };
};
type EventData = Evidence & {
  check?: FollowUp;
  study?: number;
  title?: string;
  study_title?: string;
  objective?: Objective;
  notes?: string[];
  changes?: Record<string, [number, number]>;
  revision?: number;
  version?: string;
  trial?: number;
  baseline?: string;
  candidate?: string;
  model?: string;
  suite?: string;
  regressions?: (string | string[])[];
  scores?: Record<string, unknown>;
  settings?: HarnessSettings;
  goal?: string;
  failed?: boolean;
} & Partial<Usage>;
type Entry = {
  id: number;
  title: string;
  created: string;
  kind: string;
  data: EventData | Priority[];
};
export type EvolutionReport = {
  audit: Audit;
  discussion_offer: number | null;
  discussion_usage: {
    current: number;
    candidate: number;
    measured: number;
    affected: number;
    extra_turns: number;
    met: number;
    missed: number;
    unknown: number;
  } | null;
  checked: string;
  version: string;
  labels: Record<string, string>;
  mandate: { revision: number; created: string | null; goals: Priority[] };
  studies: Study[];
  plan: Objective[];
  suspended: Objective[];
  assessment: string[];
  evaluations: Pick<
    Watch["rows"][number],
    "job" | "done" | "total" | "result"
  >[];
  progress: Week[];
  followups: FollowUp[];
  effort: Record<string, Usage>;
  history: Entry[];
};
const tabs = [
  "Direction",
  "Progress",
  "Experiments",
  "History",
  "Mandate",
] as const;
const stamp = (date: string) => date.slice(0, 16).replace("T", " ") + " UTC";
const duration = (n: number | null) =>
  n == null ? "—" : n < 1 ? Math.round(n * 1000) + " ms" : n.toFixed(1) + " s";
const fraction = (n: number, total: number) =>
  total ? n + " / " + total : "—";
const version = (n: number) => (n ? "Revision " + n : "Default mandate");

function Mandate({
  view,
  save,
}: {
  view: EvolutionReport;
  save: (goals: Priority[]) => Promise<void>;
}) {
  const { mandate, labels } = view;
  const [draft, set] = useState<Priority[]>();
  const [busy, wait] = useState(false);
  const [message, notify] = useState("");
  const goals = draft ?? mandate.goals;
  function edit(next: Priority[]) {
    set(next);
    notify("");
  }
  function move(index: number, to: number) {
    const next = [...goals];
    next.splice(to, 0, ...next.splice(index, 1));
    edit(next);
  }
  return (
    <section>
      <h3>Standing priorities</h3>
      <p>
        Move the most important goals to the top. Pausing a priority suspends
        its objectives in the plan. If scheduled benchmarks are enabled, active
        objectives move related operations ahead in the queue. All checks,
        scoring rules, budgets and rollout permissions stay in effect.
      </p>
      <small>
        {version(mandate.revision)}{" "}
        {mandate.created && " · " + stamp(mandate.created)}
      </small>
      {goals.map((g, i) => (
        <div className="evPriority" key={g.id}>
          <span>{i + 1}</span>
          <label>
            <input
              type="checkbox"
              checked={g.enabled}
              disabled={busy}
              onChange={() =>
                edit(
                  goals.map((row) =>
                    row === g ? { ...g, enabled: !g.enabled } : row,
                  ),
                )
              }
            />
            {labels[g.id]}
          </label>
          {!g.enabled && <small>Paused</small>}
          <button
            aria-label={"Move " + labels[g.id] + " up"}
            disabled={busy || !i}
            onClick={() => move(i, i - 1)}
          >
            <ArrowUp />
          </button>
          <button
            aria-label={"Move " + labels[g.id] + " down"}
            disabled={busy || i === goals.length - 1}
            onClick={() => move(i, i + 1)}
          >
            <ArrowDown />
          </button>
        </div>
      ))}
      <div className="row">
        <button
          className="primary"
          disabled={
            busy ||
            !goals.some((g) => g.enabled) ||
            JSON.stringify(goals) === JSON.stringify(mandate.goals)
          }
          onClick={async () => {
            wait(true);
            try {
              await save(goals);
              set(undefined);
              notify("Mandate saved.");
            } catch (e) {
              notify((e as Error).message);
            } finally {
              wait(false);
            }
          }}
        >
          Save mandate
        </button>
        <button
          disabled={busy || !draft}
          onClick={() => {
            set(undefined);
            notify("");
          }}
        >
          Discard edits
        </button>
        <small role="status">
          {goals.some((g) => g.enabled)
            ? message
            : "Keep at least one priority active."}
        </small>
      </div>
    </section>
  );
}

function Comparison({ check }: { check: FollowUp }) {
  const scan = check.job === "scan";
  const unit = scan ? "exchange" : "request";
  function per(value: number | null, sample: Sample) {
    const count = scan ? sample.units : sample.requests - sample.failed;
    return value == null || !count ? null : value / count;
  }
  const rows: [string, (s: Sample) => string | number][] = [
    ["Requests", (s) => s.requests],
    ["Failed or interrupted", (s) => s.failed],
    ["Goals met", (s) => s.met],
    ["Missed goals", (s) => s.missed],
    ["Unrated", (s) => s.unknown],
    ["Step edits and reopenings", (s) => s.corrections],
    ["Reported recurrences", (s) => s.recurred],
  ];
  if (check.live.audited || check.baseline.audited)
    rows.push([
      "Model flags / audited",
      (s) => fraction(s.audit_flags ?? 0, s.audited ?? 0),
    ]);
  if (scan)
    rows.push(
      ["Completed exchanges", (s) => s.units],
      [
        "Exchanges per request",
        (s) => (s.requests ? (s.units / s.requests).toFixed(1) : "—"),
      ],
    );
  rows.push(
    ["Time per " + unit, (s) => duration(per(s.seconds, s))],
    ["Tokens per " + unit, (s) => per(s.tokens, s)?.toFixed(1) ?? "—"],
    ["Total tokens", (s) => s.tokens?.toLocaleString() ?? "—"],
  );
  return (
    <>
      <p>{check.action}</p>
      {check.watches?.map((watch) => (
        <p key={watch.study}>
          <strong>
            Study #{watch.study} · {issues[watch.issue][0]}
          </strong>
          {" · "}
          {watch.examples.length
            ? "Corroborated again on " +
              watch.examples.map((id) => "#" + id).join(", ")
            : check.live.audited
              ? "No corroborated repeat in the audited sample."
              : "No live audits yet."}
        </p>
      ))}
      {check.live.flagged.length > 0 && (
        <small>
          Recent flagged requests ·{" "}
          {check.live.flagged.map((id) => "#" + id).join(", ")}
        </small>
      )}
      <small>
        Started {stamp(check.created)} · {check.phase} · Status since{" "}
        {stamp(check.updated)}
      </small>
      <table aria-label="Live comparison">
        <thead>
          <tr>
            <th>Measure</th>
            <th>Before</th>
            <th>After</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([name, read]) => (
            <tr key={name}>
              <th>{name}</th>
              <td>{read(check.baseline)}</td>
              <td>{read(check.live)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <small>
        Time and tokens include failed attempts and are divided by completed{" "}
        {unit}s. A dash means data is missing. Linked decisions can reflect
        other changes in the work.
      </small>
    </>
  );
}

function LiveChanges({
  checks,
  overview,
}: {
  checks: FollowUp[];
  overview: () => void;
}) {
  if (!checks.length) return null;
  return (
    <section>
      <h3>Live changes · 30 days</h3>
      <p>
        Compare each operation with earlier requests under the previous
        settings. Batch trials use the scans that qualified for the trial.
        History trials count only requests where extra turns fit. Workloads can
        differ.
      </p>
      {checks.map((check) => (
        <details key={check.key}>
          <summary className="evChange">
            <span className={check.status === "Review" ? "attention" : ""}>
              {check.status}
            </span>
            <span>{check.title}</span>
            <time>{stamp(check.created)}</time>
          </summary>
          <Comparison check={check} />
          <button className="link" onClick={overview}>
            Open Overview <ArrowUpRight />
          </button>
        </details>
      ))}
    </section>
  );
}

function BriefChanges({
  checks,
  start,
  open,
}: {
  checks: FollowUp[];
  start: string;
  open: () => void;
}) {
  const review = checks.filter((c) => c.status === "Review");
  const recent = checks.filter((c) => c.updated >= start);
  const reverted = recent.filter((c) => c.status === "Reverted");
  const gains = recent.filter((c) =>
    ["Fewer requests", "Higher goal rate", "Consider adoption"].includes(
      c.status,
    ),
  );
  const first = review[0] ?? reverted[0] ?? gains[0];
  if (!first) return null;
  return (
    <>
      <small>
        Live changes · For review {review.length} · Reverted this week{" "}
        {reverted.length} · Gains observed this week {gains.length}
      </small>
      <p>
        <strong>{first.title}</strong> · {first.action}
      </p>
      <button className="link" onClick={open}>
        Review live changes <ArrowUpRight />
      </button>
    </>
  );
}

function Progress({
  view,
  overview,
}: {
  view: EvolutionReport;
  overview: () => void;
}) {
  const rows: [string, (w: Week) => string | number][] = [
    ["Live requests", (w) => w.attempts],
    ["Goals met / rated", (w) => fraction(w.met, w.met + w.missed)],
    [
      "Fixes worked / checked",
      (w) => fraction(w.worked, w.worked + w.recurred),
    ],
    ["Failed or interrupted", (w) => fraction(w.failed, w.attempts)],
    ["Human decisions", (w) => w.actions],
    ["Scan time per exchange", (w) => duration(w.seconds)],
  ];
  return (
    <>
      <LiveChanges checks={view.followups} overview={overview} />
      <section>
        <h3>Live outcomes</h3>
        <p>
          Four weeks by start date in UTC. The latest week includes today. A
          dash means there is no usable sample.
        </p>
        <table>
          <thead>
            <tr>
              <th>Week starting</th>
              {view.progress.map((w) => (
                <th key={w.start}>{w.start}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map(([name, read]) => (
              <tr key={name}>
                <th>{name}</th>
                {view.progress.map((w) => (
                  <td key={w.start}>{read(w)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        <small>
          Across versions and model settings. Unrated requests and inconclusive
          fixes stay out of success rates. Decision counts include ratings and
          reviews.
        </small>
      </section>
      <Effort view={view} />
    </>
  );
}

function Effort({ view }: { view: EvolutionReport }) {
  return (
    <section>
      <h3>Experiment spending · 30 days</h3>
      <p>
        Priorities in mandate order. Completed experiments are grouped by what
        they tested, including manual runs.
      </p>
      <table>
        <thead>
          <tr>
            <th>Priority</th>
            <th>Runs</th>
            <th>Requests</th>
            <th>Time</th>
            <th>Tokens</th>
          </tr>
        </thead>
        <tbody>
          {view.mandate.goals.map(({ id, enabled }) => {
            const u = view.effort[id];
            return (
              <tr key={id}>
                <th>
                  {view.labels[id]}
                  {!enabled && " · paused"}
                </th>
                <td>{u.runs}</td>
                <td>{u.requests}</td>
                <td>{u.runs ? duration(u.seconds) : "—"}</td>
                <td>
                  {u.runs ? (u.tokens?.toLocaleString() ?? "Unknown") : "—"}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <small>
        Excludes live traffic, partial runs and experiments completed before
        tracking began. Missing usage stays unknown.
      </small>
    </section>
  );
}

function Findings({ data }: { data: Evidence }) {
  const { before, after, hypothesis, reason } = data;
  function score(key: string, value: number | null) {
    if (value == null) return "—";
    if (key.endsWith("_case")) return value ? "Pass" : "Fail";
    return +value.toFixed(3);
  }
  function measure(key: string) {
    if (key === "control_case") return "Control case";
    if (data.issue && key === data.issue + "_case")
      return issues[data.issue][0];
    return label(key);
  }
  return (
    <>
      {data.reopens && <small>Follow-up to study #{data.reopens}</small>}
      {data.issue && (
        <small>
          The candidate must fix the failed case, pass the contrasting control
          and preserve the other scores. These synthetic checks cover one
          example of this defect type.
        </small>
      )}
      {hypothesis && <p>{hypothesis}</p>}
      {(
        [
          ["Synthetic measure", before, after],
          [
            "Held-out discussions",
            data.validation?.before,
            data.validation?.after,
          ],
        ] as const
      ).map(
        ([heading, left, right]) =>
          left &&
          right && (
            <table key={heading}>
              <thead>
                <tr>
                  <th>{heading}</th>
                  <th>Baseline</th>
                  <th>Candidate</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(left).map(([key, n]) => (
                  <tr key={key}>
                    <th>{measure(key)}</th>
                    <td>{score(key, n)}</td>
                    <td>{score(key, right[key])}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ),
      )}
      {reason && <p>{reason}</p>}
    </>
  );
}

function HistoryTrial({
  view,
  decide,
  refresh,
  activate,
}: {
  view: EvolutionReport;
  decide: (study: number, enable: boolean) => Promise<void>;
  refresh: () => Promise<void>;
  activate: Props["activate"];
}) {
  const [busy, wait] = useState(false);
  const [error, warn] = useState("");
  const offer = view.discussion_offer;
  const trials = view.followups.filter((c) => c.study);
  const current = trials.find((c) => c.phase === "trial") ?? trials[0];
  async function run(action: () => Promise<void>) {
    wait(true);
    warn("");
    try {
      await action();
    } catch (e) {
      warn((e as Error).message);
    } finally {
      wait(false);
    }
  }
  if (!offer && !current) return null;
  return (
    <section>
      <div className="evHeading">
        <h3>Discussion history trial</h3>
        {current?.phase === "trial" && (
          <button
            disabled={busy}
            onClick={() => void run(() => decide(current.study!, false))}
          >
            Stop trial
          </button>
        )}
      </div>
      {error && <p role="alert">{error}</p>}
      {offer && (
        <>
          <p>
            Study #{offer} passed validation. For this project, allow up to 12
            earlier turns instead of 8 in discussions you send. Your provider
            may receive more conversation text and charge for more tokens.
          </p>
          <p>
            Stops after 10 longer requests or 30 days, or sooner for a missed
            goal, correction, failure or excessive time or token use. The saved
            setting stays at eight.
          </p>
          {view.discussion_usage && view.discussion_usage.affected < 3 && (
            <p>
              Fewer than three earlier requests qualify. Starting now leaves too
              little evidence to recommend adoption.
            </p>
          )}
          <button
            disabled={busy}
            onClick={() => void run(() => decide(offer, true))}
          >
            Start 12-turn trial
          </button>
        </>
      )}
      {current && (
        <>
          <p>
            <strong>
              Study #{current.study} · {current.status}
            </strong>{" "}
            · {current.live.requests} of 10 longer requests
          </p>
          <p>{current.action}</p>
          {current.phase === "trial" && (
            <small>
              Up to 12 earlier turns per discussion request. Stops after 10
              longer requests or on {stamp(current.expires!)}, whichever comes
              first.
            </small>
          )}
          <details>
            <summary>Compare affected requests</summary>
            <Comparison check={current} />
          </details>
          <details>
            <summary>Rate affected requests</summary>
            <p>
              Use request numbers in Overview to review the evidence. A missed
              goal at 12 turns stops the trial.
            </p>
            {current.ratings?.map((r) => (
              <label className="evCount" key={r.id}>
                Request #{r.id} · Limit of {r.turns} turns
                <select
                  disabled={busy}
                  value={r.verdict}
                  onChange={(e) => {
                    const value = e.target.value;
                    void run(async () => {
                      await call("rate_execution", r.id, value);
                      await refresh();
                    });
                  }}
                >
                  <option value="unknown">Unknown</option>
                  <option value="met">Goal met</option>
                  <option value="missed">Missed goal</option>
                </select>
              </label>
            ))}
          </details>
          {current.suggested && (
            <DiscoveryHarness
              update={activate}
              suggestion={{
                version: view.version,
                settings: current.suggested,
              }}
            />
          )}
        </>
      )}
    </section>
  );
}

function Studies({
  view,
  info,
  settings,
  activate,
}: Pick<Props, "settings" | "info" | "activate"> & { view: EvolutionReport }) {
  const policy = info.config.schedule?.experiments ?? "off";
  const status = info.schedule_status;
  const usage = view.discussion_usage;
  return (
    <section>
      <div className="evHeading">
        <h3>Self-Improvement</h3>
        <button onClick={settings}>Experiment settings</button>
      </div>
      <p>
        <strong>
          {
            {
              off: "Local checks only",
              compare: "Model comparisons",
              trial: "Model comparisons and delegated batch trials",
            }[policy]
          }
        </strong>
        {policy !== "off" && status && (
          <> · {status.remaining} automatic requests left today</>
        )}
      </p>
      {policy !== "off" && status?.paused && (
        <p role="alert">{status.paused} Resume in Overview.</p>
      )}
      <small>
        Local checks measure what fits in a request. Model comparisons test one
        change on synthetic cases. Only delegated batch trials can affect
        scheduled scans automatically.
      </small>
      {usage && (
        <article>
          <h4>
            Discussion history · {usage.current} → {usage.candidate} turns
          </h4>
          <p>
            {usage.measured ? (
              <>
                <strong>
                  {usage.affected} of {usage.measured}{" "}
                  {usage.measured === 1 ? "request" : "requests"}
                </strong>{" "}
                could have included more history ({usage.extra_turns} extra{" "}
                {usage.extra_turns === 1 ? "turn" : "turns"} in total).
              </>
            ) : (
              "No comparable discussion requests measured yet."
            )}
            {usage.unknown > 0 && <> Missing measurements · {usage.unknown}.</>}
          </p>
          {usage.affected > 0 && (
            <p>
              Goal ratings for those requests · {usage.met} met · {usage.missed}{" "}
              missed · {usage.affected - usage.met - usage.missed} unrated
            </p>
          )}
          <small>
            Up to 20 completed requests in 30 days with the current
            configuration.{" "}
            {usage.affected
              ? "More context fits. Its effect on answers is unknown."
              : "Automatic history tests wait until more context would fit."}
          </small>
        </article>
      )}
      {!view.studies.length && (
        <p>
          No current objectives need an experiment. Obo checks again every five
          minutes.
        </p>
      )}
      {view.studies.map((s) => (
        <article key={s.id}>
          <small>
            Study #{s.id} · {view.labels[s.goal]} · {label(s.state)}
            {s.done > 0 && (
              <>
                {" "}
                · {s.done}/{s.total} requests
              </>
            )}
          </small>
          <h4>{s.title}</h4>
          <p>{s.evidence}</p>
          {s.probe && (
            <div className="evSamples">
              {s.probe.candidates.map(([limit, value]) => (
                <span key={limit}>
                  {label(s.probe!.field)} {limit} ·{" "}
                  <strong>
                    {value} {s.probe!.unit}
                  </strong>
                </span>
              ))}
            </div>
          )}
          {s.field && (
            <p>
              Proposed {label(s.field).toLowerCase()} · {s.value}
            </p>
          )}
          {s.validation && (
            <small>
              Held-out discussions · Five project policies, each tested twice
              per setting. Support requires a gain, ten correct answers and time
              and token use within limits.
            </small>
          )}
          <Findings data={s} />
          {s.state === "supported" &&
            s.settings &&
            s.field !== "scan_batch" &&
            !view.followups.some((c) => c.study === s.id) && (
              <DiscoveryHarness
                update={activate}
                suggestion={{ version: s.baseline, settings: s.settings }}
              />
            )}
        </article>
      ))}
    </section>
  );
}

function Journal({
  view,
  experiments = false,
}: {
  view: EvolutionReport;
  experiments?: boolean;
}) {
  const [filter, choose] = useState("");
  const [limit, more] = useState(25);
  const rows = view.history.filter((e) =>
    experiments
      ? ["experiment", "rollout"].includes(e.kind)
      : !filter || filter === e.kind,
  );
  return (
    <section>
      <div className="evHeading">
        <h3>
          {experiments
            ? "Completed experiments and rollouts"
            : "Evolution history"}
        </h3>
        {!experiments && (
          <select
            aria-label="Filter history"
            value={filter}
            onChange={(e) => {
              choose(e.target.value);
              more(25);
            }}
          >
            <option value="">All events</option>
            {[
              "objective",
              "mandate",
              "experiment",
              "study",
              "rollout",
              "settings",
              "followup",
              "assessment",
            ].map((k) => (
              <option key={k} value={k}>
                {k === "followup"
                  ? "Live changes"
                  : k[0].toUpperCase() + k.slice(1)}
              </option>
            ))}
          </select>
        )}
      </div>
      <p>
        {experiments
          ? "Synthetic results measure performance on the test cases. Check live outcomes separately."
          : "Tracking starts with the first local check. Retired means the signal cleared or the configuration changed. It does not establish success."}
      </p>
      {!rows.length && <small>No matching events recorded yet.</small>}
      {rows.slice(0, limit).map((e) => {
        const d = Array.isArray(e.data) ? {} : e.data;
        return (
          <details key={e.id}>
            <summary>
              <time>{stamp(e.created)}</time>
              <span>{e.title}</span>
              {d.objective && " · " + d.objective.title}
              {d.requests != null && (
                <small>
                  {d.failed ? "Review results · " : ""}
                  {d.requests} requests
                </small>
              )}
            </summary>
            {Array.isArray(e.data) && (
              <>
                <strong>{version(e.id)}</strong>
                <ol>
                  {e.data.map((g) => (
                    <li key={g.id}>
                      {view.labels[g.id]}
                      {!g.enabled && " · paused"}
                    </li>
                  ))}
                </ol>
              </>
            )}
            {d.objective && (
              <>
                <strong>
                  {view.labels[d.objective.goal]} · {d.objective.status}
                </strong>
                <p>{d.objective.evidence}</p>
                <p>{d.objective.action}</p>
                <small>{d.objective.criteria}</small>
              </>
            )}
            {d.notes?.map((n) => (
              <p key={n}>{n}</p>
            ))}
            {d.study && (
              <small>
                Study #{d.study} · {d.title ?? d.study_title}
              </small>
            )}
            {d.check && <Comparison check={d.check} />}
            <Findings data={d} />
            {d.trial != null && <small>Trial #{d.trial}</small>}
            {d.goal && d.requests != null && (
              <p>
                {view.labels[d.goal]} · {d.model} ·{" "}
                {duration(d.seconds ?? null)} ·{" "}
                {d.tokens == null ? "Tokens unknown" : d.tokens + " tokens"}
              </p>
            )}
            {d.regressions && (
              <p>
                {d.regressions.length
                  ? "Regressions in " +
                    d.regressions
                      .map((r) => (Array.isArray(r) ? r.join(" / ") : r))
                      .join(", ")
                  : "No recorded regressions."}
              </p>
            )}
            {Object.entries(d.changes ?? {}).map(([key, pair]) => (
              <p key={key}>
                {label(key)} · {pair.join(" → ")}
              </p>
            ))}
            {Object.entries(d.settings ?? {}).map(([key, value]) => (
              <small key={key}>
                {label(key)} · {value}
              </small>
            ))}
            {Object.entries(d.scores ?? {}).map(([key, value]) => (
              <small key={key}>
                {label(key)} ·{" "}
                {typeof value === "number"
                  ? +value.toFixed(3)
                  : Array.isArray(value)
                    ? value.join(", ")
                    : "—"}
              </small>
            ))}
            {d.revision != null && <small>{version(d.revision)}</small>}
            {d.version && <small>Discovery {d.version.slice(0, 12)}</small>}
            {d.candidate && (
              <small>
                Version {d.baseline && d.baseline.slice(0, 12) + " → "}
                {d.candidate.slice(0, 12)}{" "}
                {d.suite && " · Suite " + d.suite.slice(0, 12)}
              </small>
            )}
          </details>
        );
      })}
      {rows.length > limit && (
        <button onClick={() => more(limit + 25)}>Show older events</button>
      )}
    </section>
  );
}

type Props = {
  conversation: (ref: string) => void;
  project: string;
  source: string;
  info: Info;
  local: LocalReport | null | undefined;
  activate: (info: Info) => void;
  overview: () => void;
  integrity: () => void;
  settings: () => void;
};
export function Evolution({
  conversation,
  project,
  source,
  local,
  info,
  activate,
  overview,
  integrity,
  settings,
}: Props) {
  const [tab, select] = useState<(typeof tabs)[number]>("Direction");
  const [view, show] = useState<EvolutionReport>();
  const [error, warn] = useState("");
  const sequence = useRef(0);
  async function refresh() {
    const id = ++sequence.current;
    try {
      const data = await call("evolution", project, source);
      if (id === sequence.current) {
        show(data);
        warn("");
      }
    } catch (e) {
      if (id === sequence.current) warn((e as Error).message);
    }
  }
  useEffect(() => {
    void refresh();
  }, [project, source, local, info]);
  const exceptions = view?.audit.results.filter((r) => r.review).length ?? 0;
  const lead = view?.plan[0];
  const week = view?.progress[0];
  const experiments =
    view?.history.filter(
      (e) => e.kind === "experiment" && week && e.created >= week.start,
    ) ?? [];
  const flagged = experiments.filter(
    (e) => !Array.isArray(e.data) && e.data.failed,
  ).length;
  const recent = view?.history.find((e) =>
    ["settings", "experiment", "rollout"].includes(e.kind),
  );
  return (
    <main className="overview evolution" aria-label="Evolution">
      <div className="overviewBody">
        <div className="evHeading">
          <h2>Evolution</h2>
          {view && <small>Discovery · Checked {stamp(view.checked)}</small>}
          <button onClick={refresh}>
            <RefreshCw />
            Check now
          </button>
        </div>
        <div className="evTabs">
          {tabs.map((t) => (
            <button key={t} aria-pressed={t === tab} onClick={() => select(t)}>
              {t}
            </button>
          ))}
        </div>
        {error && <p role="alert">{error}</p>}
        {!view && !error && <p>Checking Discovery…</p>}
        {view && (
          <>
            {tab === "Direction" && week && (
              <>
                <section className="evBrief">
                  <div className="row">
                    <Compass />
                    <h3>Weekly briefing</h3>
                  </div>
                  <p>
                    {lead ? (
                      <>
                        First priority with evidence ·{" "}
                        <strong>{view.labels[lead.goal]}</strong>. {lead.title}.
                      </>
                    ) : (
                      "No active objectives. Local checks will continue while Obo is open."
                    )}
                  </p>
                  <small>
                    {week.attempts} live requests ·{" "}
                    {week.met + week.missed
                      ? fraction(week.met, week.met + week.missed) +
                        " rated goals met"
                      : "No rated goals"}{" "}
                    · {week.actions} human decisions · {week.failed} failed or
                    interrupted requests
                  </small>
                  <small>
                    {experiments.length} completed experiments · {flagged} with
                    a regression, blocked trial or missed benchmark target
                  </small>
                  {(exceptions > 0 ||
                    (view.audit.enabled && view.audit.blocked)) && (
                    <button className="link" onClick={() => select("Progress")}>
                      {exceptions
                        ? `Review ${exceptions} audit exception${exceptions === 1 ? "" : "s"}`
                        : "Review blocked auditor"}
                      <ArrowUpRight />
                    </button>
                  )}
                  <BriefChanges
                    checks={view.followups}
                    start={week.start}
                    open={() => select("Progress")}
                  />
                  {recent && (
                    <small>
                      Latest change or experiment · {recent.title} ·{" "}
                      {stamp(recent.created)}
                    </small>
                  )}
                </section>
                <div className="evGrid">
                  <section>
                    <h3>Current objectives · {view.plan.length}</h3>
                    {!lead && (
                      <p>
                        {view.suspended.length
                          ? "All current objectives are suspended."
                          : "Obo looks for missed goals, repeat edits, context gaps, avoidable requests and slower scans."}
                      </p>
                    )}
                    {view.plan.map((item) => (
                      <article key={item.key}>
                        <small>
                          {item.status} · {view.labels[item.goal]}
                        </small>
                        <h4>{item.title}</h4>
                        <p>{item.evidence}</p>
                        <p>{item.action}</p>
                        <small>Success criteria · {item.criteria}</small>
                        {view.studies
                          .filter((s) => s.key === item.key)
                          .map((s) => (
                            <button
                              className="link"
                              key={s.id}
                              onClick={() => select("Experiments")}
                            >
                              Study #{s.id} · {label(s.state)} <ArrowUpRight />
                            </button>
                          ))}
                        {item.usage && (
                          <small>
                            Matching experiments in 30 days · {item.usage.runs}{" "}
                            runs · {item.usage.requests} requests ·{" "}
                            {duration(item.usage.seconds)} ·{" "}
                            {item.usage.tokens == null
                              ? "Tokens unknown"
                              : item.usage.tokens + " tokens"}
                          </small>
                        )}
                        {item.settings ? (
                          <DiscoveryHarness
                            update={activate}
                            suggestion={{
                              version: view.version,
                              settings: item.settings,
                            }}
                          />
                        ) : (
                          <button
                            className="link"
                            onClick={
                              item.key === "integrity" ? integrity : overview
                            }
                          >
                            {item.key === "integrity"
                              ? "Inspect integrity"
                              : "Open Overview"}{" "}
                            <ArrowUpRight />
                          </button>
                        )}
                      </article>
                    ))}
                    {view.suspended.length > 0 && (
                      <details>
                        <summary>Suspended · {view.suspended.length}</summary>
                        {view.suspended.map((i) => (
                          <p key={i.key}>
                            <strong>{i.title}</strong> · {i.evidence}
                            <small>
                              {view.mandate.goals.find((g) => g.id === i.goal)
                                ?.enabled
                                ? i.action
                                : "Priority paused in Mandate."}
                            </small>
                          </p>
                        ))}
                      </details>
                    )}
                  </section>
                  <div className="evSide">
                    <section>
                      <h3>Improvement review</h3>
                      {view.assessment.map((n) => (
                        <p key={n}>{n}</p>
                      ))}
                      <button
                        className="link"
                        onClick={() => select("Progress")}
                      >
                        Compare outcomes <ArrowUpRight />
                      </button>
                    </section>
                    <section>
                      <h3>Priorities · 30 days</h3>
                      <small>Experiment requests in mandate order</small>
                      {view.mandate.goals.map(({ id, enabled }) => (
                        <div className="evCount" key={id}>
                          <span>
                            {view.labels[id]}
                            {!enabled && " · paused"}
                          </span>
                          <strong>{view.effort[id].requests}</strong>
                        </div>
                      ))}
                      <button
                        className="link"
                        onClick={() => select("Mandate")}
                      >
                        Edit priorities <ArrowUpRight />
                      </button>
                    </section>
                  </div>
                </div>
              </>
            )}
            {tab === "Progress" && (
              <>
                <LiveAudits
                  audit={view.audit}
                  conversation={conversation}
                  settings={settings}
                  refresh={refresh}
                />
                <Progress view={view} overview={overview} />
              </>
            )}
            {tab === "Experiments" && (
              <>
                <HistoryTrial
                  view={view}
                  refresh={refresh}
                  activate={activate}
                  decide={async (study, enable) => {
                    ++sequence.current;
                    const data = await call(
                      "discussion_trial",
                      project,
                      source,
                      study,
                      enable,
                    );
                    ++sequence.current;
                    show(data);
                    warn("");
                  }}
                />
                <Studies
                  view={view}
                  info={info}
                  settings={settings}
                  activate={activate}
                />
                <section>
                  <h3>Current Discovery evaluations</h3>
                  <p>
                    {info.config.schedule?.evaluate
                      ? "Scheduled benchmarks enabled."
                      : "Scheduled benchmarks off. Existing results remain available."}
                  </p>
                  {view.evaluations.map((r) => (
                    <div key={r.job} className="evCount">
                      <strong>{r.job}</strong>
                      <span>
                        {r.result
                          ? r.result.regressions.length
                            ? "Regression · " + r.result.regressions.join(", ")
                            : r.result.misses.length
                              ? "Below target · " + r.result.misses.join(", ")
                              : "Full scores"
                          : r.done + " / " + r.total + " requests"}
                      </span>
                    </div>
                  ))}
                  <button className="link" onClick={overview}>
                    Review checks and batch trials <ArrowUpRight />
                  </button>
                </section>
                <Journal key="experiments" view={view} experiments />
              </>
            )}
            {tab === "History" && <Journal key="history" view={view} />}
            {tab === "Mandate" && (
              <Mandate
                view={view}
                save={async (goals) => {
                  ++sequence.current;
                  const data = await call(
                    "save_mandate",
                    project,
                    source,
                    view.mandate.revision,
                    goals,
                  );
                  ++sequence.current;
                  show(data);
                  warn("");
                }}
              />
            )}
          </>
        )}
      </div>
    </main>
  );
}
