import { useEffect, useState } from "react";
import { ArrowUpRight, BookOpen, ScanSearch, Sparkles } from "lucide-react";
import {
  call,
  type Discovery,
  type Info,
  type Pattern,
  type Preview,
  type Turn,
} from "./api";
import { ModelPreview } from "./review";

type Props = {
  info: Info;
  open: (ref: string) => void;
  review: (ids: string[], target?: string) => void;
  conversations: () => void;
};

export function Discoveries({ info, open, review, conversations }: Props) {
  const [cards, list] = useState<Pattern[]>();
  const [dismissed, archive] = useState(false);
  const [current, select] = useState("");
  const [detail, show] = useState<Discovery>();
  const [revision, bump] = useState(0);
  const filtered = cards?.filter(
    (c) => (c.status === "dismissed") === dismissed,
  );
  const card = filtered?.find((c) => c.id === current) || filtered?.[0];
  const key = card?.id;
  useEffect(() => {
    let active = true;
    call("discoveries").then((rows) => {
      if (active) list(rows);
    });
    return () => {
      active = false;
    };
  }, [info, revision]);
  useEffect(() => {
    let active = true;
    if (!key) show(undefined);
    if (key)
      call("discovery", key).then((result) => {
        if (active) show(result);
      });
    return () => {
      active = false;
    };
  }, [key, info]);
  return (
    <section className="split discoveries">
      <aside>
        <div className="pad">
          <div className="row">
            <h2>Discoveries</h2>
            <span className="badge">Local scan</span>
          </div>
          <p>
            Possible corrections repeated in at least two conversations in this
            project.
          </p>
          <div className="segment">
            <button aria-pressed={!dismissed} onClick={() => archive(false)}>
              Inbox
            </button>
            <button aria-pressed={dismissed} onClick={() => archive(true)}>
              Dismissed
            </button>
          </div>
        </div>
        <div className="scroll results">
          {filtered?.map((c) => (
            <button
              key={c.id}
              onClick={() => select(c.id)}
              className={"result " + (c.id === key ? "active" : "")}
            >
              <span className="row">
                <small>{c.count} conversations</small>
                {!dismissed && (
                  <span className="badge">
                    {c.status === "changed" ? "Evidence changed" : c.status}
                  </span>
                )}
              </span>
              <strong className="snippet">{c.title}</strong>
            </button>
          ))}
        </div>
      </aside>
      <main>
        {!cards ? (
          <div className="empty">Checking local history…</div>
        ) : !card ? (
          <div className="empty">
            <ScanSearch />
            <h2>
              {dismissed ? "No dismissed patterns" : "No recurring corrections"}
            </h2>
            <p>
              {dismissed
                ? "Patterns you dismiss will appear here."
                : "Obo checks for repeated feedback every five minutes while this tab is visible. Refresh to check now."}
            </p>
            <button onClick={conversations}>Browse conversations</button>
          </div>
        ) : (
          <>
            <header>
              <div>
                <div className="eyebrow">
                  Repeated feedback · {card.count} conversations
                </div>
                <h2>{card.title}</h2>
              </div>
              <button
                onClick={async () => {
                  await call("dismiss_discovery", card.id, !dismissed);
                  bump((n) => n + 1);
                }}
              >
                {dismissed ? "Restore pattern" : "Dismiss pattern"}
              </button>
            </header>
            {detail?.id === card.id && (
              <Evidence
                key={detail.id}
                detail={detail}
                count={card.count}
                connection={info.config.connection}
                dismissed={dismissed}
                review={review}
                open={open}
                analysed={(result) => {
                  show(result);
                  list(
                    cards.map((c) =>
                      c.id === result.id ? { ...c, status: "analysed" } : c,
                    ),
                  );
                }}
              />
            )}
          </>
        )}
      </main>
    </section>
  );
}

