import { useState } from "react";
import { SlidersHorizontal } from "lucide-react";
import {
  call,
  label,
  type Info,
  type HarnessUsage,
  type HarnessComparison,
  type HarnessPanel,
  type HarnessPreview,
  type HarnessSettings,
} from "./api";
import { Dialog, Fold } from "./common";
import { AnalysisProgress } from "./review";
import { percent } from "./benchmarks";
import "./discoveryHarness.css";

const short = (version: string) => version.slice(0, 10);
const limits = (values: HarnessSettings, panel: HarnessPanel) =>
  Object.entries(values)
    .map(([key, n]) => (panel.limits[key]?.[0] ?? key) + " · " + n)
    .join("\n");

function Resources({ data }: { data: HarnessUsage }) {
  const complete = data.metered === data.requests;
  return (
    <span>
      {data.requests} requests · {data.seconds.toFixed(2)} s total ·{" "}
      {(data.seconds / data.requests).toFixed(2)} s/request
      <br />
      {complete
        ? data.inputs.toLocaleString() +
          " input · " +
          data.outputs.toLocaleString() +
          " output tokens"
        : "Token totals unavailable (" +
          data.metered +
          "/" +
          data.requests +
          " metered)"}
    </span>
  );
}

function Results({
  run,
  panel,
}: {
  run: HarnessComparison;
  panel: HarnessPanel;
}) {
  const sides = [run.current, run.proposed];
  const names: Record<string, string> = {
    classification: "Decision accuracy",
    memory: "Review code recalled",
    order: "Reversed order agreement",
    batch: "Split batch agreement",
  };
  return (
    <section className="harnessScores">
      <h3>
        {run.provider} · {run.model} · {new Date(run.created).toLocaleString()}
      </h3>
      <p>
        {run.regressions.length
          ? "Review lower scores or extra false positives for " +
            run.regressions
              .map(([job, metric]) => job + " " + label(metric))
              .join(", ") +
            "."
          : "No measured quality regressions on these cases."}{" "}
        Check the individual answers and resource use before adoption. This
        small suite cannot establish general accuracy.
      </p>
      {run.limitations.map((note) => (
        <p key={note} className="notice">
          {note}
        </p>
      ))}
      <table>
        <thead>
          <tr>
            <th>Measure</th>
            <th>Current</th>
            <th>Proposed</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <th>Harness</th>
            {sides.map((s) => (
              <td key={s.version}>{short(s.version)}</td>
            ))}
          </tr>
          <tr>
            <th>All operations</th>
            {sides.map((s) => (
              <td key={s.version}>
                <Resources data={s} />
              </td>
            ))}
          </tr>
        </tbody>
        {Object.entries(run.current.operations).map(([job, base]) => {
          const candidate = run.proposed.operations[job];
          return (
            <tbody key={job}>
              <tr className="operation">
                <th colSpan={3}>{job}</th>
              </tr>
              {Object.entries(base.scores).map(([metric, value]) => (
                <tr key={metric}>
                  <th>{names[metric] ?? label(metric)}</th>
                  <td>{percent(value)}</td>
                  <td
                    className={
                      run.regressions.some(
                        ([j, m]) => job === j && metric === m,
                      )
                        ? "worse"
                        : ""
                    }
                  >
                    {percent(candidate.scores[metric])}
                  </td>
                </tr>
              ))}
              <tr>
                <th>False positives</th>
                <td>{base.false_positives}</td>
                <td>{candidate.false_positives}</td>
              </tr>
              <tr>
                <th>Usage</th>
                <td>
                  <Resources data={base} />
                </td>
                <td>
                  <Resources data={candidate} />
                </td>
              </tr>
            </tbody>
          );
        })}
      </table>
      <Fold title="Settings and prompt versions">
        {sides.map((side, i) => (
          <div key={side.version}>
            <b>{i ? "Proposed" : "Current"}</b>
            <pre>
              {limits(side.settings, panel)}
              {"\n"}
              {Object.entries(side.prompts)
                .map(([k, v]) => k + " · " + short(v))
                .join("\n")}
            </pre>
          </div>
        ))}
        <small>Suite {short(run.suite)}</small>
      </Fold>
      <Fold title="Review trial answers">
        {sides.map((s, i) => (
          <div key={s.version}>
            <b>{i ? "Proposed" : "Current"}</b>
            {Object.entries(s.operations).map(([job, data]) => (
              <Fold key={job} title={job}>
                <pre>{JSON.stringify(data.details, null, 2)}</pre>
              </Fold>
            ))}
          </div>
        ))}
        <small>
          Answer excerpts include up to 2,000 characters. Scan trials show the
          groups and cited examples.
        </small>
      </Fold>
    </section>
  );
}

