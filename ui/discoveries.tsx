import { useEffect, useRef, useState } from "react";
import {
  Archive,
  ArrowUpRight,
  BookOpen,
  CircleCheck,
  ClipboardCheck,
  History,
  Inbox,
  ListChecks,
  MessagesSquare,
  MoreHorizontal,
  ScanSearch,
  Sparkles,
} from "lucide-react";
import {
  call,
  label,
  type Entry,
  type Details,
  type Discovery,
  type DiscoveryAssessment,
  type Info,
  type Pattern,
  type Preview,
  type ScanBatch,
  type ScanRun,
  type Turn,
} from "./api";
import { Dialog, Fold } from "./common";
import { CurrentObo, FixDiscussion } from "./discussion";
import { RegisterObserved } from "./inventory";
import { ModelPreview, ReviewDetail } from "./review";
import { DiscoveryReview, type ReviewStart } from "./discoveryReview";

type Props = {
  info: Info;
  open: (ref: string) => void;
  selected: string[];
  conversations: () => void;
  settings: () => void;
};

const status = {
  complete: "Selection complete",
  failed: "Analysis failed",
  interrupted: "Analysis interrupted",
  running: "Analysing selection",
  stopped: "Analysis stopped",
};

function runSummary(run: ScanRun) {
  const parts = [run.provider, run.completed + " of " + run.size + " saved"];
  if (run.patterns !== null)
    parts.push(run.patterns + (run.patterns === 1 ? " pattern" : " patterns"));
  if (run.duration !== null)
    parts.push(run.duration < 1 ? "<1s" : Math.round(run.duration) + "s");
  return parts.join(" · ");
}

function DiscoveryOptions({
  batch,
  archive,
}: {
  batch: ScanBatch;
  archive: () => void;
}) {
  const [history, show] = useState(false);
  const [expanded, expand] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  return (
    <>
      <div
        className="more"
        onBlur={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget)) expand(false);
        }}
        onKeyDown={(event) => {
          if (event.key === "Escape") {
            expand(false);
            trigger.current?.focus();
          }
        }}
      >
        <button
          className="icon"
          ref={trigger}
          aria-label="Discovery options"
          aria-expanded={expanded}
          onClick={() => expand(!expanded)}
        >
          <MoreHorizontal />
        </button>
        {expanded && (
          <div className="tools">
            <button
              onClick={() => {
                expand(false);
                archive();
              }}
            >
              <Archive /> Archived discoveries
            </button>
            <button
              onClick={() => {
                expand(false);
                show(true);
              }}
            >
              <History /> Analysis history
            </button>
          </div>
        )}
      </div>
      {history && (
        <Dialog
          title="Analysis history"
          close={() => {
            show(false);
            trigger.current?.focus();
          }}
        >
          <div className="pad scroll">
            <strong>
              {batch.scanned} of {batch.scanned + batch.pending} analysed
            </strong>
            {!batch.runs.length && <p>No analysis runs yet.</p>}
            <p>
              Up to 20 recent runs for this project and history folder. Patterns
              include preferences seen in just one conversation.
            </p>
            {batch.runs.map((run, index) => (
              <article className="runEntry" key={index}>
                <div className="row">
                  <strong>{status[run.state]}</strong>
                  <small>{new Date(run.started).toLocaleString()}</small>
                </div>
                <div>{runSummary(run)}</div>
                {run.error && <p className="notice">{run.error}</p>}
                {run.state === "interrupted" && (
                  <p>Obo closed before finishing the selection.</p>
                )}
              </article>
            ))}
          </div>
        </Dialog>
      )}
    </>
  );
}

const folders = {
  inbox: "Inbox",
  verify: "Needs assessment",
  archive: "Archived discoveries",
  followup: "Awaiting verification",
};
type Folder = keyof typeof folders;

function folderFor(card: Pattern) {
  return card.bucket === "resolved" || card.bucket === "dismissed"
    ? "archive"
    : card.bucket;
}
function cardLabel(card: Pattern) {
  if (card.bucket === "resolved") return "Resolved";
  if (card.bucket === "dismissed") return "Dismissed";
  return folders[card.bucket];
}

