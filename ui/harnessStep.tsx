import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { ChevronRight, ArrowLeft, Pencil, Undo2 } from "lucide-react";
import {
  call,
  type Behavior,
  type HarnessNode,
  type StepDetail,
  type StepChanges,
  type StepDiff,
  type Preview,
} from "./api";
import { Dialog } from "./common";
import { ModelPreview } from "./review";

const views = [
  "Execution",
  "Data",
  "State",
  "Concurrency",
  "Constraints",
  "Failures",
];
type Target = { node: HarnessNode; done: (undo: boolean) => void };

export function BehaviorOutline({
  behavior,
  declarations = {},
  expand,
}: {
  behavior: Behavior;
  declarations?: Record<string, string>;
  expand?: (index: number) => void;
}) {
  const [view, choose] = useState("All");
  const all = view === "All";
  const rows = behavior.rows
    .map((row, index) => ({ ...row, index }))
    .filter((row) => all || row.view === view);
  const rules = Object.entries(declarations).filter(
    ([label]) => all || label === view,
  );
  return (
    <section className="behavior" aria-label="Operation behavior">
      <div className="behaviorViews" role="group" aria-label="Behavior view">
        {["All", ...views].map((v) => (
          <button key={v} aria-pressed={view === v} onClick={() => choose(v)}>
            {v}
          </button>
        ))}
      </div>
      {rules.map(([label, value]) => (
        <div key={label} className="declared">
          <small>Declared · {label}</small>
          {value}
        </div>
      ))}
      {behavior.gap && <p className="notice">{behavior.gap}</p>}
      {behavior.rows.length > 0 && (
        <small>
          Partial outline · Indentation shows related work. Actual order,
          enforcement and side effects may vary.
        </small>
      )}
      {!rows.length && !behavior.gap && (
        <p>Unknown · No matching behavior was identified locally.</p>
      )}
      <div className="behaviorRows" key={view}>
        {rows.map((row) => (
          <details
            key={row.index}
            data-depth={all ? Math.min(4, row.depth) : 0}
          >
            <summary>
              <ChevronRight aria-hidden="true" />
              <span>{row.title}</span>
              <small>{row.evidence}</small>
            </summary>
            <div>
              <small>{row.view}</small>
              {row.detail}
              {row.expand && expand && (
                <button className="link" onClick={() => expand(row.index)}>
                  Explore operation <ChevronRight />
                </button>
              )}
            </div>
          </details>
        ))}
      </div>
    </section>
  );
}

export function StepBehavior({ node }: { node: HarnessNode }) {
  const [trail, setTrail] = useState<number[]>([]);
  const [data, set] = useState<StepDetail>();
  const [error, warn] = useState("");
  useEffect(() => {
    let live = true;
    set(undefined);
    warn("");
    call("harness_step", node.step, trail).then(
      (value) => {
        if (live) set(value);
      },
      (e) => {
        if (live) warn(e.message);
      },
    );
    return () => {
      live = false;
    };
  }, [node.step, trail]);
  return (
    <>
      {trail.length > 0 && (
        <button className="link" onClick={() => setTrail(trail.slice(0, -1))}>
          <ArrowLeft /> Back one level · Depth {trail.length}
        </button>
      )}
      {error ? (
        <p role="alert">{error}</p>
      ) : data ? (
        <>
          {!trail.length && Object.keys(data.settings).length > 0 && (
            <details className="behaviorLimits">
              <summary>
                <ChevronRight />
                Harness defaults
              </summary>
              <small>
                Obo enforces these ranges when saving changes. Project overrides
                can change the active values.
              </small>
              {Object.entries(data.settings).map(([key, value]) => {
                const [label, min, max] = data.limits[key];
                return (
                  <div key={key}>
                    {label} · <b>{value}</b>
                    <small>
                      Allowed range {min}–{max}
                    </small>
                  </div>
                );
              })}
            </details>
          )}
          <BehaviorOutline
            key={data.version}
            behavior={data.behavior}
            declarations={trail.length ? {} : node.declarations}
            expand={
              trail.length < 12 ? (i) => setTrail([...trail, i]) : undefined
            }
          />
        </>
      ) : (
        <small role="status">Reading behavior…</small>
      )}
      {trail.length === 12 && (
        <small>Return to a previous level to explore more.</small>
      )}
    </>
  );
}

