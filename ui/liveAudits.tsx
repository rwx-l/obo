import { useState } from "react";
import { call, label } from "./api";

export const issues = {
  missed: [
    "Missed finding",
    "Look for a reusable improvement that the result omitted.",
  ],
  inaccurate: [
    "Inaccurate result",
    "Check for a contradiction, wrong category or incorrect grouping.",
  ],
  unsupported: [
    "Unsupported claim",
    "Check whether the cited example establishes the claim or its cause.",
  ],
  unnecessary: [
    "Unnecessary recommendation",
    "Check whether the requirement was already met.",
  ],
  uncertain: [
    "Uncertain evidence",
    "Decide which requirement applies before acting.",
  ],
  consequential: [
    "Consequential advice",
    "Check the consequences and permissions before acting.",
  ],
  clear: ["No issue detected", "A second model review can miss mistakes."],
};

export type Audit = {
  enabled: boolean;
  checks: number;
  total: number;
  blocked: boolean;
  expected: string | null;
  actual: string | null;
  pending: number;
  results: {
    execution: number;
    created: string;
    operation: string;
    release: number | null;
    issue: keyof typeof issues;
    example: number | null;
    ref: string | null;
    human: string | null;
    corrections: number;
    recurred: number;
    corroborated: boolean;
    review: boolean;
    tokens: number | null;
    seconds: number;
  }[];
};

export function LiveAudits({
  audit,
  settings,
  conversation,
  refresh,
}: {
  audit: Audit;
  settings: () => void;
  conversation: (ref: string) => void;
  refresh: () => Promise<void>;
}) {
  const [busy, wait] = useState(false);
  const [error, warn] = useState("");
  const rows = [...audit.results].sort(
    (a, b) => Number(b.review) - Number(a.review),
  );
  const clear = rows.filter((r) => r.issue === "clear").length;
  async function rate(id: number, value: string) {
    wait(true);
    warn("");
    try {
      await call("rate_execution", id, value);
      await refresh();
    } catch (e) {
      warn((e as Error).message);
    } finally {
      wait(false);
    }
  }
  return (
    <section aria-label="Live audits">
      <div className="evHeading">
        <h3>Live audits</h3>
        <button onClick={settings}>Audit settings</button>
      </div>
      {!audit.enabled ? (
        <p>
          Live audits are off. Enable sampling to check new Discovery results.
        </p>
      ) : audit.blocked ? (
        <p role="alert">
          Audits blocked. On synthetic check {audit.checks} the reviewer
          returned {audit.actual} instead of {audit.expected}. Obo will test
          again next UTC month or after a configuration change.
        </p>
      ) : (
        <p>
          Reviewer checks passed this month · {audit.checks}/{audit.total} ·{" "}
          {audit.pending} samples queued
        </p>
      )}
      {!!rows.length && (
        <>
          <p>
            {rows.length} sampled requests · {clear} with no issue detected ·{" "}
            {rows.length - clear} flagged
          </p>
          <small>
            Latest 30 audits in 30 days for this configuration. The same model
            reviews each sample separately. Only your ratings count toward
            goals. Linked corrections and recurrences suggest where to
            investigate.
          </small>
          {!rows.some((r) => r.review) && (
            <p>No audit exceptions awaiting review.</p>
          )}
          {error && <p role="alert">{error}</p>}
          {rows.map((r) => (
            <details key={r.execution}>
              <summary className="evChange">
                {r.review && <strong>Review</strong>}#{r.execution} ·{" "}
                {label(r.operation)} · {issues[r.issue][0]}
                {r.release &&
                  (r.operation === "discussion"
                    ? " · History trial · Study #"
                    : " · Trial #") + r.release}
                <time>{r.created.slice(0, 16).replace("T", " ")} UTC</time>
              </summary>
              <p>{issues[r.issue][1]}</p>
              <small>
                {r.corrections} corrections · {r.recurred} recurrences ·{" "}
                {r.tokens == null
                  ? "Tokens unknown"
                  : r.tokens + " audit tokens"}{" "}
                · {r.seconds.toFixed(2)} s
              </small>
              {r.corroborated && !r.release && (
                <small>
                  Supporting evidence available for a quality study.
                </small>
              )}
              {r.ref && (
                <button className="link" onClick={() => conversation(r.ref!)}>
                  Open example {r.example}
                </button>
              )}
              <div className="row">
                <label htmlFor={"audit-" + r.execution}>
                  Your rating for request #{r.execution}
                </label>
                <select
                  id={"audit-" + r.execution}
                  value={r.human ?? "unknown"}
                  disabled={busy}
                  onChange={(e) => void rate(r.execution, e.target.value)}
                >
                  <option value="unknown">Unknown</option>
                  <option value="met">Goal met</option>
                  <option value="missed">Missed goal</option>
                </select>
              </div>
              {r.release && (
                <small>
                  {r.operation === "discussion"
                    ? "A missed goal stops an active history trial."
                    : "A missed goal can restore the original batch limit."}
                </small>
              )}
            </details>
          ))}
        </>
      )}
    </section>
  );
}
