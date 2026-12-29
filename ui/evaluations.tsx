import { useCallback, useEffect, useRef, useState } from "react";
import { call, label, type Info, type HarnessSettings } from "./api";
import { DiscoveryHarness } from "./discoveryHarness";

export type LocalReport = {
  review: {
    checked: string;
    version: string;
    suggestions: {
      title: string;
      evidence: string;
      action: string;
      settings?: HarnessSettings;
    }[];
  };
  assets: number;
  variants: number;
  warnings: number;
  counts: Record<string, number>;
  created: string;
};
type Score = {
  scores: Record<string, number | null>;
  created: string;
  version: string;
  misses: string[];
  regressions: string[];
  requests: number;
  metered: number;
  inputs: number;
  outputs: number;
  seconds: number;
  false_positives: number;
  components: { settings: Record<string, number> };
};
type Row = {
  job: string;
  version: string;
  changes: string[];
  done: number;
  total: number;
  previous: Score | null;
  result: Score | null;
};
export type Watch = {
  rows: Row[];
  model: string;
  provider: string;
  suite: string;
};

export function useLocalChecks(info: Info, home: boolean) {
  const { project, source } = info.config;
  const ready = !!info.report && !info.needs_setup;
  const scope = JSON.stringify(info.config);
  const [last, save] = useState<{
    scope: string;
    report: LocalReport | null;
  }>();
  const pending = useRef<string | undefined>(undefined);
  const check = useCallback(async () => {
    if (
      !ready ||
      !project ||
      !source ||
      pending.current === scope ||
      document.querySelector('[role="dialog"]')
    )
      return;
    pending.current = scope;
    try {
      const report = await call("check_improvements", project, source);
      if (pending.current === scope) save({ scope, report });
    } catch {
      if (pending.current === scope) save({ scope, report: null });
    } finally {
      if (pending.current === scope) pending.current = undefined;
    }
  }, [scope, project, source, ready]);

  useEffect(() => {
    if (!ready) return;
    void check();
    const timer = window.setInterval(check, 300000);
    return () => {
      pending.current = undefined;
      window.clearInterval(timer);
    };
  }, [check, ready]);
  useEffect(() => {
    if (home) void check();
  }, [home, check]);
  return {
    report: ready && last?.scope === scope ? last.report : undefined,
    check,
  };
}

function metric(value: number | null | undefined) {
  return value == null ? "—" : Math.round(value * 1000) / 10 + "%";
}
function usage(s: Score) {
  return [
    s.seconds.toFixed(1) + " s",
    s.requests === s.metered
      ? s.inputs + s.outputs + " tokens"
      : "Tokens unknown",
  ].join(" · ");
}
function Operation({ row: r }: { row: Row }) {
  const { result, previous } = r;
  const attention =
    result && (result.misses.length || result.regressions.length);
  return (
    <details>
      <summary className={attention ? "attention" : ""}>
        {r.job[0].toUpperCase() + r.job.slice(1)} · {r.done}/{r.total} requests
        ·{" "}
        {result
          ? result.regressions.length
            ? "Regression"
            : attention
              ? "Review scores"
              : "Passed"
          : r.done
            ? "In progress"
            : "Queued"}
        {r.changes.length > 0 && " · Changed " + r.changes.join(", ")}
      </summary>
      <p>
        Version {r.version.slice(0, 8)}
        {result && " · " + new Date(result.created).toLocaleString()}
        {previous && " · Compared with " + previous.version.slice(0, 8)}
      </p>
      {result && (
        <>
          {!!result.regressions.length && (
            <strong className="attention">
              Declined · {result.regressions.map(label).join(", ")}
            </strong>
          )}
          <table>
            <thead>
              <tr>
                <th>Measure</th>
                <th>Previous</th>
                <th>Current</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(result.scores).map(([name, value]) => (
                <tr key={name}>
                  <td>{label(name)}</td>
                  <td>{metric(previous?.scores[name])}</td>
                  <td className={value !== 1 ? "attention" : ""}>
                    {metric(value)}
                  </td>
                </tr>
              ))}
              <tr>
                <td>False positives</td>
                <td>{previous?.false_positives ?? "—"}</td>
                <td>{result.false_positives}</td>
              </tr>
              <tr>
                <td>Usage</td>
                <td>{previous ? usage(previous) : "—"}</td>
                <td>{usage(result)}</td>
              </tr>
              {Object.entries(result.components.settings).map(
                ([key, value]) => (
                  <tr key={key}>
                    <td>{label(key)}</td>
                    <td>{previous?.components.settings[key] ?? "—"}</td>
                    <td>{value}</td>
                  </tr>
                ),
              )}
            </tbody>
          </table>
        </>
      )}
    </details>
  );
}

export function Evaluations({
  local,
  update,
  open,
  watch,
  status,
}: {
  local?: LocalReport | null;
  update: (data: Info) => void;
  open: () => void;
  watch: Watch | null;
  status: Info["schedule_status"];
}) {
  const counts = local?.counts ?? {};
  const attention =
    watch?.rows.filter(
      (r) =>
        r.result && (r.result.regressions.length || r.result.misses.length),
    ) ?? [];
  const remaining = watch?.rows.reduce((n, r) => n + r.total - r.done, 0) ?? 0;
  if (
    !watch &&
    !local?.review.suggestions.length &&
    local !== null &&
    !Object.keys(counts).length &&
    !local?.warnings
  )
    return null;
  return (
    <section>
      <div className="row">
        <h3>Harness checks</h3>
        <span className="spacer" />
        <button className="link" onClick={open}>
          Open integrity report
        </button>
      </div>
      {local === null ? (
        <p>Local checks unavailable. Open the report to retry.</p>
      ) : (
        local && (
          <small>
            {local.assets} assets · {local.variants} local variants ·{" "}
            {counts.Confirmed ?? 0} confirmed · {counts.Suspected ?? 0}{" "}
            suspected · {counts.Unknown ?? 0} unknown
            {local.warnings > 0 && " · " + local.warnings + " scan warnings"}
          </small>
        )
      )}
      {local && local.review.suggestions.length > 0 && (
        <details>
          <summary>
            Suggested improvements · {local.review.suggestions.length}
          </summary>
          {local.review.suggestions.map((item) => (
            <div key={item.title}>
              <p>
                <strong>{item.title}</strong>
              </p>
              <small>{item.evidence}</small>
              <p>{item.action}</p>
              {item.settings && (
                <DiscoveryHarness
                  update={update}
                  suggestion={{
                    version: local.review.version,
                    settings: item.settings,
                  }}
                />
              )}
            </div>
          ))}
        </details>
      )}
      {watch && (
        <>
          {!!attention.length && (
            <p className="attention">
              Check {attention.map((r) => r.job).join(", ")} before relying on
              these changes.
            </p>
          )}
          <details>
            <summary>
              Discovery evaluations ·{" "}
              {remaining ? remaining + " requests left" : "Complete"}
              {remaining && status?.paused
                ? " · Paused"
                : remaining && status?.remaining === 0
                  ? " · Daily limit reached"
                  : ""}
            </summary>
            <p>
              {watch.provider} · {watch.model} · Suite {watch.suite.slice(0, 8)}
            </p>
            <small>
              Repeated synthetic cases test grouping, decisions and discussion
              recall. A pass requires full scores on these cases. A dash means
              unavailable. Scores cannot establish accuracy on project history.
              No settings change automatically.
            </small>
            {watch.rows.map((r) => (
              <Operation key={r.job} row={r} />
            ))}
          </details>
        </>
      )}
    </section>
  );
}