export function StepTools({
  node,
  editable,
  done,
}: Target & { editable: boolean }) {
  const [data, set] = useState<StepDetail>();
  const [error, warn] = useState("");
  const [busy, wait] = useState(false);
  if (!editable) return null;
  async function inspect() {
    wait(true);
    warn("");
    try {
      set(await call("harness_step", node.step, []));
    } catch (e) {
      warn((e as Error).message);
    } finally {
      wait(false);
    }
  }
  return (
    <>
      <button className="link stepEdit" disabled={busy} onClick={inspect}>
        <Pencil />
        Edit step
      </button>
      {error && <small role="alert">{error}</small>}
      {data &&
        createPortal(
          <StepEditor
            node={node}
            data={data}
            done={done}
            close={() => set(undefined)}
          />,
          document.body,
        )}
    </>
  );
}

function StepEditor({
  node,
  data,
  done,
  close,
}: Target & { data: StepDetail; close: () => void }) {
  const [undo, revert] = useState(false);
  const [declarations, declare] = useState(node.declarations);
  const [note, describe] = useState(node.note ?? "");
  const [settings, configure] = useState(data.settings);
  const [goal, ask] = useState("");
  const [include, share] = useState(false);
  const [busy, wait] = useState(false);
  const [error, warn] = useState("");
  const [discard, confirm] = useState(false);
  const [preview, display] = useState<StepDiff>();
  const [request, review] = useState<Preview>();
  const [reason, explain] = useState("");
  const [assisted, assist] = useState(false);
  const [ack, acknowledge] = useState(false);

  const changes: StepChanges = {};
  const edits = Object.entries(declarations).filter(
    ([k, v]) => (node.declarations[k] ?? "") !== v,
  );
  if (edits.length) changes.declarations = Object.fromEntries(edits);
  if (note !== (node.note ?? "")) changes.note = note;
  const changed = Object.entries(settings).filter(
    ([key, value]) => data.settings[key] !== value,
  );
  if (changed.length) changes.settings = Object.fromEntries(changed);
  const dirty = !!Object.keys(changes).length;
  const args = [node.step, [], data.version];
  const cancel = () => (dirty || goal.trim() ? confirm(true) : close());
  async function run(job: () => Promise<void>) {
    wait(true);
    warn("");
    confirm(false);
    try {
      await job();
    } catch (e) {
      warn((e as Error).message);
    } finally {
      wait(false);
    }
  }
  async function compare(draft: StepChanges) {
    acknowledge(false);
    display(await call("preview_step", ...args, draft));
  }
  async function propose() {
    if (!request) return;
    await run(async () => {
      const result = await call("propose_step", request.token);
      explain(result.reason);
      const draft = result.changes;
      if (!Object.keys(draft).length) return;

      describe(draft.note ?? note);
      configure({ ...settings, ...draft.settings });
      assist(false);
      display(result.preview);
    });
  }
  const fields = data.writable && (
    <>
      <p>
        Descriptions document what happens. Only changes to defaults affect how
        the harness runs.
      </p>
      <label>
        Step description
        <textarea
          className="stepNote"
          maxLength={500}
          autoFocus
          value={note}
          onChange={(e) => describe(e.target.value)}
        />
      </label>
      <details>
        <summary>
          <ChevronRight />
          Behavior descriptions
        </summary>
        <small>
          Document any special rules or exceptions. They appear as declared
          behavior.
        </small>
        {views.map((view) => (
          <label key={view}>
            {view}
            <input
              type="text"
              maxLength={500}
              value={declarations[view] ?? ""}
              onChange={(e) =>
                declare({ ...declarations, [view]: e.target.value })
              }
            />
          </label>
        ))}
      </details>
      {Object.keys(settings).length > 0 && (
        <details open>
          <summary>
            <ChevronRight /> Harness defaults
          </summary>
          <small>
            These defaults apply across the harness. Project overrides take
            precedence.
          </small>
          <div className="stepSettings">
            {Object.entries(settings).map(([key, value]) => (
              <label key={key}>
                {data.limits[key][0]}
                <input
                  type="number"
                  min={data.limits[key][1]}
                  max={data.limits[key][2]}
                  value={Number.isNaN(value) ? "" : value}
                  onChange={(e) =>
                    configure({ ...settings, [key]: e.target.valueAsNumber })
                  }
                />
              </label>
            ))}
          </div>
        </details>
      )}
    </>
  );
  return (
    <>
      <Dialog
        title={
          preview
            ? "Review step changes"
            : assisted
              ? "Describe a change"
              : undo
                ? "Undo step edit"
                : "Edit step · " + node.label
        }
        className="configEditor stepEditor"
        close={busy ? undefined : cancel}
      >
        <div className="pad scroll">
          {reason && <p className="notice">{reason}</p>}
          {preview ? (
            <>
              <table className="stepComparison">
                <thead>
                  <tr>
                    <th>Change</th>
                    <th>Before</th>
                    <th>After</th>
                  </tr>
                </thead>
                <tbody>
                  {preview.changes.map((row) => (
                    <tr key={row.label}>
                      <th>{row.label}</th>
                      <td>{row.before || "—"}</td>
                      <td>{row.after || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <small>
                Descriptions document the step. Only defaults affect execution.
              </small>
              {preview.warnings.length > 0 && (
                <div className="notice">
                  {preview.warnings.map((w, i) => (
                    <p key={i}>{w}</p>
                  ))}
                  <label>
                    <input
                      type="checkbox"
                      checked={ack}
                      onChange={(e) => acknowledge(e.target.checked)}
                    />{" "}
                    I reviewed the impact on this harness
                  </label>
                </div>
              )}
            </>
          ) : undo ? (
            <p>
              Restore the previous descriptions and defaults changed in the last
              step edit.
            </p>
          ) : assisted ? (
            <>
              <b>{node.label}</b>

              <label>
                What should change?
                <textarea
                  className="stepGoal"
                  maxLength={2000}
                  autoFocus
                  value={goal}
                  onChange={(e) => ask(e.target.value)}
                />
              </label>
              <small>
                The model can suggest changes to existing defaults and, if
                selected, the step description.
              </small>
              {data.writable && (
                <label>
                  <input
                    type="checkbox"
                    checked={include}
                    onChange={(e) => share(e.target.checked)}
                  />{" "}
                  Include the step description from the diagram
                </label>
              )}
            </>
          ) : (
            <>
              {fields}
              {data.undo && !dirty && (
                <button disabled={busy} onClick={() => revert(true)}>
                  <Undo2 />
                  Undo step edit
                </button>
              )}
            </>
          )}
          {error && (
            <p role="alert" className="notice">
              {error}
            </p>
          )}
        </div>
        {discard ? (
          <footer>
            <b>Discard unsaved changes?</b>
            <div className="actions">
              <button onClick={() => confirm(false)}>Keep editing</button>
              <button className="danger" onClick={close}>
                Discard changes
              </button>
            </div>
          </footer>
        ) : (
          <footer>
            <span>
              {preview
                ? "Save locally"
                : assisted
                  ? reason
                    ? "Draft requested"
                    : "Preview before sending"
                  : "Local edit"}
            </span>
            <div className="actions">
              {preview && !undo ? (
                <button
                  disabled={busy}
                  onClick={() => {
                    display(undefined);
                    warn("");
                  }}
                >
                  Back to edit
                </button>
              ) : (
                <button disabled={busy} onClick={cancel}>
                  Cancel
                </button>
              )}
              {preview ? (
                <button
                  className="primary"
                  disabled={busy || (!!preview.warnings.length && !ack)}
                  onClick={() =>
                    run(async () => {
                      await call("save_step", preview.token, ack);
                      done(undo);
                    })
                  }
                >
                  {undo ? "Confirm undo" : "Save changes"}
                </button>
              ) : assisted ? (
                <button
                  className="primary"
                  disabled={
                    busy ||
                    !goal.trim() ||
                    (!Object.keys(settings).length && !include)
                  }
                  onClick={() =>
                    run(async () => {
                      explain("");
                      review(
                        await call(
                          "preview_step_request",
                          ...args,
                          goal,
                          include,
                        ),
                      );
                    })
                  }
                >
                  Preview request
                </button>
              ) : (
                <>
                  {!undo && !dirty && (
                    <button disabled={busy} onClick={() => assist(true)}>
                      Describe a change
                    </button>
                  )}
                  <button
                    className="primary"
                    disabled={busy || (!undo && !dirty)}
                    onClick={() =>
                      run(() => compare(undo ? { undo: true } : changes))
                    }
                  >
                    Preview changes
                  </button>
                </>
              )}
            </div>
          </footer>
        )}
      </Dialog>
      {request && (
        <ModelPreview
          preview={request}
          subscription={request.endpoint === "codex exec"}
          close={() => review(undefined)}
          submit={propose}
        />
      )}
    </>
  );
}
