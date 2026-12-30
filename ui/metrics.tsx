import { ChevronRight } from "lucide-react";
import type { ProjectMetrics } from "./api";
import { percent } from "./benchmarks";

function duration(seconds: number | null) {
  if (seconds === null) return "—";
  if (seconds < 0.1) return "<0.1s";
  if (seconds < 60) return seconds.toFixed(1) + "s";
  return Math.floor(seconds / 60) + "m " + Math.floor(seconds % 60) + "s";
}

export function Quality({ data }: { data: ProjectMetrics }) {
  const { quality: q, outcomes: o, discoveries: cards } = data;
  const total = Object.values(cards).reduce((a, b) => a + b, 0);
  const earlier = [
    ["Model", q.ratings],
    ["Manual", q.manual_ratings],
  ] as const;
  const tested = (o.worked ?? 0) + (o.recurred ?? 0);
  function rate(label: string, n: number, d: number) {
    if (!d) return null;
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
        {q.accepted + q.rejected + tested + q.resolutions > 0 ? (
          <dl>
            {rate("Edits accepted", q.accepted, q.accepted + q.rejected)}
            {rate("Fixes that worked", o.worked ?? 0, tested)}
            {rate("Issues that recurred", o.recurred ?? 0, tested)}
            {q.resolutions > 0 && (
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
            )}
          </dl>
        ) : (
          <p>No decisions or completed fix checks yet.</p>
        )}
        {o.untested || o.inconclusive ? (
          <p>
            {o.untested ?? 0} untested · {o.inconclusive ?? 0} inconclusive
          </p>
        ) : null}
        {total > 0 && (
          <details>
            <summary>How outcomes are counted</summary>
            <p>
              {cards.dismissed ?? 0} of {total} findings dismissed. Acceptance
              counts decided edits, including undone changes. Fix rates use
              applied edits with conclusive outcomes. Resolution time starts at
              the latest assessment.
            </p>
          </details>
        )}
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