function EmptyFolder({
  folder,
  searching,
  model,
  conversations,
  counts,
  pending,
}: {
  folder: Folder;
  searching: boolean;
  model: boolean;
  conversations: () => void;
  counts: Record<Folder, number>;
  pending: number;
}) {
  function content() {
    if (searching)
      return folder === "followup"
        ? ["No matching fixes", "Try another skill name."]
        : ["No matching discoveries", "Try another title or source name."];
    switch (folder) {
      case "followup":
        return [
          "No fixes awaiting verification",
          "Applied fixes will appear here when they need a check in a fresh session.",
        ];
      case "archive":
        return [
          "No archived discoveries",
          "Resolved and dismissed discoveries will appear here.",
        ];
      case "verify":
        return [
          "Nothing to assess",
          "Uncertain or outdated advice will appear here for a fresh check.",
        ];
      case "inbox":
        if (counts.verify)
          return [
            "Inbox clear",
            "Open Needs assessment to check uncertain results.",
          ];
        if (counts.followup)
          return [
            "Inbox clear",
            "Open Awaiting verification to check applied fixes in a fresh session.",
          ];
        if (!model)
          return [
            "Connect a model for discovery",
            "Choose a model in Settings. Indexing stays local.",
          ];
        if (pending)
          return [
            "No actionable discoveries",
            "Review pending exchanges to look for recurring feedback.",
          ];
        return [
          "Nothing needs your attention",
          "Recurring feedback that calls for action will appear here.",
        ];
    }
  }
  const [heading, hint] = content();
  return (
    <div className="empty">
      <ScanSearch />
      <h2>{heading}</h2>
      <p>{hint}</p>
      {folder === "inbox" && !searching && (
        <button onClick={conversations}>Browse conversations</button>
      )}
    </div>
  );
}

function Verification({
  id,
  open,
  selected,
  changed,
}: Pick<Props, "open" | "selected"> & {
  id: string;
  changed: () => void;
}) {
  const [details, show] = useState<Details>();
  useEffect(() => {
    let active = true;
    call("inspect", id).then((result) => {
      if (active) show(result);
    });
    return () => {
      active = false;
    };
  }, [id]);
  if (!details) return <div className="empty">Loading fix…</div>;
  return (
    <ReviewDetail
      verification
      details={details}
      selected={selected}
      open={open}
      inspect={async () => {
        show(await call("inspect", id));
        changed();
      }}
    />
  );
}

function outcome(completed: number, added: number) {
  const analysed =
    "Analysed " +
    completed +
    (completed === 1 ? " exchange. " : " exchanges. ");
  return (
    analysed +
    (added === 0
      ? "No new discoveries."
      : added === 1
        ? "1 new discovery."
        : added + " new discoveries.")
  );
}

