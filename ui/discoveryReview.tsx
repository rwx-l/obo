import { useEffect, useState } from "react";
import { ArrowRight } from "lucide-react";
import {
  call,
  type Details,
  type Discovery,
  type Info,
  type Matrix,
  type Summary,
  type Turn,
} from "./api";
import { Dialog, Fold, ShareStep } from "./common";
import { EvidencePreview, turnItems } from "./previewEvidence";
import { choices, ReviewDetail } from "./review";

function Impact({ id }: { id: string }) {
  const [matrix, set] = useState<Matrix>();
  const [failed, fail] = useState(false);
  useEffect(() => {
    let active = true;
    call("deployments")
      .then((result) => {
        if (active) set(result);
      })
      .catch(() => {
        if (active) fail(true);
      });
    return () => {
      active = false;
    };
  }, []);
  const row = matrix?.rows.find((row) => row.review === id);
  const projects =
    matrix?.projects.filter((p) => row?.cells[p.path]?.installed) ?? [];
  const incomplete =
    !row || row.unstable || matrix?.projects.some((p) => p.warnings.length);
  return (
    <section className="impactSummary" aria-label="Project impact">
      <strong>Project impact</strong>
      {!matrix && !failed ? (
        <small>Checking saved projects…</small>
      ) : (
        <>
          {projects.map(({ path }) => (
            <div key={path}>
              <code>{path}</code>
              {row?.cells[path].conflict && (
                <small>Multiple skills share this name here.</small>
              )}
            </div>
          ))}
          {incomplete ? (
            <small>
              Some installations could not be verified. Other projects may be
              affected.
            </small>
          ) : (
            !projects.length && (
              <small>No installation found in saved projects.</small>
            )
          )}
          <small>
            Edits affect every link to this file. Independent copies stay
            unchanged.
          </small>
        </>
      )}
    </section>
  );
}

export type ReviewStart =
  { target: string; lines?: [number, number] } | { saved: string };

