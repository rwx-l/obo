import { useEffect, useState } from "react";
import { ArrowRight } from "lucide-react";
import {
  call,
  type Details,
  type Discovery,
  type Info,
  type Matrix,
  type Preview,
  type Summary,
  type Turn,
} from "./api";
import { Dialog, Fold } from "./common";
import { choices, ModelPreview, ReviewDetail } from "./review";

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

export type ReviewStart = { target: string } | { saved: string };

export function DiscoveryReview({
  start,
  detail,
  turns,
  connection,
  open,
  selected,
  close,
}: {
  start: ReviewStart;
  detail: Discovery;
  turns: Turn[];
  connection: Info["config"]["connection"];
  open: (ref: string) => void;
  selected: string[];
  close: () => void;
}) {
  const [skills, list] = useState<Summary[]>();
  const [target, choose] = useState("target" in start ? start.target : "");
  const [details, show] = useState<Details>();
  const [intent, decide] = useState("");
  const [preview, confirm] = useState<Preview>();
  const [contrary, flag] = useState<string[]>([]);
  const [excluded, exclude] = useState<string[]>([]);
  const [busy, wait] = useState(false);
  const source = skills?.find((s) => s.id === target);
  const refs = turns.map((t) => t.ref).filter((ref) => !excluded.includes(ref));
  useEffect(() => {
    let active = true;
    if ("saved" in start) {
      call("inspect", start.saved).then((data) => {
        if (active) show(data);
      });
    } else {
      call(
        "catalog",
        turns.map((t) => t.ref),
      ).then((data) => {
        if (active) list(data.skills.filter((s) => s.registered && !s.missing));
      });
    }
    return () => {
      active = false;
    };
  }, [start]);

  async function inspect(id: string) {
    show(await call("inspect", id));
  }
  async function prepare() {
    if (!source || busy) return;
    wait(true);
    try {
      const p = await call(
        "preview",
        refs,
        contrary.filter((ref) => refs.includes(ref)),
        target,
        intent,
        { id: detail.id, version: detail.version, sha256: source.sha256 },
      );
      if ("saved" in p) await inspect(p.saved);
      else confirm(p);
    } finally {
      wait(false);
    }
  }

  if (preview)
    return (
      <ModelPreview
        preview={preview}
        skillReview={{ name: source?.name || "registered", count: refs.length }}
        subscription={connection?.provider === "codex"}
        close={() => confirm(undefined)}
        submit={async () => inspect(await call("analyse", preview.token))}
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
            <Impact key={details.review.status} id={details.review.skill} />
          }
        />
      </Dialog>
    );

  return (
    <Dialog
      title="Review skill"
      className="discoveryReview"
      close={busy ? undefined : close}
    >
      <div className="pad scroll">
        {!skills ? (
          <p>Loading review…</p>
        ) : !skills.length ? (
          <p>
            No registered skills available. Register a skill from an example or
            add a source in Settings.
          </p>
        ) : (
          <>
            <label>
              Registered skill
              <select
                value={source?.id || ""}
                aria-label="Registered skill"
                onChange={(event) => {
                  choose(event.target.value);
                  decide("");
                }}
              >
                <option disabled value="">
                  Choose a skill
                </option>
                {skills.map((s) => (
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
                <p>{source.description}</p>
                {source.passage && (
                  <>
                    <small>
                      Current instruction matching the selected turns
                    </small>
                    <pre>{source.passage}</pre>
                  </>
                )}
                <Impact key={source.id} id={source.id} />
              </>
            )}
            <Fold title={"Selected evidence · " + refs.length}>
              {turns.map((t) => (
                <article className="reviewTurn" key={t.ref}>
                  <div className="row">
                    <label>
                      <input
                        type="checkbox"
                        checked={!excluded.includes(t.ref)}
                        onChange={(e) =>
                          exclude(
                            e.target.checked
                              ? excluded.filter((r) => r !== t.ref)
                              : [...excluded, t.ref],
                          )
                        }
                      />
                      {t.role === "user" ? "You" : "Codex"} · L{t.line}
                    </label>
                    <label>
                      <input
                        type="checkbox"
                        disabled={excluded.includes(t.ref)}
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
                {Object.entries(choices).map(([value, title]) => (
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