function Evidence({ preview: p }: { preview: HarnessPreview }) {
  return (
    <>
      <p className="notice">
        {p.model} · {p.endpoint}
        <br />
        {p.requests} manual requests may incur charges or use quota outside the
        automatic limit. Only synthetic examples, built-in context and prompts
        are sent. Expected answers stay local.
      </p>
      {p.limitations.map((note) => (
        <p key={note} className="notice">
          {note}
        </p>
      ))}
      <Fold title="Scan cases and expected groups">
        <p>
          Run twice in order, once reversed and once split in half. Each
          configuration uses its own batch and earlier pattern limits. Score the
          first pass against expected groups and compare the remaining passes
          for stability.
        </p>
        {p.cases.map((c) => (
          <div className="benchmarkCase" key={c.id}>
            <b>
              {c.id} · {c.expected ?? "No finding"}
            </b>
            <p>
              {c.request} · {c.reply} · {c.follow_up}
            </p>
          </div>
        ))}
      </Fold>
      <Fold title="Assessment, diagnosis and discussion cases">
        <p>
          Repeat each case twice, selecting the latest examples up to each
          operation’s limit. Assessment and diagnosis must cite every selected
          example. Discussion checks the opening decision and recall of the
          earlier review code. Review explanations manually.
        </p>
        {Object.entries(p.examples).map(([name, [examples, expected]]) => (
          <div key={name}>
            <b>
              {name} · {expected ?? "No finding"} ·{" "}
              {expected ? "CHANGE" : "KEEP"}
            </b>
            <ol>
              {examples.map((e, i) => (
                <li key={i}>{e.join(" · ")}</li>
              ))}
            </ol>
          </div>
        ))}
        <pre>{JSON.stringify(p.history, null, 2)}</pre>
        <p>{p.question}</p>
      </Fold>
      <Fold title="System prompts and built-in context">
        {Object.entries(p.prompts).map(([k, v]) => (
          <Fold key={k} title={k}>
            <pre>{v}</pre>
          </Fold>
        ))}
        <pre>{JSON.stringify(p.setup, null, 2)}</pre>
      </Fold>
    </>
  );
}