export function DiscoveryReview({
  start,
  step,
  detail,
  turns,
  connection,
  open,
  selected,
  close,
}: {
  start: ReviewStart;
  step?: string;
  detail: Discovery;
  turns: Turn[];
  connection: Info["config"]["connection"];
  open: (ref: string) => void;
  selected: string[];
  close: () => void;
}) {
  const [skills, list] = useState<Summary[]>();
  const [share, includeStep] = useState(false);
  const [target, choose] = useState("target" in start ? start.target : "");
  const [details, show] = useState<Details>();
  const [intent, decide] = useState("");
  const [preview, confirm] = useState(false);
  const [contrary, flag] = useState<string[]>([]);
  const [busy, wait] = useState(false);
  const [lines, limit] = useState<[number, number] | undefined>(
    "target" in start ? start.lines : undefined,
  );
  const isFile = detail.assessment?.classification !== "Skill improvement";
  const sources = isFile ? detail.files.filter((f) => !f.missing) : skills;
  const source = sources?.find((s) => s.id === target);
  const kind = detail.assessment?.classification
    .replace(" improvement", "")
    .toLowerCase();
  const intents = isFile
    ? {
        standing: "Allow a proposed edit to this file",
        exception: choices.exception,
        uncertain: "Check whether this file needs a change · diagnosis only",
      }
    : choices;
  const refs = turns.map((t) => t.ref);
  useEffect(() => {
    let active = true;
    if ("saved" in start) {
      call("inspect", start.saved).then((data) => {
        if (active) show(data);
      });
    } else if (!isFile) {
      call(
        "catalog",
        turns.map((t) => t.ref),
      ).then((data) => {
        if (!active) return;
        const registered = data.skills.filter(
          (s) => s.registered && !s.missing,
        );
        list(registered);
        const report = detail.assessment;
        if (
          !start.target &&
          report?.target &&
          report.version === detail.version
        ) {
          const matches = registered.filter(
            (s) => s.kind === "Skill" && s.name === report.target,
          );
          if (matches.length === 1) choose(matches[0].id);
        }
      });
    }
    return () => {
      active = false;
    };
  }, [start]);

  async function inspect(id: string) {
    show(await call("inspect", id));
  }
  async function request(included: string[]) {
    if (!source) throw Error("Choose a file or skill.");
    return call(
      "preview",
      included,
      contrary.filter((ref) => included.includes(ref)),
      target,
      intent,
      {
        id: detail.id,
        version: detail.version,
        sha256: source.sha256,
        inbox_step: share && intent !== "exception" ? step : undefined,
        lines,
      },
    );
  }

  async function prepare() {
    if (!source || busy) return;
    if (intent !== "exception") {
      confirm(true);
      return;
    }
    wait(true);
    try {
      const p = await request(refs);
      if ("saved" in p) await inspect(p.saved);
    } finally {
      wait(false);
    }
  }

  if (preview)
    return (
      <EvidencePreview
        items={turnItems(turns)}
        build={async (included) => {
          const p = await request(included);
          if ("saved" in p) throw Error("Expected a model preview.");
          return p;
        }}
        file={{ name: source?.name || "registered", lines }}
        subscription={connection?.provider === "codex"}
        close={() => confirm(false)}
        submit={async (token) => inspect(await call("analyse", token))}
      />
    );

  if (details)
    return (
      <Dialog
        title="Discovery review"
        className="discoveryReview"
        close={close}
      >
        <ReviewDetail
          details={details}
          inspect={inspect}
          open={open}
          selected={selected}
          summary={
            details.review.target.scope === "file" ? (
              <small>
                Only the selected file will change. Every workflow that uses it
                may be affected.
              </small>
            ) : (
              <Impact key={details.review.status} id={details.review.skill} />
            )
          }
        />
      </Dialog>
    );

  return (
    <Dialog
      title={isFile ? `Review ${kind} file` : "Review skill"}
      className="discoveryReview"
      close={busy ? undefined : close}
    >
      <div className="pad scroll">
        {!sources ? (
          <p>Loading review…</p>
        ) : !sources.length ? (
          isFile ? (
            <p>File unavailable. Choose it again in the discovery.</p>
          ) : (
            <p>
              No registered skills available. Register a skill from an example
              or add a source in Settings.
            </p>
          )
        ) : (
          <>
            <label>
              {isFile ? "Attached file" : "Registered skill"}
              <select
                value={source?.id || ""}
                aria-label={isFile ? "Attached file" : "Registered skill"}
                onChange={(event) => {
                  choose(event.target.value);
                  limit(undefined);
                  decide("");
                }}
              >
                <option disabled value="">
                  {isFile ? "Choose a file" : "Choose a skill"}
                </option>
                {sources.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name} · {s.absolute}
                  </option>
                ))}
              </select>
            </label>
            {source && (
              <>
                <div className="row">
                  <h3>{source.name}</h3>
                  <span className="badge">Review available</span>
                </div>
                {"description" in source && <p>{source.description}</p>}
                {isFile && (
                  <section className="impactSummary">
                    <strong>{detail.assessment?.classification}</strong>
                    <code>{source.absolute}</code>
                    <small>
                      Only this file will change. Other projects may use it. Obo
                      won’t run code or deploy changes.
                    </small>
                  </section>
                )}
                {source.passage && (
                  <>
                    <small>Current passage matching the examples</small>
                    <pre>{source.passage}</pre>
                  </>
                )}
                {"lines" in source && !!source.lines && (
                  <div className="fileRange">
                    <label>
                      <input
                        type="checkbox"
                        checked={!!lines}
                        onChange={(e) => {
                          const line = source.line ?? 1;
                          limit(
                            e.target.checked
                              ? [
                                  Math.max(1, line - 20),
                                  Math.min(source.lines!, line + 20),
                                ]
                              : undefined,
                          );
                        }}
                      />
                      Send only selected lines of this file ({source.lines}{" "}
                      total)
                    </label>
                    {lines && (
                      <div className="actions">
                        <label>
                          From line{" "}
                          <input
                            type="number"
                            min={1}
                            max={source.lines}
                            value={lines[0] || ""}
                            onChange={(e) =>
                              limit([Number(e.target.value), lines[1]])
                            }
                          />
                        </label>
                        <label>
                          Through line{" "}
                          <input
                            type="number"
                            min={lines[0]}
                            max={source.lines}
                            value={lines[1] || ""}
                            onChange={(e) =>
                              limit([lines[0], Number(e.target.value)])
                            }
                          />
                        </label>
                      </div>
                    )}
                    <small>
                      Use a shorter range for large files. The full file stays
                      in local review history for undo.
                    </small>
                  </div>
                )}
                {!isFile && <Impact key={source.id} id={source.id} />}
              </>
            )}
            <Fold title="Counterexamples">
              {turns.map((t) => (
                <article className="reviewTurn" key={t.ref}>
                  <div className="row">
                    <strong>
                      {t.role === "user" ? "You" : "Codex"} · L{t.line}
                    </strong>
                    <label>
                      <input
                        type="checkbox"
                        checked={contrary.includes(t.ref)}
                        onChange={(e) =>
                          flag(
                            e.target.checked
                              ? [...contrary, t.ref]
                              : contrary.filter((r) => r !== t.ref),
                          )
                        }
                      />
                      Counterexample
                    </label>
                  </div>
                  <p className="plain">{t.excerpt ?? t.text}</p>
                </article>
              ))}
            </Fold>
            {source && (
              <>
                {Object.entries(intents).map(([value, title]) => (
                  <label className="radio" key={value}>
                    <input
                      type="radio"
                      name="intent"
                      checked={intent === value}
                      onChange={() => decide(value)}
                    />
                    {title}
                  </label>
                ))}
                {step && connection?.model && intent !== "exception" && (
                  <ShareStep
                    step={step}
                    scope="review"
                    checked={share}
                    disabled={busy}
                    toggle={includeStep}
                  />
                )}
                {!connection?.model && (
                  <p>
                    Connect a model in Settings or record a local exception.
                  </p>
                )}
              </>
            )}
          </>
        )}
      </div>
      <footer>
        <button disabled={busy} onClick={close}>
          Cancel
        </button>
        <button
          className="primary"
          disabled={
            busy ||
            !source ||
            !intent ||
            refs.every((r) => contrary.includes(r)) ||
            (!connection?.model && intent !== "exception")
          }
          onClick={prepare}
        >
          {intent === "exception" ? "Record exception" : "Preview request"}{" "}
          <ArrowRight />
        </button>
      </footer>
    </Dialog>
  );
}