export function Discoveries({
  info,
  open,
  selected,
  conversations,
  settings,
}: Props) {
  const [batch, queue] = useState<ScanBatch>();
  const [review, launch] = useState<{
    start: ReviewStart;
    detail: Discovery;
    turns: Turn[];
  }>();
  const [choosing, choose] = useState(false);
  const model = info.config.connection?.model;
  const [cards, list] = useState<Pattern[]>();
  const [fixes, setFixes] = useState<Entry[]>([]);
  const beforeScan = useRef<Set<string> | null>(null);
  const [message, announce] = useState("");
  useEffect(() => {
    if (!message) return;
    const timer = window.setTimeout(() => announce(""), 6000);
    return () => window.clearTimeout(timer);
  }, [message]);
  const [folder, setFolder] = useState<Folder>("inbox");
  const [query, search] = useState("");
  const follow = useRef("");
  const [current, select] = useState("");
  const [detail, show] = useState<Discovery>();
  const [revision, bump] = useState(0);
  const counts = { inbox: 0, verify: 0, archive: 0, followup: fixes.length };
  for (const c of cards ?? []) counts[folderFor(c)]++;
  const last = batch?.runs[0];
  function folderButton(name: Folder, Icon: typeof Inbox) {
    return (
      <button
        key={name}
        aria-label={folders[name]}
        aria-pressed={folder === name}
        onClick={() => {
          announce("");
          switchTo(name);
        }}
      >
        <Icon /> {folders[name]} <span>{counts[name]}</span>
      </button>
    );
  }
  const needle = query.trim().toLocaleLowerCase();
  useEffect(() => {
    if (!counts[folder]) search("");
  }, [counts[folder]]);
  const matchingFixes =
    folder === "followup"
      ? fixes.filter((e) =>
          (e.name + " " + e.outcome).toLocaleLowerCase().includes(needle),
        )
      : [];
  const fix = matchingFixes.find((e) => e.id === current) ?? matchingFixes[0];
  const filtered = cards?.filter(
    (c) =>
      folderFor(c) === folder &&
      (
        c.title +
        " " +
        c.reason +
        (folder === "archive" ? " " + cardLabel(c) : "")
      )
        .toLocaleLowerCase()
        .includes(needle),
  );
  function switchTo(next: Folder, id = "") {
    setFolder(next);
    search("");
    select(id);
  }
  const card = filtered?.find((c) => c.id === current) || filtered?.[0];
  const key = card?.id;
  const dismissed = card?.bucket === "dismissed";
  const resolved = card?.bucket === "resolved";
  useEffect(() => {
    let active = true;
    Promise.all([
      call("scan_batch"),
      call("discoveries"),
      call("reviews"),
    ]).then(([next, rows, entries]) => {
      if (!active) return;
      setFixes(
        entries.filter(
          (e) =>
            e.status === "applied" &&
            (e.outcome === "untested" || e.outcome === "inconclusive"),
        ),
      );
      queue(next);
      list(rows);
      const previous = beforeScan.current;
      beforeScan.current = null;
      if (previous && next.runs[0]?.state === "complete") {
        const added = rows.filter((row) => !previous.has(row.id));
        announce(outcome(next.runs[0].completed, added.length));
        const first = added.find((row) => row.bucket === "inbox") ?? added[0];
        if (first) switchTo(folderFor(first), first.id);
      }
      const updated = rows.find((c) => c.id === follow.current);
      if (updated) switchTo(folderFor(updated), updated.id);
      follow.current = "";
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
  }, [key, info, revision]);
  return (
    <section className="split discoveries">
      <aside>
        <div className="pad">
          <div className="row">
            <h2>Discoveries</h2>
            {batch && (
              <DiscoveryOptions
                batch={batch}
                archive={() => switchTo("archive")}
              />
            )}
          </div>
          <div className="scanQueue">
            {last && last.state !== "complete" && (
              <div className="notice">
                <strong>{status[last.state]}</strong>
                {last.error && <div>{last.error}</div>}
                <div>Unfinished exchanges stay pending.</div>
              </div>
            )}
            {!model ? (
              <button onClick={settings}>Connect a model</button>
            ) : (
              batch &&
              batch.pending > 0 && (
                <button
                  className="primary"
                  onClick={() => {
                    announce("");
                    choose(true);
                  }}
                >
                  Review {batch.pending} pending{" "}
                  {batch.pending === 1 ? "exchange" : "exchanges"}
                </button>
              )
            )}
          </div>
          <div className="discoveryFolders">
            <div className="eyebrow">Needs attention</div>
            {folderButton("inbox", Inbox)}
            {folderButton("verify", ListChecks)}
            {(counts.followup > 0 || folder === "followup") && (
              <>
                <div className="eyebrow">Follow-up</div>
                {folderButton("followup", ClipboardCheck)}
              </>
            )}
            {folder === "archive" && (
              <>
                <div className="eyebrow">History</div>
                {folderButton("archive", Archive)}
              </>
            )}
          </div>
          {counts[folder] > 0 && (
            <input
              type="search"
              className="discoverySearch"
              aria-label={"Search " + folders[folder]}
              placeholder={
                folder === "followup"
                  ? "Search fixes"
                  : folder === "archive"
                    ? "Search archived discoveries"
                    : "Search discoveries"
              }
              value={query}
              onChange={(e) => search(e.target.value)}
            />
          )}
        </div>
        <div className="scroll results">
          {matchingFixes.map((entry) => (
            <button
              key={entry.id}
              onClick={() => select(entry.id)}
              className={"result " + (entry.id === fix?.id ? "active" : "")}
            >
              <span className="row">
                <small>{entry.created.slice(0, 10)}</small>
                <span className="badge">{entry.outcome}</span>
              </span>
              <strong className="snippet">{entry.name}</strong>
            </button>
          ))}
          {filtered?.map((c) => (
            <button
              key={c.id}
              onClick={() => select(c.id)}
              className={"result " + (c.id === card?.id ? "active" : "")}
            >
              <span className="row">
                <small>{c.count} conversations</small>
                {folder === "archive" && (
                  <span className="badge">{cardLabel(c)}</span>
                )}
                {c.bucket === "inbox" && (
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
        {message && (
          <div className="scanOutcome" role="status">
            <CircleCheck /> {message}
          </div>
        )}
        {!cards ? (
          <div className="empty">Checking local history…</div>
        ) : fix ? (
          <Verification
            key={fix.id}
            id={fix.id}
            open={open}
            selected={selected}
            changed={() => bump((n) => n + 1)}
          />
        ) : !card ? (
          <EmptyFolder
            folder={folder}
            searching={!!needle}
            pending={batch?.pending ?? 0}
            counts={counts}
            model={!!model}
            conversations={conversations}
          />
        ) : (
          <>
            <header>
              <div>
                <div className="eyebrow">
                  {folder === "inbox" ? "Actionable" : cardLabel(card)} ·{" "}
                  {card.count} conversations
                </div>
                <h2>{card.title}</h2>
              </div>
              <div className="discoveryActions">
                {!dismissed && (
                  <button
                    onClick={async () => {
                      await call(
                        "resolve_discovery",
                        card.id,
                        card.version,
                        !resolved,
                      );
                      if (resolved) follow.current = card.id;
                      bump((n) => n + 1);
                    }}
                  >
                    {resolved ? "Reopen" : "Mark resolved"}
                  </button>
                )}
                {!resolved && (
                  <button
                    className="link"
                    onClick={async () => {
                      await call("dismiss_discovery", card.id, !dismissed);
                      bump((n) => n + 1);
                    }}
                  >
                    {dismissed ? "Restore pattern" : "Dismiss pattern"}
                  </button>
                )}
              </div>
            </header>
            {detail?.id === card.id && (
              <Evidence
                key={detail.id + detail.version}
                detail={detail}
                connection={info.config.connection}
                card={card}
                review={async (start, turns, registered) => {
                  launch({
                    start,
                    turns,
                    detail: registered
                      ? await call("discovery", detail.id)
                      : detail,
                  });
                }}
                open={open}
                analysed={(result) => {
                  follow.current = card.id;
                  show(
                    "recommendation" in result
                      ? { ...detail, assessment: result }
                      : { ...detail, diagnosis: result },
                  );
                  bump((n) => n + 1);
                }}
              />
            )}
          </>
        )}
      </main>
      {review && (
        <DiscoveryReview
          {...review}
          selected={selected}
          connection={info.config.connection}
          open={open}
          close={() => {
            launch(undefined);
            bump((n) => n + 1);
          }}
        />
      )}
      {choosing && batch && (
        <Scan
          initial={batch}
          failed={() => bump((n) => n + 1)}
          subscription={info.config.connection?.provider === "codex"}
          close={() => choose(false)}
          done={() => {
            beforeScan.current = new Set(cards?.map((c) => c.id));
            choose(false);
            switchTo("inbox");
            bump((n) => n + 1);
          }}
        />
      )}
    </section>
  );
}

function Scan({
  initial,
  failed,
  subscription,
  close,
  done,
}: {
  initial: ScanBatch;
  failed: () => void;
  subscription: boolean;
  close: () => void;
  done: () => void;
}) {
  const [batch, setBatch] = useState(initial);
  const [error, warn] = useState("");
  const [offset, move] = useState(0);
  const [refs, select] = useState(initial.refs);
  const [prior, compare] = useState(true);
  const [preview, confirm] = useState<Preview>();
  const [busy, wait] = useState(false);
  async function page(start: number) {
    wait(true);
    try {
      const next = await call("scan_batch", start);
      move(start);
      setBatch(next);
    } finally {
      wait(false);
    }
  }
  async function prepare() {
    wait(true);
    try {
      warn("");
      const all = refs.length === batch.pending;
      const result = await call("preview_scan", refs, prior, all);
      if (result.selection) {
        setBatch(result.selection);
        select(result.selection.refs);
        move(0);
      }
      confirm(result);
    } catch (err) {
      warn(
        err instanceof Error ? err.message : "Could not prepare the preview.",
      );
    } finally {
      wait(false);
    }
  }
  if (preview)
    return (
      <ModelPreview
        preview={preview}
        discovery={refs.length}
        subscription={subscription}
        close={() => confirm(undefined)}
        submit={async () => {
          try {
            await call("analyse_scan", preview.token);
            done();
          } catch (err) {
            const reason =
              err instanceof Error
                ? err.message
                : "Check analysis history before retrying.";
            warn(reason);
            failed();
            const remaining = await call("scan_batch");
            const run = remaining.runs[0];
            if (run?.state === "failed" && run.completed > 0) {
              warn(
                run.completed +
                  " of " +
                  run.size +
                  " exchanges saved. " +
                  reason,
              );
            }
            const pending = new Set(remaining.refs);
            select(refs.filter((ref) => pending.has(ref)));
            setBatch(remaining);
            move(0);
          }
        }}
      />
    );
  return (
    <Dialog title="Review pending exchanges" close={busy ? undefined : close}>
      {error && (
        <div role="alert" className="notice scanWarning">
          {error} Review your selection before trying again.
        </div>
      )}
      <div className="pad scroll">
        <p>
          Each exchange includes your request, the last Codex reply and the
          follow-up shown here. You can preview the selection before approving
          analysis. Long messages are shortened. Select all includes all pages
          and checks for new exchanges before preview. Requests include Obo’s
          registration rules, source counts and matching source names mentioned
          in the selected excerpts.
        </p>
        <div className="row">
          <button
            disabled={busy || refs.length === batch.pending}
            onClick={() => select(batch.refs)}
          >
            Select all
          </button>
          <button disabled={busy || !refs.length} onClick={() => select([])}>
            Clear selection
          </button>
        </div>
        {batch.pending > batch.size && (
          <div className="row">
            <button
              disabled={busy || !offset}
              onClick={() => page(offset - batch.size)}
            >
              Newer
            </button>
            <small>
              {offset + 1}–{offset + batch.items.length} of {batch.pending}{" "}
              pending
            </small>
            <button
              disabled={busy || offset + batch.size >= batch.pending}
              onClick={() => page(offset + batch.size)}
            >
              Older
            </button>
          </div>
        )}
        {batch.scanned > 0 && (
          <label>
            <input
              type="checkbox"
              checked={prior}
              disabled={busy}
              onChange={(e) => compare(e.target.checked)}
            />
            Compare with up to 64 pattern titles from earlier runs
          </label>
        )}
        {batch.items.map(({ ref, session, stamp, text }) => (
          <label className="scanItem" key={ref}>
            <input
              type="checkbox"
              disabled={busy}
              checked={refs.includes(ref)}
              onChange={(e) =>
                select(
                  e.target.checked
                    ? [...refs, ref]
                    : refs.filter((item) => item !== ref),
                )
              }
            />
            <span>
              <small>
                {stamp.slice(0, 10)} · {session.slice(0, 12)}
              </small>
              {text}
            </span>
          </label>
        ))}
      </div>
      {busy && <progress aria-label="Preparing exchanges" />}
      <footer>
        <button disabled={busy} onClick={close}>
          Cancel
        </button>
        <span>
          {refs.length} of {batch.pending} selected
        </span>
        <button
          className="primary"
          disabled={busy || !refs.length}
          onClick={prepare}
        >
          {busy ? "Preparing…" : "Preview discovery"}
        </button>
      </footer>
    </Dialog>
  );
}

function Assessment({
  report,
  example,
  view,
}: {
  report: DiscoveryAssessment;
  example?: Discovery["examples"][number];
  view: () => void;
}) {
  const cited = report.citations.length;
  return (
    <section className="discoveryAssessment" aria-label="Discovery assessment">
      <div className="row">
        <div className="assessmentTags">
          <span className="badge">{report.classification}</span>
          <span className="badge">{report.status}</span>
        </div>
        <small>
          {report.model} · {report.created.slice(0, 10)}
        </small>
      </div>
      <h3>Observation</h3>
      <p>{report.observation}</p>
      {example && (
        <section className="representative" aria-label="Cited example">
          <strong className="assistant">Codex</strong>
          <span className="plain">
            {example.reply.excerpt ?? example.reply.text}
          </span>
          <strong className="user">You</strong>
          <span className="plain">
            {example.correction.excerpt ?? example.correction.text}
          </span>
        </section>
      )}
      <div className="advice">
        <h3>Recommendation</h3>
        <p>{report.recommendation}</p>
      </div>
      <Fold title="Reasoning, exceptions and suggested action">
        <h3>Reasoning</h3>
        <p>{report.reasoning}</p>
        <h3>Exceptions and uncertainty</h3>
        <p>{report.exceptions}</p>
        <h3>Suggested action</h3>
        <p>{report.next_step}</p>
      </Fold>
      <div className="assessmentEvidence">
        <small>
          Based on {cited} {cited === 1 ? "exchange" : "exchanges"}.
          {report.matched &&
            " The model matched an earlier pattern by title. It saw only the excerpts in this request."}
        </small>
        <button className="link" onClick={view}>
          View evidence
        </button>
      </div>
    </section>
  );
}

function Evidence({
  detail,
  connection,
  card,
  review,
  open,
  analysed,
}: {
  detail: Discovery;
  connection: Info["config"]["connection"];
  card: Pattern;
  review: (
    start: ReviewStart,
    turns: Turn[],
    registered?: boolean,
  ) => Promise<void>;
  open: Props["open"];
  analysed: (
    result: DiscoveryAssessment | NonNullable<Discovery["diagnosis"]>,
  ) => void;
}) {
  const [entries, history] = useState<Entry[]>([]);
  useEffect(() => {
    let active = true;
    call("reviews", detail.id).then((rows) => {
      if (active) history(rows);
    });
    return () => {
      active = false;
    };
  }, [detail]);
  const [chat, discuss] = useState(false);
  const { title, count } = card;
  const archived = card.bucket === "resolved" || card.bucket === "dismissed";
  const verify = card.bucket === "verify";
  const [included, include] = useState<string[]>(
    () =>
      detail.diagnosis?.citations ??
      detail.examples.map((e) => e.correction.ref),
  );
  const [preview, confirm] = useState<Preview>();
  const [preparing, wait] = useState(false);
  const { assessment, diagnosis, examples } = detail;
  const paper = useRef<HTMLDivElement>(null);
  const evidence = useRef<HTMLElement>(null);
  const [citation, showCitation] =
    useState<Omit<Discovery["examples"][number], "skills">>();
  const diagnosisPanel = useRef<HTMLElement>(null);
  const changed = assessment?.version !== detail.version;
  const additionalCitations =
    assessment?.citations.filter(
      (ref) => !examples.some((item) => item.correction.ref === ref),
    ) ?? [];
  const chosen = examples.filter((e) => included.includes(e.correction.ref));
  const skills = new Map<
    string,
    { name: string; count: number; registered: boolean }
  >();
  for (const example of chosen) {
    for (const skill of example.skills) {
      skills.set(skill.id, {
        ...skill,
        count: (skills.get(skill.id)?.count || 0) + 1,
      });
    }
  }
  const targets = [...skills].filter(([, s]) => s.registered);
  const target = targets.length === 1 ? targets[0][0] : "";
  const turns = chosen.flatMap((e) => [e.request, e.reply, e.correction]);
  async function prepare(assess = false) {
    wait(true);
    try {
      confirm(
        await call(
          "preview_discovery",
          detail.id,
          chosen.map((e) => e.correction.ref),
          assess,
        ),
      );
    } finally {
      wait(false);
    }
  }
  const report = assessment && (
    <Assessment
      report={assessment}
      example={
        !changed
          ? chosen.find((e) => assessment.citations.includes(e.correction.ref))
          : undefined
      }
      view={() => evidence.current?.scrollIntoView({ block: "start" })}
    />
  );
  const finding = diagnosis && (
    <section ref={diagnosisPanel} className="diagnosis">
      <small>
        {diagnosis.model} · {diagnosis.created.slice(0, 10)} ·{" "}
        {diagnosis.citations.length} analysed
      </small>
      <h3>{diagnosis.finding}</h3>
      <p>{diagnosis.explanation}</p>
      <p>
        <strong>Uncertainty</strong> · {diagnosis.uncertainty}
      </p>
      <p>
        <strong>Next step</strong> · {diagnosis.next_step}
      </p>
    </section>
  );
  const oldDiagnosis = diagnosis && diagnosis.version !== detail.version;
  return (
    <>
      <div className="scroll paper" ref={paper}>
        {card.reason && (
          <div className={verify ? "notice" : "resolution"}>
            <strong>{cardLabel(card)}</strong> · {card.reason}
          </div>
        )}
        {entries.length > 0 && (
          <section
            className="linkedReviews"
            aria-label="Reviews and verification"
          >
            <strong>Reviews and verification</strong>
            {entries.map((entry) => (
              <button
                className="link"
                key={entry.id}
                onClick={() => review({ saved: entry.id }, [])}
              >
                {entry.name} · {label(entry.status)}
                {entry.status === "applied" && " · " + entry.outcome}
                <small>{entry.created.slice(0, 10)}</small>
              </button>
            ))}
          </section>
        )}
        {!archived && ((assessment && changed) || oldDiagnosis) && (
          <p className="notice">
            Earlier advice may be outdated. The examples or registered sources
            changed, or the advice predates the registry check.
          </p>
        )}
        {(changed || archived) && assessment ? (
          <Fold title="Earlier assessment">{report}</Fold>
        ) : (
          report
        )}
        {(!assessment || changed || assessment.matched || verify) &&
          !archived && (
            <section className="assessmentPrompt">
              {!assessment && <h3>Assess this discovery</h3>}
              <p>
                {!assessment ? "This discovery has no assessment yet. " : ""}
                {!connection?.model
                  ? "Connect a model in Settings to assess the examples."
                  : chosen.length < 2
                    ? "Select at least two conversations to assess them together."
                    : "Compare the selected examples with the current Obo setup before deciding what to change."}
              </p>
              <button
                className={assessment ? "" : "primary"}
                disabled={!connection?.model || chosen.length < 2 || preparing}
                onClick={() => prepare(true)}
              >
                <Sparkles /> Preview assessment
              </button>
            </section>
          )}
        {(oldDiagnosis || archived) && diagnosis ? (
          <Fold title="Earlier diagnosis">{finding}</Fold>
        ) : (
          finding
        )}
        <section
          ref={evidence}
          className="patternSummary"
          aria-label="Current skill instructions"
        >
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
                    {s.registered ? "" : " · Unregistered"}
                  </span>
                ))}
              </div>
              {targets.map(([id, s]) => {
                const instruction = detail.instructions[id];
                if (!instruction) return null;
                return (
                  <div className="rule" key={id}>
                    <small>
                      {s.name} ·{" "}
                      {instruction.passage
                        ? "Current SKILL.md · L" + instruction.line
                        : "Current description · no matching instruction"}
                    </small>
                    <pre>{instruction.passage || instruction.description}</pre>
                    {instruction.context &&
                      instruction.context !== instruction.passage?.trim() && (
                        <Fold title="Surrounding lines">
                          <pre>{instruction.context}</pre>
                        </Fold>
                      )}
                  </div>
                );
              })}
              <small>
                Matches use shared words. Current instructions can differ from
                the ones Codex saw. A read alone doesn’t establish the cause.
              </small>
            </>
          ) : (
            <small>
              {chosen.length
                ? "No skill reads or instruction blocks were recorded for these tasks. The cause is unknown."
                : "Choose an example to inspect its skills."}
            </small>
          )}
        </section>
        <h3>
          {examples.length < count
            ? "Latest " + examples.length + " examples"
            : "Examples"}{" "}
          · {chosen.length} selected
        </h3>
        {!changed && additionalCitations.length > 0 && (
          <div className="moreCitations">
            <small>Assessment evidence outside these examples</small>
            {additionalCitations.map((ref, index) => (
              <button
                key={ref}
                className="link"
                aria-expanded={citation?.correction.ref === ref}
                onClick={async () =>
                  showCitation(
                    citation?.correction.ref === ref
                      ? undefined
                      : await call("discovery_citation", detail.id, ref),
                  )
                }
              >
                {citation?.correction.ref === ref
                  ? "Hide citation"
                  : "Open citation"}{" "}
                {index + 1}
              </button>
            ))}
          </div>
        )}
        {!changed &&
          citation &&
          additionalCitations.includes(citation.correction.ref) && (
            <section className="example" aria-label="Cited exchange">
              <strong>
                Cited exchange · {citation.correction.stamp.slice(0, 10)} ·{" "}
                {citation.correction.session.slice(0, 12)}
              </strong>
              <Excerpt turn={citation.request} label="Request" />
              <Excerpt turn={citation.reply} label="Codex" />
              <Excerpt turn={citation.correction} label="Follow-up" />
            </section>
          )}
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
                {assessment?.citations.includes(ref) && (
                  <small>Cited in assessment</small>
                )}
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
                  {!archived && s.absolute && included.includes(ref) && (
                    <RegisterObserved
                      id={s.id}
                      path={s.absolute}
                      focus={reply.ref}
                      registered={(id) => review({ target: id }, turns, true)}
                    />
                  )}
                </div>
              ))}
              <Excerpt turn={reply} label="Codex" />
              <Excerpt turn={correction} label="Follow-up" />
            </article>
          );
        })}
        <CurrentObo
          sources={detail.sources}
          registration={detail.registration}
        />
      </div>
      {!archived && (
        <footer>
          <button
            disabled={!turns.length}
            onClick={() => review({ target }, turns)}
          >
            {target ? "Review skill" : "Choose skill"}
          </button>
          <button
            disabled={!chosen.length || !connection?.model || preparing}
            onClick={() => prepare()}
          >
            <Sparkles />
            Preview analysis
          </button>
          <button
            className="primary"
            disabled={!chosen.length || preparing}
            onClick={() => discuss(true)}
          >
            <MessagesSquare /> Discuss fix
          </button>
        </footer>
      )}
      {chat && (
        <FixDiscussion
          title={title}
          pattern={detail.id}
          refs={chosen.map((e) => e.correction.ref)}
          connection={connection}
          close={() => discuss(false)}
        />
      )}
      {preview && (
        <ModelPreview
          preview={preview}
          subscription={connection?.provider === "codex"}
          close={() => confirm(undefined)}
          submit={async () => {
            const result = await call("analyse_discovery", preview.token);
            analysed(result);
            if ("recommendation" in result) paper.current?.scrollTo(0, 0);
            else
              requestAnimationFrame(() =>
                diagnosisPanel.current?.scrollIntoView({ block: "start" }),
              );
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
        {expanded ? turn.text : (turn.excerpt ?? turn.text)}
        {turn.excerpt && (
          <button className="link" onClick={() => expand(!expanded)}>
            {expanded ? "Show less" : "… Show more"}
          </button>
        )}
      </div>
    </div>
  );
}
