import { useEffect, useRef, useState } from "react";
import {
  ArrowDown,
  ArrowUp,
  ArrowUpRight,
  Compass,
  RefreshCw,
} from "lucide-react";
import {
  call,
  label,
  type Info,
  type HarnessSettings,
  type WorkflowReport,
} from "./api";
import { Diff } from "./diff";
import { useWorkflow } from "./review";
import { DiscoveryHarness } from "./discoveryHarness";
import type { LocalReport, Watch } from "./evaluations";
import { LiveAudits, issues, type Audit } from "./liveAudits";
import { Dialog } from "./common";
import { CardHeading, Improvements, type WorkProps } from "./improvements";
import { RequestEvidence, type Dashboard } from "./overview";
import { Quality } from "./metrics";
import { Evaluations } from "./evaluations";
import { ScheduleStatus } from "./automatic";
import { Benchmarks } from "./benchmarks";
import type { ProjectMetrics } from "./api";
import "./evolution.css";

type Priority = { id: string; enabled: boolean };
type Investigation = {
  id: number;
  key: string;
  title: string;
  status: string;
  action: string;
  evidence: string;
  attempts: number[];
  requests?: number;
  ratings?: { id: number; verdict: string }[];
  tests: { missed?: boolean; unnecessary?: boolean };
  rechecks: Record<string, { positions?: number[]; unavailable?: boolean }>;
};
type ProblemReview = {
  problem: string;
  cause: string | null;
  fix: string | null;
  check: string;
};
type Objective = {
  review?: ProblemReview;
  review_pending?: boolean;
  review_deferred?: boolean;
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
type GuidanceEdit = { file: string; old: string; new: string };
type PracticeItem = {
  change: string | null;
  examples: [string, string, string][];
};
type PracticeSelection = {
  target: { id: number; weakness: string } | null;
  guards: { id: number }[];
};
export type PracticeCase = {
  id: number;
  job: string;
  study: number | null;
  created: string;
  state: string;
  defect: keyof typeof issues | null;
  weakness: string | null;
  reason: string | null;
  case: PracticeItem | null;
  control: PracticeItem | null;
  tries: number;
  results: {
    study: number;
    outcome: string;
    guard?: boolean;
    before: number | null;
    after: number | null;
  }[];
  done: number;
  total: number;
};
export type Adoption = {
  id: number;
  study: number | null;
  state: string;
  created: string;
  updated: string;
  title: string;
  job: string;
  changes: Record<string, [number, number]>;
  settings: { label: string; before: number; after: number }[];
  edit: GuidanceEdit | null;
  hypothesis: string | null;
  reason: string;
  active: boolean;
  operator?: boolean;
  live?: {
    requests: number;
    failed: number;
    met: number;
    missed: number;
    unknown: number;
    corrections: number;
  };
};
export type Offer = {
  study: number;
  title: string;
  job: string;
  hypothesis: string | null;
  settings: { label: string; before: number; after: number }[];
  edit: GuidanceEdit | null;
};
type Evidence = {
  issue?: keyof typeof issues | null;
  target?: string | null;
  practice?: PracticeSelection | null;
  reopens?: number | null;
  hypothesis?: string;
  guidance?: GuidanceEdit | null;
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
  investigation?: Investigation;
  review?: ProblemReview;
  evidence?: string;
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
  practice: { enabled: boolean; cases: PracticeCase[] };
  adoptions?: { enabled: boolean; items: Adoption[]; offers: Offer[] };
  investigations: Investigation[];
  investigation_sources: Record<string, string[]>;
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
const tabs = ["Direction", "Progress", "History"] as const;
export type Section = (typeof tabs)[number];
const stamp = (date: string) => date.slice(0, 16).replace("T", " ") + " UTC";
const duration = (n: number | null) =>
  n == null ? "—" : n < 1 ? Math.round(n * 1000) + " ms" : n.toFixed(1) + " s";
const fraction = (n: number, total: number) =>
  total ? n + " / " + total : "—";
const version = (n: number) => (n ? "Revision " + n : "Default priorities");

export function PriorityList({
  goals,
  labels,
  edit,
  busy = false,
}: {
  goals: Priority[];
  labels: Record<string, string>;
  edit: (next: Priority[]) => void;
  busy?: boolean;
}) {
  function move(index: number, to: number) {
    const next = [...goals];
    next.splice(to, 0, ...next.splice(index, 1));
    edit(next);
  }
  return (
    <>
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
    </>
  );
}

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
      <PriorityList goals={goals} labels={labels} edit={edit} busy={busy} />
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
              notify("Priorities saved.");
            } catch (e) {
              notify((e as Error).message);
            } finally {
              wait(false);
            }
          }}
        >
          Save priorities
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
  requests,
}: {
  checks: FollowUp[];
  requests: () => void;
}) {
  if (!checks.length) return null;
  return (
    <section>
      <h3>Live changes · 30 days</h3>
      <p>
        Compare each operation with earlier requests under the previous
        settings. Workloads can differ. Repeated problems also open an objective
        in Direction.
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
          <button className="link" onClick={requests}>
            Review requests <ArrowUpRight />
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
  const gains = recent.filter((c) =>
    ["Fewer requests", "Higher goal rate"].includes(c.status),
  );
  const first = review[0] ?? gains[0];
  if (!first) return null;
  return (
    <>
      <small>
        Live changes · For review {review.length} · Gains observed this week{" "}
        {gains.length}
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
  requests,
}: {
  view: EvolutionReport;
  requests: () => void;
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
  const active = view.progress.some(
    (w) => w.attempts || w.actions || w.worked || w.recurred,
  );
  return (
    <>
      <LiveChanges checks={view.followups} requests={requests} />
      <section>
        <h3>Live outcomes</h3>
        {!active ? (
          <p>No requests or decisions in the last four weeks.</p>
        ) : (
          <>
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
              Across versions and model settings. Unrated requests and
              inconclusive fixes stay out of success rates. Decision counts
              include ratings and reviews.
            </small>
          </>
        )}
      </section>
      <Effort view={view} />
    </>
  );
}

function Effort({ view }: { view: EvolutionReport }) {
  if (!Object.values(view.effort).some((u) => u.runs)) return null;
  return (
    <section>
      <h3>Experiment spending · 30 days</h3>
      <p>
        In priority order. Completed experiments are grouped by what they
        tested, including manual runs.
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

function InvestigationDetails({ item }: { item: Investigation }) {
  return (
    <>
      <p>{item.evidence}</p>
      {item.tests.missed != null && (
        <small>
          Synthetic correction · {item.tests.missed ? "Detected" : "Missed"}
          {item.tests.unnecessary != null && (
            <>
              {" "}
              · No-change control ·{" "}
              {item.tests.unnecessary ? "Passed" : "Failed"}
            </>
          )}
        </small>
      )}
      {Object.entries(item.rechecks).map(([id, result]) => (
        <small key={id}>
          Recheck #{id} ·{" "}
          {result.unavailable
            ? "Evidence unavailable"
            : result.positions?.length
              ? "Possible omission at " +
                result.positions.map((p) => "E" + p).join(", ")
              : "No finding"}
        </small>
      ))}
      <p>{item.action}</p>
      {item.requests != null && (
        <small>Investigation checks · {item.requests} model requests</small>
      )}
    </>
  );
}

function ProblemAdvice({ review }: { review: ProblemReview }) {
  return (
    <div className="evAdvice">
      <small>Model review · Unverified</small>
      <p>{review.problem}</p>
      {review.cause && (
        <p>
          <strong>Possible cause</strong> · {review.cause}
        </p>
      )}
      {review.fix && (
        <p>
          <strong>Suggested fix</strong> · {review.fix}
        </p>
      )}
      <p>
        <strong>How to check</strong> · {review.check}
      </p>
    </div>
  );
}

function Findings({ data }: { data: Evidence }) {
  const { before, after, hypothesis, reason } = data;
  function score(key: string, value: number | null) {
    if (value == null) return "—";
    if (key.endsWith("_case") || key === "practice_control")
      return value ? "Pass" : "Fail";
    return +value.toFixed(3);
  }
  function measure(key: string) {
    if (key === "control_case") return "Control case";
    if (key === "practice_case") return "Practice case";
    if (key === "practice_control") return "Practice control";
    if (key === "practice_guard") return "Retained practice cases";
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
      {data.target === "practice_case" && data.practice?.target && (
        <small>
          Practice case #{data.practice.target.id} ·{" "}
          {data.practice.target.weakness} The current version failed this case
          when Obo wrote it, so it is the measured target here.
        </small>
      )}
      {hypothesis && <p>{hypothesis}</p>}
      {(
        [
          ["Synthetic measure", before, after],
          [
            data.guidance ? "Held-out decisions" : "Held-out discussions",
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

const practiceStates: Record<string, string> = {
  writing: "Checking",
  admitted: "Open",
  mastered: "Regression guard",
  unreproduced: "Not reproduced",
  rejected: "Rejected",
  declined: "Declined",
  retired: "Retired",
};

export function Practice({
  view,
  retire,
}: {
  view: EvolutionReport;
  retire: (id: number) => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const cases = view.practice?.cases ?? [];
  if (!cases.length) return null;
  return (
    <section>
      <h3>Practice cases</h3>
      <small>
        Obo writes a synthetic case and control for each observed weakness. It
        keeps a pair only when a blind check agrees with its answers and the
        current version fails the case but passes the control. The next
        comparison must solve an open case. Regression guards must keep passing.
        Retired cases are no longer replayed, and their results stay in History.
      </small>
      {!view.practice.enabled && (
        <p>Practice cases are off. Existing cases are not replayed.</p>
      )}
      {cases.map((c) => (
        <article key={c.id}>
          <small>
            Practice case #{c.id} · {c.job} ·{" "}
            {practiceStates[c.state] ?? label(c.state)}
            {c.state === "writing" && (
              <>
                {" "}
                · {c.done}/{c.total} requests
              </>
            )}
            {c.study != null && <> · Study #{c.study}</>}
          </small>
          <h4>
            {c.weakness ??
              (c.defect ? issues[c.defect][0] : "Missed goals") +
                " · writing a case"}
          </h4>
          {c.reason && <p>{c.reason}</p>}
          {c.case && c.control && (
            <details>
              <summary>Case and control</summary>
              {(["case", "control"] as const).map((side) => (
                <div key={side}>
                  <strong>
                    {side === "case" ? "Case" : "Control"} · expects{" "}
                    {c[side]!.change ?? "no change"}
                  </strong>
                  <ol>
                    {c[side]!.examples.map(([request, reply, followUp], i) => (
                      <li key={i}>
                        {request} → {reply} → {followUp}
                      </li>
                    ))}
                  </ol>
                </div>
              ))}
            </details>
          )}
          {c.results.length > 0 && (
            <ul>
              {c.results.map((r, i) => (
                <li key={i}>
                  Study #{r.study} · {r.guard ? "guard" : "target"} ·{" "}
                  {label(r.outcome)} · current{" "}
                  {r.before == null ? "—" : r.before ? "pass" : "fail"},
                  candidate {r.after == null ? "—" : r.after ? "pass" : "fail"}
                </li>
              ))}
            </ul>
          )}
          {(c.state === "admitted" || c.state === "mastered") && (
            <button
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                try {
                  await retire(c.id);
                } finally {
                  setBusy(false);
                }
              }}
            >
              Retire
            </button>
          )}
        </article>
      ))}
    </section>
  );
}

const adoptionStates: Record<string, string> = {
  adopted: "Adopted",
  blocked: "Not adopted",
  restored: "Restored",
  kept: "Kept",
  reverted: "Reverted",
  replaced: "Configuration changed",
};

export function Adoptions({
  view,
  adopt,
  restore,
}: {
  view: EvolutionReport;
  adopt: (study: number) => Promise<void>;
  restore: (id: number) => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const [error, warn] = useState("");
  const items = view.adoptions?.items ?? [];
  const offers = view.adoptions?.offers ?? [];
  if (!items.length && !offers.length) return null;
  async function run(action: () => Promise<void>) {
    setBusy(true);
    warn("");
    try {
      await action();
    } catch (e) {
      warn((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <section>
      <h3>Adopted changes</h3>
      <small>
        Later studies start from each adopted change. Obo never restores one by
        itself. Live problems after an adoption open an objective, and a later
        study can test the earlier value.
      </small>
      {error && <p role="alert">{error}</p>}
      {offers.map((o) => (
        <article key={"offer-" + o.study}>
          <small>Supported · {o.job}</small>
          <h4>
            Study #{o.study} · {o.title}
          </h4>
          {o.hypothesis && <p>{o.hypothesis}</p>}
          {o.settings.map((c) => (
            <p key={c.label}>
              {c.label} · {c.before} → {c.after}
            </p>
          ))}
          {o.edit && (
            <p>
              Guidance {o.edit.new ? "edit" : "deletion"} · {o.edit.file}
            </p>
          )}
          <button
            disabled={busy}
            onClick={() => void run(() => adopt(o.study))}
          >
            Adopt
          </button>
        </article>
      ))}
      {items.map((a) => (
        <article key={a.id}>
          <small>
            {adoptionStates[a.state] ?? label(a.state)} · {a.job}
            {a.operator && " · by you"}
            {a.active && a.live && (
              <>
                {" "}
                · {a.live.requests} live{" "}
                {a.live.requests === 1 ? "request" : "requests"} since ·{" "}
                {a.live.met} met · {a.live.missed} missed · {a.live.failed}{" "}
                failed
              </>
            )}
          </small>
          <h4>{a.title}</h4>
          <p>{a.reason}</p>
          {a.settings.map((c) => (
            <p key={c.label}>
              {c.label} · {c.before} → {c.after}
            </p>
          ))}
          {a.edit && <ProposedEdit edit={a.edit} status="Adopted" />}
          {a.active && (
            <button
              disabled={busy}
              onClick={() => void run(() => restore(a.id))}
            >
              Restore earlier configuration
            </button>
          )}
        </article>
      ))}
    </section>
  );
}

function ProposedEdit({
  edit,
  status = "Proposed",
}: {
  edit: GuidanceEdit;
  status?: string;
}) {
  return (
    <div className="evEdit">
      <small>
        {status} {edit.new ? "edit" : "deletion"} · {edit.file}
      </small>
      <del>{edit.old}</del>
      {edit.new && <ins>{edit.new}</ins>}
    </div>
  );
}

function ApplyEdit({ study, file }: { study: number; file: string }) {
  const [preview, display] = useState<{
    token: string;
    diff: string;
    workflow: WorkflowReport | null;
  }>();
  const workflow = useWorkflow(
    "manual",
    preview?.token || "",
    preview?.workflow,
  );
  const [busy, wait] = useState(false);
  const [error, warn] = useState("");
  const [saved, done] = useState(false);
  async function open() {
    wait(true);
    warn("");
    try {
      display(await call("preview_study_guidance", study));
    } catch (e) {
      warn(e instanceof Error ? e.message : "Could not prepare the edit.");
    } finally {
      wait(false);
    }
  }
  async function save() {
    if (!preview || busy) return;
    wait(true);
    try {
      await call("save_configuration", preview.token, workflow.acknowledgment);
      display(undefined);
      done(true);
    } catch (e) {
      display(undefined);
      warn(e instanceof Error ? e.message : "Could not save the file.");
    } finally {
      wait(false);
    }
  }
  if (saved)
    return (
      <p>
        Saved to {file} in this checkout. Live discussions use it once Obo loads
        this copy. Development mode reloads on save. An installed app needs a
        rebuild and reinstall. Undo is in the Library until the file changes
        again.
      </p>
    );
  return (
    <>
      <div className="actions">
        <button disabled={busy} onClick={open}>
          Review edit
        </button>
      </div>
      {error && (
        <p className="notice" role="alert">
          {error}
        </p>
      )}
      {preview && (
        <Dialog
          title="Apply guidance edit"
          className="configEditor"
          close={busy ? undefined : () => display(undefined)}
        >
          <div className="pad scroll">
            <small>
              Writes the tested text to this checkout. Live requests keep the
              current guidance until Obo loads this copy.
            </small>
            {workflow.panel}
            <Diff text={preview.diff} left="Current" right="Edited" />
          </div>
          <footer>
            <span>Saves locally</span>
            <div className="actions">
              <button disabled={busy} onClick={() => display(undefined)}>
                Cancel
              </button>
              <button
                className="primary"
                disabled={busy || workflow.blocked}
                onClick={save}
              >
                Save
              </button>
            </div>
          </footer>
        </Dialog>
      )}
    </>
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
              adopt: "Model comparisons and automatic adoption",
            }[policy]
          }
        </strong>
        {policy !== "off" && status && (
          <> · {status.remaining} automatic requests left today</>
        )}
      </p>
      {policy !== "off" && status?.paused && (
        <p role="alert">{status.paused} Resume in Direction.</p>
      )}
      {policy !== "off" && (
        <small>
          Problem reviews use aggregate measurements and appear in Direction.
          Comparisons use synthetic cases.{" "}
          {policy === "adopt"
            ? "Obo adopts each supported change itself. Live problems afterwards open new objectives."
            : "Obo offers each supported change under Adopted changes. Nothing changes until you adopt it."}
        </small>
      )}
      {usage && (usage.measured > 0 || usage.unknown > 0) && (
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
              "No comparable requests."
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
      {!view.studies.length && <p>No experiments queued.</p>}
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
          {s.state === "ready" && s.done > 0 && (
            <small>
              Measuring the current guidance so the planner can see which cases
              fail.
            </small>
          )}
          {view.practice?.cases
            .filter((c) => c.study === s.id && c.state === "writing")
            .map((c) => (
              <small key={c.id}>
                Writing practice case #{c.id} · {c.done}/{c.total} requests. The
                planner waits until Obo has checked it.
              </small>
            ))}
          {s.field && (
            <p>
              Proposed {label(s.field).toLowerCase()} · {s.value}
            </p>
          )}
          {s.guidance && <ProposedEdit edit={s.guidance} />}
          {s.validation &&
            (s.guidance ? (
              <small>
                Held-out decisions · Four discussions with examples the planner
                never saw, each tested twice per version. Support requires a
                gain, eight correct answers, no new false positives and time and
                token use within limits.
              </small>
            ) : (
              <small>
                Held-out discussions · Five project policies, each tested twice
                per setting. Support requires a gain, ten correct answers and
                time and token use within limits.
              </small>
            ))}
          <Findings data={s} />
          {s.state === "supported" &&
            s.guidance &&
            !view.adoptions?.items.some((a) => a.study === s.id) && (
              <ApplyEdit study={s.id} file={s.guidance.file} />
            )}
          {s.state === "supported" &&
            !view.adoptions?.items.some((a) => a.study === s.id) &&
            s.settings &&
            !s.guidance &&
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
  if (experiments && !rows.length) return null;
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
              "problem",
              "investigation",
              "mandate",
              "experiment",
              "study",
              "rollout",
              "settings",
              "followup",
              "assessment",
            ].map((k) => (
              <option key={k} value={k}>
                {k === "investigation"
                  ? "Investigations"
                  : k === "problem"
                    ? "Problem reviews"
                    : k === "followup"
                      ? "Live changes"
                      : k === "mandate"
                        ? "Priorities"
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
                  {d.requests} {d.requests === 1 ? "request" : "requests"}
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
            {d.investigation && <InvestigationDetails item={d.investigation} />}
            {d.review && (
              <>
                <p>{d.evidence}</p>
                <ProblemAdvice review={d.review} />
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

type Props = WorkProps & {
  tab: Section;
  select: (tab: Section) => void;
  conversation: (ref: string) => void;
  project: string;
  source: string;
  info: Info;
  local: LocalReport | null | undefined;
  activate: (info: Info) => void;
  integrity: () => void;
  settings: () => void;
};
export function Evolution(props: Props) {
  const {
    conversation,
    project,
    source,
    local,
    info,
    activate,
    integrity,
    settings,
    tab,
    select,
    monitor,
    running,
    open,
  } = props;
  const panel = useRef<HTMLElement>(null);
  const [priorities, edit] = useState(false);
  const [study, experiment] = useState<number | "all">();
  useEffect(() => {
    if (panel.current) panel.current.scrollTop = 0;
  }, [study, tab]);
  const [dashboard, setDashboard] = useState<Dashboard>();
  const [metrics, setMetrics] = useState<ProjectMetrics>();
  const [showRequests, focusRequests] = useState(false);
  function requests() {
    focusRequests(true);
    select("History");
    experiment(undefined);
  }
  function update(next: Dashboard) {
    setDashboard(next);
    void refresh();
    void monitor.check();
  }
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
  useEffect(() => {
    let active = true;
    if (!view) return;
    if (tab === "History" || study)
      call("overview").then((d) => {
        if (active) setDashboard(d);
      });
    if (tab === "Progress" || study)
      call("metrics").then((d) => {
        if (active) setMetrics(d);
      });
    return () => {
      active = false;
    };
  }, [view, tab, study, monitor.snapshot]);
  const exceptions = view?.audit.results.filter((r) => r.review).length ?? 0;
  const lead = view?.plan[0];
  const week = view?.progress[0];
  const hasObjectives = !!lead || !!view?.suspended.length;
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
    <main
      ref={panel}
      className="overview scroll evolution"
      aria-label="Evolution"
    >
      <div className="overviewBody">
        <div className="evHeading">
          <h2>Evolution</h2>
          {view && <small>Checked {stamp(view.checked)}</small>}
          <button disabled={!view} onClick={() => edit(true)}>
            Edit priorities
          </button>
          <button
            onClick={() => {
              void refresh();
              void monitor.check();
            }}
          >
            <RefreshCw />
            Check now
          </button>
        </div>
        <div className="evTabs">
          {tabs.map((t) => (
            <button
              key={t}
              aria-pressed={t === tab}
              onClick={() => {
                focusRequests(false);
                experiment(undefined);
                select(t);
              }}
            >
              {t}
            </button>
          ))}
        </div>
        {error && <p role="alert">{error}</p>}
        {!view && !error && <p>Checking Discovery…</p>}
        {view && (
          <>
            {study && (
              <div className="evHeading">
                <button className="link" onClick={() => experiment(undefined)}>
                  ← Back to {tab}
                </button>
                <h3>Experiments</h3>
              </div>
            )}
            {!study && tab === "Direction" && week && (
              <>
                <section className="evBrief">
                  <CardHeading title="Weekly briefing" icon={<Compass />} />
                  {monitor.snapshot && (
                    <p>
                      <strong>Right now</strong> ·{" "}
                      {[
                        monitor.work.attention
                          ? monitor.work.attention +
                            (monitor.work.attention === 1
                              ? " decision needed"
                              : " decisions needed")
                          : "",
                        monitor.work.pending
                          ? monitor.work.pending + " awaiting verification"
                          : "",
                        monitor.work.resolved.length
                          ? monitor.work.resolved.length +
                            " resolved in this project"
                          : "",
                      ]
                        .filter(Boolean)
                        .join(" · ") || "No open findings in this project."}
                    </p>
                  )}
                  {lead ? (
                    <p>
                      Next objective · <strong>{lead.title}</strong>
                      <small>{view.labels[lead.goal]}</small>
                    </p>
                  ) : (
                    <p>
                      {view.suspended.length
                        ? "All current objectives are suspended."
                        : "No active objectives. Obo continues checking Discovery while open."}
                    </p>
                  )}
                  {week.worked + week.recurred > 0 && (
                    <small>
                      {fraction(week.worked, week.worked + week.recurred)}{" "}
                      tested fixes worked this week
                    </small>
                  )}
                  {(week.attempts > 0 || week.actions > 0) && (
                    <small>
                      {week.attempts} live{" "}
                      {week.attempts === 1 ? "request" : "requests"}
                      {week.met + week.missed > 0 &&
                        ` · ${fraction(week.met, week.met + week.missed)} rated goals met`}
                      {week.actions > 0 &&
                        ` · ${week.actions} human ${week.actions === 1 ? "decision" : "decisions"}`}
                      {week.failed > 0 && (
                        <strong className="attention">
                          {" "}
                          · {week.failed} failed or interrupted
                        </strong>
                      )}
                    </small>
                  )}
                  {experiments.length > 0 && (
                    <small>
                      {experiments.length} completed{" "}
                      {experiments.length === 1 ? "experiment" : "experiments"}
                      {flagged > 0 && (
                        <strong className="attention">
                          {" "}
                          · {flagged} with a regression or missed benchmark
                          target
                        </strong>
                      )}
                    </small>
                  )}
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
                {view.investigations.length > 0 && (
                  <section>
                    <CardHeading
                      title="Investigations"
                      count={view.investigations.length}
                    />
                    {view.investigations.map((item) => (
                      <article key={item.id}>
                        <small>Self-Improvement · {item.status}</small>
                        <h4>{item.title}</h4>
                        <InvestigationDetails item={item} />
                        {item.ratings && (
                          <details>
                            <summary>Check original scans</summary>
                            {item.ratings.map((r) => (
                              <div key={r.id}>
                                <label className="evCount">
                                  Scan #{r.id}
                                  <select
                                    aria-label={"Scan #" + r.id}
                                    disabled={running}
                                    value={r.verdict}
                                    onChange={async (event) => {
                                      try {
                                        update(
                                          await call(
                                            "rate_execution",
                                            r.id,
                                            event.target.value,
                                          ),
                                        );
                                      } catch (error) {
                                        warn((error as Error).message);
                                      }
                                    }}
                                  >
                                    <option value="unknown">Unknown</option>
                                    <option value="met">Goal met</option>
                                    <option value="missed">Missed goal</option>
                                  </select>
                                </label>
                                <div className="row refs">
                                  {view.investigation_sources[r.id]?.map(
                                    (ref, i) => (
                                      <button
                                        key={ref}
                                        className="link"
                                        onClick={() => conversation(ref)}
                                      >
                                        E{i + 1}
                                      </button>
                                    ),
                                  )}
                                </div>
                              </div>
                            ))}
                          </details>
                        )}
                        {item.attempts.map((id) =>
                          view.studies.some((s) => s.id === id) ? (
                            <button
                              key={id}
                              className="link"
                              onClick={() => experiment(id)}
                            >
                              Study #{id} <ArrowUpRight />
                            </button>
                          ) : (
                            <small key={id}>Study #{id} · See History</small>
                          ),
                        )}
                      </article>
                    ))}
                  </section>
                )}
                <Improvements {...props} history={false} refresh={refresh} />
                <div className={hasObjectives ? "evGrid" : undefined}>
                  {hasObjectives && (
                    <section>
                      {lead && (
                        <CardHeading
                          title="Current objectives"
                          count={view.plan.length}
                        />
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
                          {item.review && (
                            <ProblemAdvice review={item.review} />
                          )}
                          {item.review_pending && (
                            <small>
                              Model review queued · One request when the
                              schedule allows.
                            </small>
                          )}
                          {item.review_deferred && (
                            <small>
                              Evidence changed since the last review. See
                              Problem reviews in History.
                            </small>
                          )}
                          {view.studies
                            .filter((s) => s.key === item.key)
                            .map((s) => (
                              <button
                                className="link"
                                key={s.id}
                                onClick={() => experiment(s.id)}
                              >
                                Study #{s.id} · {label(s.state)}{" "}
                                <ArrowUpRight />
                              </button>
                            ))}
                          {item.usage && (
                            <small>
                              Matching experiments in 30 days ·{" "}
                              {item.usage.runs} runs · {item.usage.requests}{" "}
                              requests · {duration(item.usage.seconds)} ·{" "}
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
                                item.key === "integrity"
                                  ? integrity
                                  : item.key === "batch"
                                    ? () => experiment("all")
                                    : requests
                              }
                            >
                              {item.key === "integrity"
                                ? "Inspect integrity"
                                : item.key === "batch"
                                  ? "Review experiments"
                                  : "Review requests"}{" "}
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
                                  : "Priority paused."}
                              </small>
                            </p>
                          ))}
                        </details>
                      )}
                    </section>
                  )}
                  <section>
                    <CardHeading title="Improving Discovery" />
                    <button className="link" onClick={() => experiment("all")}>
                      Experiments <ArrowUpRight />
                    </button>
                    {view.assessment.map((n) => (
                      <p key={n}>{n}</p>
                    ))}
                    <button className="link" onClick={() => select("Progress")}>
                      Compare outcomes <ArrowUpRight />
                    </button>
                  </section>
                </div>
              </>
            )}
            {!study && tab === "Progress" && (
              <>
                {metrics && <Quality data={metrics} />}
                <button className="link" onClick={() => experiment("all")}>
                  Experiments <ArrowUpRight />
                </button>

                <LiveAudits
                  audit={view.audit}
                  conversation={conversation}
                  settings={settings}
                  refresh={refresh}
                />
                <Progress view={view} requests={requests} />
                {metrics && info.schedule_status && (
                  <ScheduleStatus
                    info={info}
                    running={running}
                    resume={props.resume}
                    last={metrics.last_run}
                  />
                )}
              </>
            )}
            {study && (
              <>
                {study !== "all" && (
                  <button onClick={() => experiment("all")}>
                    Show all experiments
                  </button>
                )}
                <Studies
                  view={
                    study === "all"
                      ? view
                      : {
                          ...view,
                          studies: view.studies.filter((s) => s.id === study),
                        }
                  }
                  info={info}
                  settings={settings}
                  activate={activate}
                />
                {study === "all" && (
                  <Adoptions
                    view={view}
                    adopt={async (key) => {
                      ++sequence.current;
                      const data = await call(
                        "adopt_study",
                        project,
                        source,
                        key,
                      );
                      ++sequence.current;
                      show(data);
                      warn("");
                    }}
                    restore={async (key) => {
                      ++sequence.current;
                      const data = await call(
                        "restore_adoption",
                        project,
                        source,
                        key,
                      );
                      ++sequence.current;
                      show(data);
                      warn("");
                    }}
                  />
                )}
                {study === "all" && (
                  <Practice
                    view={view}
                    retire={async (key) => {
                      ++sequence.current;
                      const data = await call(
                        "retire_practice",
                        project,
                        source,
                        key,
                      );
                      ++sequence.current;
                      show(data);
                      warn("");
                    }}
                  />
                )}
                {dashboard && (
                  <Evaluations
                    local={local}
                    update={activate}
                    open={integrity}
                    watch={dashboard.evaluations}
                    status={info.schedule_status}
                  />
                )}
                {metrics && (
                  <details>
                    <summary>Benchmarks</summary>
                    <Benchmarks
                      runs={metrics.benchmarks}
                      saved={(benchmarks) =>
                        setMetrics({ ...metrics, benchmarks })
                      }
                    />
                  </details>
                )}
                <Journal key="experiments" view={view} experiments />
              </>
            )}
            {!study && tab === "History" && (
              <>
                {showRequests && !dashboard && <p>Loading request history…</p>}
                {!showRequests && (
                  <Improvements {...props} history refresh={refresh} />
                )}
                {dashboard && (
                  <RequestEvidence
                    expanded={showRequests}
                    view={dashboard}
                    open={open}
                    conversation={conversation}
                    running={running}
                    update={update}
                  />
                )}
                {showRequests && (
                  <Improvements {...props} history refresh={refresh} />
                )}
                <Journal key="history" view={view} />
              </>
            )}
            {priorities && (
              <Dialog title="Edit priorities" close={() => edit(false)}>
                <div className="scroll pad">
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
                </div>
              </Dialog>
            )}
          </>
        )}
      </div>
    </main>
  );
}