function Evidence({
  detail,
  count,
  connection,
  dismissed,
  review,
  open,
  analysed,
}: {
  detail: Discovery;
  count: number;
  connection: Info["config"]["connection"];
  dismissed: boolean;
  review: Props["review"];
  open: Props["open"];
  analysed: (detail: Discovery) => void;
}) {
  const [included, include] = useState<string[]>(
    () =>
      detail.diagnosis?.citations ??
      detail.examples.map((e) => e.correction.ref),
  );
  const [preview, confirm] = useState<Preview>();
  const [preparing, wait] = useState(false);
  const { diagnosis, examples } = detail;
  const chosen = examples.filter((e) => included.includes(e.correction.ref));
  const skills = new Map<
    string,
    { name: string; count: number; tracked: boolean }
  >();
  for (const example of chosen) {
    for (const skill of example.skills) {
      skills.set(skill.id, {
        ...skill,
        count: (skills.get(skill.id)?.count || 0) + 1,
      });
    }
  }
  const targets = [...skills].filter(([, s]) => s.tracked);
  const target = targets.length === 1 ? targets[0][0] : "";
  const refs = chosen.flatMap((e) => [
    e.request.ref,
    e.reply.ref,
    e.correction.ref,
  ]);
  async function prepare() {
    wait(true);
    try {
      confirm(
        await call(
          "preview_discovery",
          detail.id,
          chosen.map((e) => e.correction.ref),
        ),
      );
    } finally {
      wait(false);
    }
  }
  return (
    <>
      <div className="scroll paper">
        {diagnosis && (
          <section className="diagnosis">
            <small>
              {diagnosis.model} · {diagnosis.created.slice(0, 10)} ·{" "}
              {diagnosis.citations.length} analysed
            </small>
            {diagnosis.version !== detail.version && (
              <p className="notice">
                The examples have changed since this diagnosis.
              </p>
            )}
            <h3>{diagnosis.finding}</h3>
            <p>{diagnosis.explanation}</p>
            <p>
              <strong>Uncertainty</strong> · {diagnosis.uncertainty}
            </p>
            <p>
              <strong>Next step</strong> · {diagnosis.next_step}
            </p>
          </section>
        )}
        <div className="patternSummary">
          <b>
            <BookOpen />
            Skills seen during the selected tasks
          </b>
          {skills.size > 0 ? (
            <>
              <div className="observed">
                {[...skills].map(([id, s]) => (
                  <span key={id} className="badge">
                    {s.name} · {s.count} of {chosen.length}
                    {s.tracked ? "" : " · Read only"}
                  </span>
                ))}
              </div>
              <small>
                A read or instruction block shows what Codex could see. Check
                whether it affected the reply.
              </small>
            </>
          ) : (
            <small>
              {chosen.length
                ? "No recorded reads or skill blocks matched the current inventory. The cause is unknown."
                : "Choose an example to inspect its skills."}
            </small>
          )}
        </div>
        <h3>
          {examples.length < count
            ? "Latest " + examples.length + " examples"
            : "Examples"}{" "}
          · {chosen.length} selected
        </h3>
        {examples.map(({ request, reply, correction, skills }) => {
          const ref = correction.ref;
          return (
            <article className="example" key={ref}>
              <div className="row">
                <label>
                  <input
                    type="checkbox"
                    aria-label="Include example"
                    checked={included.includes(ref)}
                    onChange={(e) =>
                      include(
                        e.target.checked
                          ? [...included, ref]
                          : included.filter((id) => id !== ref),
                      )
                    }
                  />
                  {correction.stamp.slice(0, 10)} ·{" "}
                  {correction.session.slice(0, 12)}
                </label>
                {diagnosis?.citations.includes(ref) && (
                  <small>In diagnosis</small>
                )}
                <button className="link" onClick={() => open(ref)}>
                  Open conversation <ArrowUpRight />
                </button>
              </div>
              <Excerpt turn={request} label="Request" />
              {skills.map((s) => (
                <div className="skillEvidence" key={s.id}>
                  <strong>{s.name}</strong>{" "}
                  <span>
                    {s.event} · L{s.line}
                    {s.via_alias ? " (linked path)" : ""}
                  </span>
                </div>
              ))}
              <Excerpt turn={reply} label="Codex" />
              <Excerpt turn={correction} label="Follow-up" />
            </article>
          );
        })}
      </div>
      {!dismissed && (
        <footer>
          <button disabled={!refs.length} onClick={() => review(refs, target)}>
            {target ? "Review skill" : "Choose skill"}
          </button>
          <span>
            {connection?.model
              ? "Only Analyse sends the selected examples."
              : "Enable a model in Settings for analysis."}
          </span>
          <button
            className="primary"
            disabled={!chosen.length || !connection?.model || preparing}
            onClick={prepare}
          >
            <Sparkles />
            Preview analysis
          </button>
        </footer>
      )}
      {preview && (
        <ModelPreview
          preview={preview}
          subscription={connection?.provider === "codex"}
          close={() => confirm(undefined)}
          submit={async () => {
            const result = await call("analyse_discovery", preview.token);
            analysed({ ...detail, diagnosis: result });
          }}
        />
      )}
    </>
  );
}

function Excerpt({ turn, label }: { turn: Turn; label: string }) {
  const [expanded, expand] = useState(false);
  return (
    <div className="excerpt">
      <small>
        {label} · L{turn.line}
      </small>
      <div className="plain">
        {expanded ? turn.text : turn.text.slice(0, 320)}
        {turn.text.length > 320 && (
          <button className="link" onClick={() => expand(!expanded)}>
            {expanded ? "Show less" : "… Show more"}
          </button>
        )}
      </div>
    </div>
  );
}
