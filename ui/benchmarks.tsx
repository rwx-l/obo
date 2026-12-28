import { useState } from "react";
import { FlaskConical } from "lucide-react";
import {
  call,
  type SelectionResult,
  type BenchmarkPreview,
  type BenchmarkResult,
} from "./api";
import { Dialog, Fold } from "./common";
import { AnalysisProgress } from "./review";

export function percent(value: number | null) {
  return value === null
    ? "—"
    : value.toLocaleString(undefined, {
        style: "percent",
        maximumFractionDigits: 1,
      });
}

function Preview({
  preview,
  close,
  saved,
}: {
  preview: BenchmarkPreview;
  close: () => void;
  saved: (runs: BenchmarkResult[]) => void;
}) {
  const [verified, verify] = useState(false);
  const [busy, start] = useState(false);
  const [error, fail] = useState("");
  async function run() {
    if (!verified || busy) return;
    start(true);
    try {
      saved(await call("run_benchmark", preview.token));
      close();
    } catch (e) {
      fail((e as Error).message);
      start(false);
    }
  }
  if (busy)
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
    <Dialog title="Review benchmark" close={close}>
      <div className="pad scroll">
        {error && (
          <p role="alert" className="notice">
            {error} Preview again to retry.
          </p>
        )}
        <b>
          {preview.model} · {preview.endpoint}
        </b>
        <p className="notice">
          {preview.requests} manual requests may use quota or incur charges,
          outside your automatic limit. Only synthetic exchanges and built-in
          Obo context are sent. Expected labels stay local.
        </p>
        <p>
          Each exchange represents a separate session. Each pair with the same
          category should form one pattern. Check both negative cases too.
        </p>
        {preview.cases.map((c) => (
          <div className="benchmarkCase" key={c.id}>
            <strong>
              {c.id} · {c.expected ?? "No finding"}
            </strong>
            <p>{c.request}</p>
            <p>Reply · {c.reply}</p>
            <p>Follow-up · {c.follow_up}</p>
          </div>
        ))}
        <Fold title="Model instructions and request order">
          <p>
            Two identical full batches, one reversed batch, then the first and
            second halves separately. IDs restart at E1 for each request. The
            last request includes pattern titles and categories from the
            preceding half.
          </p>
          <pre>{preview.prompt}</pre>
          <pre>{JSON.stringify(preview.context, null, 2)}</pre>
        </Fold>
        <label>
          <input
            type="checkbox"
            checked={verified}
            onChange={(e) => verify(e.target.checked)}
          />{" "}
          I checked the expected groups and labels.
        </label>
      </div>
      <footer>
        <button onClick={close}>Back</button>
        <button
          className="primary"
          disabled={!verified || !!error}
          onClick={run}
        >
          Run {preview.requests} requests
        </button>
      </footer>
    </Dialog>
  );
}

type Run = BenchmarkResult;
const measures = [
  ["Precision", "precision", 90],
  ["Recall", "recall", 90],
  ["F1", "f1"],
  ["Repeatability", "repeatability", 95],
  ["Category accuracy", "classification"],
  ["Category stability", "stability"],
  ["Citation accuracy", "citations"],
  ["Duplicate patterns", "duplicates"],
  ["False merges", "false_merges"],
  ["Correct pairs found", "matching"],
  ["Reversed order agreement", "order"],
  ["Split batch agreement", "batch"],
  ["Split batch recall", "split_recall"],
] as const;