function Editor({
  panel,
  initial,
  close,
  adopted,
}: {
  panel: HarnessPanel;
  initial?: HarnessSettings;
  close: () => void;
  adopted: (info: Info) => void;
}) {
  const [draft, edit] = useState<HarnessSettings>(
    initial ?? panel.current.settings,
  );
  const [preview, show] = useState<HarnessPreview>();
  const [result, save] = useState<HarnessComparison>();
  const [verified, verify] = useState(false);
  const [busy, wait] = useState("");
  const [error, warn] = useState("");
  const [confirm, ask] = useState(false);
  const current = panel.current;
  const changed = Object.keys(panel.limits).filter(
    (k) => draft[k] !== current.settings[k],
  );
  const reset = () => {
    show(undefined);
    save(undefined);
    verify(false);
    ask(false);
    warn("");
  };
  async function act(action: "preview" | "compare" | "adopt") {
    wait(action);
    warn("");
    try {
      if (action === "preview")
        show(await call("preview_harness", current.version, draft));
      else if (preview && action === "compare")
        save(await call("compare_harness", preview.token));
      else if (preview) adopted(await call("adopt_harness", preview.adoption));
    } catch (e) {
      reset();
      warn((e as Error).message);
    } finally {
      wait("");
    }
  }
  if (busy === "compare" && preview)
    return (
      <AnalysisProgress
        benchmark
        multiple
        count={preview.requests}
        token={preview.token}
        subscription={preview.endpoint === "codex exec"}
      />
    );
  return (
    <Dialog
      className="harnessEditor"
      title={
        confirm
          ? "Adopt Discovery settings"
          : preview
            ? "Compare configurations"
            : "Discovery settings"
      }
      close={busy ? undefined : close}
    >
      <div
        className="pad scroll"
        key={
          confirm
            ? "confirm"
            : result
              ? "results"
              : preview
                ? "preview"
                : "settings"
        }
      >
        <strong>
          Active project · {short(current.version)}
          {preview ? " → " + short(preview.proposed.version) : ""}
        </strong>
        <p>
          These settings apply to the active project, including scheduled scans.
          Installed files, approvals and the daily request limit stay unchanged.
        </p>
        <table aria-label="Discovery settings">
          <thead>
            <tr>
              <th>Setting</th>
              <th>Current</th>
              <th>Proposed</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(panel.limits).map(([key, [name, min, max]]) =>
              preview && !changed.includes(key) ? null : (
                <tr key={key}>
                  <th>
                    {name}
                    {!preview && (
                      <small>
                        {min}–{max}
                      </small>
                    )}
                  </th>
                  <td>{current.settings[key]}</td>
                  <td>
                    {preview ? (
                      <b>{draft[key]}</b>
                    ) : (
                      <input
                        type="number"
                        aria-label={name}
                        value={Number.isNaN(draft[key]) ? "" : draft[key]}
                        min={min}
                        max={max}
                        onChange={(e) => {
                          edit({ ...draft, [key]: e.target.valueAsNumber });
                          warn("");
                        }}
                      />
                    )}
                  </td>
                </tr>
              ),
            )}
          </tbody>
        </table>
        {error && (
          <p role="alert" className="notice">
            {error}
          </p>
        )}
        {confirm ? (
          <p className="notice">
            {!result
              ? "This proposal has no new evaluation."
              : result.regressions.length
                ? "This proposal has measured regressions."
                : "Review complete."}{" "}
            Adoption takes effect immediately for future requests. Previous
            settings can be restored from version history.
          </p>
        ) : !preview ? (
          <>
            <p>
              Zero earlier patterns omits matching hints. Zero discussion turns
              starts each reply without earlier messages. Lower example limits
              restrict which recent exchanges are available for review.
            </p>
            <button onClick={() => edit(panel.defaults)}>
              Use installed defaults
            </button>
            <Fold title={"Version history · " + panel.versions.length}>
              {panel.versions.map((v, i) => (
                <div className="benchmarkCase" key={i}>
                  <b>
                    {new Date(v.created).toLocaleString()} · {short(v.version)}
                  </b>
                  <pre>
                    {limits(v.settings, panel)}
                    {"\n"}
                    {Object.entries(v.prompts)
                      .map(([job, id]) => job + " prompt · " + short(id))
                      .join("\n")}
                  </pre>
                  {i !== 0 && (
                    <button onClick={() => edit(v.settings)}>
                      Use these settings
                    </button>
                  )}
                </div>
              ))}
              <small>
                Last 20 observed versions. Restoring settings uses the currently
                loaded prompts and code.
              </small>
            </Fold>
            <Fold title={"Past comparisons · " + panel.history.length}>
              {panel.history.length === 0 && (
                <p>No comparisons saved for this history folder.</p>
              )}
              {panel.history.map((r, i) => (
                <Fold
                  key={i}
                  title={new Date(r.created).toLocaleString() + " · " + r.model}
                >
                  <Results run={r} panel={panel} />
                </Fold>
              ))}
            </Fold>
          </>
        ) : result ? (
          <Results run={result} panel={panel} />
        ) : preview.model ? (
          <>
            <Evidence preview={preview} />
            <label>
              <input
                type="checkbox"
                checked={verified}
                onChange={(e) => verify(e.target.checked)}
              />{" "}
              I checked the synthetic cases and expected answers.
            </label>
          </>
        ) : (
          <p>Connect a model in Settings to run an evaluation.</p>
        )}
      </div>
      <footer>
        {preview && (
          <button
            disabled={!!busy}
            onClick={() => (confirm ? ask(false) : reset())}
          >
            Back
          </button>
        )}
        {!preview ? (
          <button
            className="primary"
            disabled={!changed.length || !!busy}
            onClick={() => act("preview")}
          >
            Review changes
          </button>
        ) : confirm ? (
          <button
            className="primary"
            disabled={!!busy}
            onClick={() => act("adopt")}
          >
            Confirm adoption
          </button>
        ) : (
          <>
            <button disabled={!!busy} onClick={() => ask(true)}>
              {result ? "Adopt configuration" : "Adopt without evaluation…"}
            </button>
            {!result && preview.model && (
              <button
                className="primary"
                disabled={!verified || !!busy}
                onClick={() => act("compare")}
              >
                Run evaluation
              </button>
            )}
          </>
        )}
      </footer>
    </Dialog>
  );
}

export function DiscoveryHarness({
  update,
  suggestion,
}: {
  update: (info: Info) => void;
  suggestion?: { version: string; settings: HarnessSettings };
}) {
  const [panel, show] = useState<HarnessPanel>();
  const [error, warn] = useState("");
  const [saved, notify] = useState(false);
  async function open() {
    warn("");
    notify(false);
    try {
      const current = await call("discovery_harness");
      if (suggestion && current.current.version !== suggestion.version)
        throw Error("Discovery settings changed. Refresh Evolution.");
      show(current);
    } catch (e) {
      warn((e as Error).message);
    }
  }
  return (
    <div className="configTools">
      <button onClick={open}>
        <SlidersHorizontal />{" "}
        {suggestion ? "Review proposed settings" : "Settings and evaluation"}
      </button>
      {saved && <small role="status">Project settings adopted.</small>}
      {error && <small role="alert">{error}</small>}
      {panel && (
        <Editor
          initial={suggestion?.settings}
          panel={panel}
          close={() => show(undefined)}
          adopted={(info) => {
            update(info);
            show(undefined);
            notify(true);
          }}
        />
      )}
    </div>
  );
}
