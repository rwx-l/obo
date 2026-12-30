import { call, type Info } from "./api";
import "./overview.css";
import { type Watch } from "./evaluations";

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
};
type Props = {
  info: Info;
  running: boolean;
  open: (id: string) => void;
  conversation: (id: string) => void;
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
export function RequestEvidence({
  expanded,
  view,
  open,
  conversation,
  running,
  update,
}: Pick<Props, "open" | "conversation" | "running"> & {
  expanded: boolean;
  view: Dashboard;
  update: (next: Dashboard) => void;
}) {
  const lookup = new Map(view.findings.map((c) => [c.id, c]));
  return (
    <>
      {(view.executions.length > 0 || view.decisions.length > 0) && (
        <section>
          <h3>Evidence</h3>
          {view.executions.length > 0 && (
            <details open={expanded}>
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
                          ? "· Earlier history trial · Study #"
                          : "· Earlier batch trial #") + r.release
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
                        {Object.entries(r.data.components).map(
                          ([name, hash]) => (
                            <tr key={name}>
                              <td>{name}</td>
                              <td>
                                <code>{hash}</code>
                              </td>
                            </tr>
                          ),
                        )}
                        {Object.entries(r.data.settings).map(
                          ([name, value]) => (
                            <tr key={name}>
                              <td>{name.replaceAll("_", " ")}</td>
                              <td>{value}</td>
                            </tr>
                          ),
                        )}
                      </tbody>
                    </table>
                  </details>
                </details>
              ))}
            </details>
          )}
          {view.decisions.length > 0 && (
            <details>
              <summary>
                Human decisions · Latest {view.decisions.length}
              </summary>
              <p>
                Request numbers link to the last operation involving the
                finding.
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
          )}
        </section>
      )}
    </>
  );
}