function Results({ runs }: { runs: Run[] }) {
  const [selected, select] = useState<number>();
  const latest = runs[0];
  const earlier = runs.slice(1);
  const baseline = earlier.find((r) => r.id === selected) ?? earlier[0];
  const { scores: s } = latest;
  const regressions =
    baseline?.scores.passed.filter((k) => !s.passed.includes(k)) ?? [];
  const label = (r: Run) =>
    `#${r.id} · ${r.created.slice(0, 16).replace("T", " ")} UTC · ${r.model} · Prompt ${r.prompt}`;
  return (
    <section className="benchmarkResults">
      <h3>Latest benchmark</h3>
      <p>{label(latest)}</p>
      <p>
        {s.matched} exact matches · {s.expected} expected groups · {s.predicted}{" "}
        predicted groups
      </p>
      {baseline && (
        <label>
          Compare against{" "}
          <select
            value={baseline.id}
            onChange={(e) => select(Number(e.target.value))}
          >
            {earlier.map((r) => (
              <option key={r.id} value={r.id}>
                {label(r)}
              </option>
            ))}
          </select>
        </label>
      )}
      <table>
        <thead>
          <tr>
            <th>Measure</th>
            <th>Latest</th>
            {baseline && <th>Baseline</th>}
            <th>Suggested target</th>
          </tr>
        </thead>
        <tbody>
          {measures.map(([name, key, target]) => (
            <tr key={key}>
              <td>{name}</td>
              <td
                className={
                  target && s[key] !== null && s[key] * 100 < target
                    ? "caution"
                    : ""
                }
              >
                {percent(s[key])}
              </td>
              {baseline && <td>{percent(baseline.scores[key])}</td>}
              <td>{target ? "≥ " + target + "%" : "—"}</td>
            </tr>
          ))}
          <tr>
            <td>Elapsed time</td>
            <td>{latest.seconds.toFixed(1)}s</td>
            {baseline && <td>{baseline.seconds.toFixed(1)}s</td>}
            <td>—</td>
          </tr>
          <tr>
            <td>Model requests</td>
            <td>{latest.requests}</td>
            {baseline && <td>{baseline.requests}</td>}
            <td>—</td>
          </tr>
          <tr>
            <td>Input / output tokens</td>
            {[latest, baseline].filter(Boolean).map((r) => (
              <td key={r.id}>
                {r.metered === r.requests
                  ? `${r.inputs.toLocaleString()} / ${r.outputs.toLocaleString()}`
                  : "—"}
              </td>
            ))}
            <td>—</td>
          </tr>
        </tbody>
      </table>
      {baseline && (
        <p>
          Regressions · {regressions.length} of {baseline.scores.passed.length}{" "}
          previously matched groups lost
          {regressions.length ? " · " + regressions.join(", ") : ""}
        </p>
      )}
      <Fold title="How scoring works">
        <p>
          An exact match requires the expected category and both citations, with
          no extras. Extra groups and singletons reduce precision. Missing
          groups reduce recall. F1 combines the two. Titles and recommendation
          wording are excluded.
        </p>
        <p>
          Category accuracy covers all exchanges including both negatives.
          Citation accuracy checks each citation against its expected category.
          Duplicate groups repeat the same category and citations. False merges
          count incorrect pairs among all predicted pairs.
        </p>
        <p>
          Repeatability, order agreement and batch agreement compare the
          original groups with each replay using intersection over union.
          Category stability compares the two identical runs per exchange. A
          dash means no denominator or missing data.
        </p>
      </Fold>
      {latest.details.map((groups, i) => (
        <Fold
          key={i}
          title={
            [
              "Original predictions",
              "Repeat predictions",
              "Reversed predictions",
              "Split predictions",
            ][i]
          }
        >
          {groups.length === 0 && <p>No findings</p>}
          {groups.map((g, n) => (
            <p key={n}>
              <strong>
                {g.cases.join(", ")} · {g.category}
              </strong>{" "}
              · {g.title}
            </p>
          ))}
        </Fold>
      ))}
    </section>
  );
}

function SelectionExperiment() {
  const [choice, choose] = useState("file-review possible_routes");
  const [data, edit] = useState("");
  const [error, fail] = useState("");
  const [result, show] = useState<SelectionResult>();
  const [busy, wait] = useState(false);
  function clear() {
    fail("");
    show(undefined);
  }
  async function run() {
    clear();
    wait(true);
    try {
      show(await call("selection_experiment", ...choice.split(" "), data));
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  return (
    <section className="benchmarkIntro">
      <Fold title="Instruction selection experiment">
        <p>
          Test whether skipping an optional section would help in certain
          contexts. This runs locally, stores no examples and cannot change live
          requests.
        </p>
        <label>
          Workflow and optional instruction
          <select
            disabled={busy}
            value={choice}
            onChange={(e) => {
              clear();
              choose(e.target.value);
              edit("");
            }}
          >
            <option value="file-review possible_routes">
              File review · Call routes
            </option>
            <option value="workflow-review possible_routes">
              Workflow review · Call routes
            </option>
            <option value="file-review inbox_step">
              File review · Saved step
            </option>
            <option value="skill-review inbox_step">
              Skill review · Saved step
            </option>
          </select>
        </label>
        <p>
          Use eligible requests tested both ways with the same model, settings,
          prompt version and scoring rule. Enter one row per pair. Use a context
          tag known before the request.
        </p>
        <p>
          Split · unique case ID · context tag · pass with section · pass
          without section. Use 1 for pass and 0 for fail.
        </p>
        <textarea
          aria-label="Paired instruction results"
          rows={5}
          value={data}
          maxLength={256000}
          placeholder={"train A1 short 1 0\ntest B1 long 0 1"}
          disabled={busy}
          onChange={(e) => {
            clear();
            edit(e.target.value);
          }}
        />
        <p>
          Minimum 20 training pairs and 10 held-out test pairs. Skip only when
          at least five training pairs for that tag show more wins than losses
          without the section. These minimums allow exploration, not a
          deployment decision.
        </p>
        <button onClick={run} disabled={busy}>
          Compare on held-out cases
        </button>
        {error && (
          <p role="alert" className="notice">
            {error}
          </p>
        )}
        {result && (
          <div role="status">
            <p>
              <strong>
                Passed with current rules · {result.baseline}/{result.tested}
              </strong>
              <br />
              Passed with learned selection · {result.candidate}/{result.tested}
            </p>
            <p>
              {result.training} training pairs · {result.skipped} skipped on
              test · {result.wins} wins · {result.losses} regressions ·{" "}
              {result.unseen} unseen contexts
            </p>
            <p>Skip for tags · {result.groups.join(", ") || "None"}</p>
          </div>
        )}
      </Fold>
    </section>
  );
}

export function Benchmarks({
  runs,
  saved,
}: {
  runs: Run[];
  saved: (runs: Run[]) => void;
}) {
  const [preview, show] = useState<BenchmarkPreview>();
  const [error, fail] = useState("");
  return (
    <>
      <section className="benchmarkIntro">
        <div className="row">
          <h3>
            <FlaskConical />
            Discovery benchmark
          </h3>
          <button
            className="primary"
            onClick={async () => {
              fail("");
              try {
                show(await call("preview_benchmark"));
              } catch (e) {
                fail((e as Error).message);
              }
            }}
          >
            Preview benchmark
          </button>
        </div>
        <p>
          12 synthetic exchanges · 5 paired improvements · 2 negative cases · 5
          requests
        </p>
        <p>
          Compare the same model input twice, then change the order and batch
          size. This small test checks grouping and classification. It cannot
          establish accuracy on your project or measure MiniLM savings.
        </p>
        {error && (
          <p role="alert" className="notice">
            {error}
          </p>
        )}
        {!runs.length && (
          <p>
            No completed benchmark yet. Review the expected answers before
            running your first baseline.
          </p>
        )}
      </section>
      <SelectionExperiment />
      {runs.length > 0 && <Results runs={runs} />}
      {preview && (
        <Preview
          preview={preview}
          saved={saved}
          close={() => {
            show(undefined);
            void call("discard");
          }}
        />
      )}
    </>
  );
}
