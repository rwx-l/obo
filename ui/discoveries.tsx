import { type ReactNode, useEffect, useRef, useState } from "react";
import {
  Archive,
  ArrowUpRight,
  BookOpen,
  ChevronDown,
  CircleCheck,
  ClipboardCheck,
  FileText,
  History,
  Lightbulb,
  Inbox,
  ListChecks,
  MessagesSquare,
  MoreHorizontal,
  ScanSearch,
  RefreshCw,
  Sparkles,
} from "lucide-react";
import {
  call,
  label,
  type Entry,
  type Fix,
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
import { SkillDraft, InstallDraft } from "./skillDraft";
import type { useVerification } from "./verification";
import { ScheduleAlert } from "./automatic";
import { Dialog, Fold } from "./common";
import { Diff } from "./diff";
import { HarnessCard } from "./harnesses";
import { FixDiscussion } from "./discussion";
import { EvidencePreview, exampleItems } from "./previewEvidence";
import { CurrentAssets, type AssetChoice } from "./currentAssets";
import { ModelPreview, ReviewDetail } from "./review";
import { DiscoveryReview, type ReviewStart } from "./discoveryReview";

type Props = {
  info: Info;
  initialFolder: DiscoveryFolder;
  initialPattern: string;
  configuration: (card: Pattern) => void;
  monitor: ReturnType<typeof useVerification>;
  resume: () => void;
  running: boolean;
  refreshSchedule: () => void;
  open: (ref: string) => void;
  selected: string[];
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

function DiscoverySection({
  title,
  icon: Icon,
  children,
  open,
}: {
  title: string;
  icon: typeof BookOpen;
  children: ReactNode;
  open?: boolean;
}) {
  return (
    <details className="discoverySection" open={open}>
      <summary>
        <span>
          <Icon aria-hidden="true" />
          {title}
        </span>
        <ChevronDown aria-hidden="true" />
      </summary>
      <div className="sectionBody">{children}</div>
    </details>
  );
}

function Options({
  label,
  children,
  trigger,
}: {
  label: string;
  children: ReactNode;
  trigger?: React.RefObject<HTMLButtonElement | null>;
}) {
  const [expanded, expand] = useState(false);
  const local = useRef<HTMLButtonElement>(null);
  const button = trigger ?? local;
  return (
    <div
      className="more"
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) expand(false);
      }}
      onKeyDown={(event) => {
        if (event.key === "Escape") {
          expand(false);
          button.current?.focus();
        }
      }}
    >
      <button
        className="icon"
        ref={button}
        aria-label={label}
        aria-expanded={expanded}
        onClick={() => expand(!expanded)}
      >
        <MoreHorizontal />
      </button>
      {expanded && (
        <div className="tools" onClick={() => expand(false)}>
          {children}
        </div>
      )}
    </div>
  );
}

function DiscoveryOptions({
  batch,
  archive,
  verification,
  recheck,
}: {
  batch: ScanBatch;
  archive: () => void;
  verification: () => void;
  recheck?: () => void;
}) {
  const [history, show] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  return (
    <>
      <Options label="Discovery options" trigger={trigger}>
        <button onClick={verification}>
          <ClipboardCheck /> Verification queue
        </button>
        <button onClick={archive}>
          <Archive /> Archived discoveries
        </button>
        <button onClick={() => show(true)}>
          <History /> Analysis history
        </button>
        {recheck && (
          <button onClick={recheck}>
            <ScanSearch /> Recheck unmatched exchanges
          </button>
        )}
      </Options>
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
              include possible improvements seen in just one conversation.
            </p>
            {batch.runs.map((run, index) => (
              <article className="runEntry" key={index}>
                <div className="row">
                  <strong>{status[run.state]}</strong>
                  <small>{new Date(run.started).toLocaleString()}</small>
                </div>
                {run.trigger_reason && (
                  <div>Automatic · {run.trigger_reason}</div>
                )}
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
  inbox: "Suggested Improvements",
  verify: "Problems encountered",
  archive: "Archived discoveries",
  followup: "Verification queue",
};
export type DiscoveryFolder = "inbox" | "followup" | "resolved";
type Folder = keyof typeof folders;

function folderFor(card: Pattern) {
  return card.bucket === "inbox" ||
    card.bucket === "verify" ||
    card.bucket === "followup"
    ? card.bucket
    : "archive";
}
function cardLabel(card: Pattern) {
  if (card.bucket === "earlier") return "Earlier analysis";
  if (card.bucket === "resolved") return "Resolved";
  if (card.bucket === "dismissed") return "Dismissed";
  return folders[card.bucket];
}

function EmptyFolder({
  folder,
  searching,
  model,
  switchTo,
  counts,
  pending,
}: {
  folder: Folder;
  searching: boolean;
  model: boolean;
  switchTo: (folder: Folder) => void;
  counts: Record<Folder, number>;
  pending: number;
}) {
  function content(): [string, string, "verify"?] {
    if (searching)
      return folder === "followup"
        ? ["No matching fixes", "Try another file or category."]
        : [
            "No matching discoveries",
            "Try another title, category or next step.",
          ];
    switch (folder) {
      case "followup":
        return [
          "Verification queue clear",
          "Obo checks for applied fixes and changes to previously verified files automatically.",
        ];
      case "archive":
        return [
          "No archived discoveries",
          "Resolved, dismissed and earlier discoveries will appear here.",
        ];
      case "verify":
        return [
          "Nothing to review",
          "Uncertain or outdated advice will appear here for a fresh check.",
        ];
      case "inbox":
        if (counts.verify)
          return [
            "No suggested improvements",
            counts.verify === 1
              ? "Check whether one reported problem still happens."
              : `Check whether ${counts.verify} reported problems still happen.`,
            "verify",
          ];
        if (!model)
          return [
            "Connect a model for discovery",
            "Choose a model in Settings. Indexing stays local.",
          ];
        if (pending)
          return [
            "No actionable discoveries",
            "Review pending exchanges for improvements to specs, instructions, skills, harnesses or system prompts.",
          ];
        return [
          "Nothing needs your attention",
          "Confirmed improvements to specs, instructions, skills, harnesses or system prompts will appear here.",
        ];
    }
  }
  const [heading, hint, next] = content();
  return (
    <div className="empty">
      <ScanSearch />
      <h2>{heading}</h2>
      <p>{hint}</p>
      {next && (
        <button className="primary" onClick={() => switchTo(next)}>
          Review discoveries
        </button>
      )}
    </div>
  );
}

function FixRecord({ fix }: { fix: Fix }) {
  return (
    <div className="fixRecord">
      <div>
        <strong>{fix.action}</strong> · {new Date(fix.created).toLocaleString()}
      </div>
      <code>{fix.path}</code>
      {fix.judgment && (
        <>
          <small>{fix.model} · Model judgment without a test</small>
          <p>{fix.note}</p>
          <pre className="plain">{fix.quote}</pre>
        </>
      )}
      {fix.auto_resolved && !fix.judgment && (
        <p>Auto-resolved · {new Date(fix.auto_resolved).toLocaleString()}</p>
      )}
      {fix.missing && <small>Change no longer present</small>}
      {fix.tested && (
        <p>
          {fix.outcome} · {new Date(fix.tested).toLocaleString()} {fix.note}
        </p>
      )}
    </div>
  );
}

function checkLabel(fix: Fix) {
  return fix.review
    ? "File matches · Test needed"
    : "Saved to Library · Test needed";
}

function VerifyChange({
  card,
  detail,
  refresh,
  onDraftClose,
  open,
}: {
  card: Pattern;
  detail: Discovery;
  refresh: () => void;
  onDraftClose: () => void;
  open: Props["open"];
}) {
  const fix = card.fix!;
  const [view, show] = useState(false);
  const [outcome, choose] = useState("");
  const [note, write] = useState("");
  const [busy, wait] = useState(false);
  const [error, warn] = useState("");
  async function submit() {
    wait(true);
    try {
      await call("verify_discovery_fix", card.id, fix.id, outcome, note);
      write("");
      choose("");
      refresh();
    } catch (err) {
      warn(err instanceof Error ? err.message : "Refresh and check the fix.");
      refresh();
    } finally {
      wait(false);
    }
  }
  return (
    <>
      <div className="scroll paper">
        <FixRecord fix={fix} />
        {detail.automatic_review &&
          ["no_change", "needs_context"].includes(
            detail.automatic_review.status ?? "",
          ) && (
            <p className="notice">
              Automatic review left this open. {detail.automatic_review.reason}
            </p>
          )}
        <p className="monitorHint">
          The file matches. Check the result in a fresh session.
        </p>
        {detail.draft?.skill_draft && (
          <button onClick={() => show(true)}>View saved skill</button>
        )}
        {fix.external && (
          <DiscoverySection icon={FileText} title="Detected patch">
            <ExternalPatch id={fix.review!} />
          </DiscoverySection>
        )}
        <DiscoverySection icon={MessagesSquare} title="Supporting evidence">
          {detail.examples.map((e) => (
            <button
              key={e.correction.ref}
              className="link"
              onClick={() => open(e.correction.ref)}
            >
              {e.correction.text}
            </button>
          ))}
        </DiscoverySection>
        <DiscoverySection
          icon={ClipboardCheck}
          title="Record a local test"
          open
        >
          <h3>Check in a fresh session</h3>
          {detail.finding && <p>{detail.finding.observation}</p>}
          <p>
            Repeat the original task and compare the result with the expected
            behavior. Save the result below.
          </p>
          <h3>Follow-up · {fix.outcome}</h3>
          <select
            aria-label="Outcome"
            value={outcome}
            onChange={(e) => choose(e.target.value)}
          >
            <option value="">Choose test result…</option>
            <option value="worked">Worked</option>
            <option value="inconclusive">Inconclusive</option>
            <option value="recurred">Problem recurred</option>
          </select>
          <textarea
            aria-label="Test observation"
            placeholder="Observation"
            value={note}
            onChange={(e) => write(e.target.value)}
          />
          {error && <p role="alert">{error}</p>}

          <button
            className="primary"
            disabled={busy || !outcome || !note.trim()}
            onClick={submit}
          >
            Save outcome
          </button>
        </DiscoverySection>
        {detail.fixes.length > 1 && (
          <DiscoverySection icon={History} title="Earlier changes">
            {detail.fixes.slice(1).map((f) => (
              <FixRecord key={f.id} fix={f} />
            ))}
          </DiscoverySection>
        )}
      </div>
      {view && detail.draft?.skill_draft && detail.skill_path && (
        <InstallDraft
          id={card.id}
          text={detail.draft.skill_draft}
          version={card.version}
          path={detail.skill_path}
          saved
          refresh={onDraftClose}
          close={() => show(false)}
        />
      )}
    </>
  );
}

function ExternalPatch({ id }: { id: string }) {
  const [details, set] = useState<Details>();
  useEffect(() => {
    call("inspect", id).then(set);
  }, [id]);
  return details?.review.diff ? (
    <Diff text={details.review.diff} before={details.review.before} />
  ) : null;
}

function Verification({
  id,
  matches,
  open,
  selected,
  changed,
}: Pick<Props, "open" | "selected"> & {
  id: string;
  matches?: boolean;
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
  }, [id, matches]);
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
  initialFolder,
  initialPattern,
  configuration,
  monitor,
  open,
  selected,
  settings,
  resume,
  running,
  refreshSchedule,
}: Props) {
  const [batch, queue] = useState<ScanBatch>();
  const [review, launch] = useState<{
    start: ReviewStart;
    step?: string;
    detail: Discovery;
    turns: Turn[];
  }>();
  const [selection, choose] = useState<{
    batch: ScanBatch;
    recheck: boolean;
  }>();
  const model = info.config.connection?.model;
  const { snapshot, error: checkError, checking, check } = monitor;
  const cards = snapshot?.cards;
  const fixes = snapshot?.reviews ?? [];
  const [message, announce] = useState("");
  const previousCards = useRef<Pattern[]>([]);
  useEffect(() => {
    if (!cards) return;
    const previous = new Map(
      previousCards.current.map((c) => [c.id, c.bucket]),
    );
    previousCards.current = cards;
    const reopened = cards.filter(
      (c) =>
        c.bucket === "verify" &&
        ["resolved", "followup"].includes(previous.get(c.id) ?? ""),
    );
    const closed = cards.filter(
      (c) =>
        c.bucket === "resolved" &&
        c.fix?.judgment &&
        ["inbox", "followup"].includes(previous.get(c.id) ?? ""),
    );
    if (closed.length)
      announce(
        "Resolved by model judgment. See Metrics → Resolved for the evidence.",
      );
    else if (reopened.length)
      announce("A fix needs another look. See Problems encountered.");
  }, [cards]);
  const beforeScan = useRef<Set<string> | null>(null);
  useEffect(() => {
    if (!message) return;
    const timer = window.setTimeout(() => announce(""), 6000);
    return () => window.clearTimeout(timer);
  }, [message]);
  const [folder, setFolder] = useState<Folder>(
    initialFolder === "resolved" ? "archive" : initialFolder,
  );
  const [resolvedOnly, filterResolved] = useState(initialFolder === "resolved");
  const [query, search] = useState("");
  const follow = useRef(initialPattern);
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
          (e.name + " " + e.classification + " " + e.outcome)
            .toLocaleLowerCase()
            .includes(needle),
        )
      : [];
  const fix =
    matchingFixes.find((e) => e.id === current) ??
    (cards?.some((c) => c.id === current && c.bucket === "followup")
      ? undefined
      : matchingFixes[0]);
  const filtered = cards?.filter(
    (c) =>
      folderFor(c) === folder &&
      (!resolvedOnly || c.bucket === "resolved") &&
      (
        c.title +
        " " +
        (c.classification ?? "") +
        " " +
        c.reason +
        " " +
        (c.fix?.path ?? "") +
        " " +
        (c.action ?? c.previous_action ?? "") +
        (folder === "archive" ? " " + cardLabel(c) : "")
      )
        .toLocaleLowerCase()
        .includes(needle),
  );
  function switchTo(next: Folder, id = "") {
    filterResolved(false);
    setFolder(next);
    search("");
    select(id);
  }
  const card = fix
    ? undefined
    : filtered?.find((c) => c.id === current) || filtered?.[0];
  const key = card?.id;
  const dismissed = card?.bucket === "dismissed";
  const resolved = card?.bucket === "resolved";
  async function dismiss() {
    if (!card) return;
    await call("dismiss_discovery", card.id, !dismissed);
    bump((n) => n + 1);
  }
  async function reopen() {
    if (!card) return;
    await call("resolve_discovery", card.id, card.version, false);
    follow.current = card.id;
    bump((n) => n + 1);
  }
  async function decide(action?: string) {
    if (!card) return;
    if (action) {
      await call(
        "confirm_discovery",
        card.id,
        card.version,
        action,
        card.action,
      );
    } else {
      await call("resolve_discovery", card.id, card.version, false);
    }
    follow.current = card.id;
    bump((n) => n + 1);
  }
  useEffect(() => {
    let active = true;
    Promise.all([call("scan_batch"), check()]).then(([next, result]) => {
      if (!active) return;
      queue(next);
      if (!result) return;
      const rows = result.cards;
      const previous = beforeScan.current;
      beforeScan.current = null;
      if (previous && next.runs[0]?.state === "complete") {
        const added = rows.filter((row) => !previous.has(row.id));
        announce(outcome(next.runs[0].completed, added.length));
        const first =
          added.find((row) => row.bucket === "inbox") ??
          added.find((row) => row.bucket === "verify");
        if (first) switchTo(folderFor(first), first.id);
      }
      const updated = rows.find((c) => c.id === follow.current);
      if (updated) switchTo(folderFor(updated), updated.id);
      follow.current = "";
    });
    return () => {
      active = false;
    };
  }, [info, revision, check]);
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
  }, [key, info, revision, card?.version, card?.bucket, card?.fix?.id]);
  const renderHeader = (tools?: ReactNode) =>
    card && (
      <header>
        <div>
          <div className="eyebrow">
            {folder === "inbox" ? (
              card.classification
            ) : (
              <>
                {cardLabel(card)} · {card.count}{" "}
                {card.count === 1 ? "conversation" : "conversations"}
              </>
            )}
          </div>
          <h2>{card.title}</h2>
          {card.target &&
            (card.bucket === "verify" || card.bucket === "inbox") && (
              <button
                className="link discoveryTarget"
                title="Find this target in the Library"
                onClick={() => configuration(card)}
              >
                Target · {card.target} <ArrowUpRight aria-hidden="true" />
              </button>
            )}
        </div>
        <div className={tools ? "actions inboxActions" : "discoveryActions"}>
          {resolved && <button onClick={reopen}>Reopen</button>}
          {card.fix?.outcome === "recurred" && (
            <button onClick={reopen}>Test again</button>
          )}
          {tools ? (
            <Options key={card.id} label="More actions">
              {tools}
              {card.classification && (
                <button onClick={() => configuration(card)}>
                  Browse Library
                </button>
              )}
              {folder === "inbox" && (
                <button onClick={() => decide()}>
                  Move back to Problems encountered
                </button>
              )}
              <button onClick={dismiss}>Dismiss pattern</button>
            </Options>
          ) : (
            !resolved &&
            folder !== "inbox" &&
            folder !== "verify" && (
              <button className="link" onClick={dismiss}>
                {dismissed ? "Restore pattern" : "Dismiss pattern"}
              </button>
            )
          )}
        </div>
      </header>
    );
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
                verification={() => switchTo("followup")}
                recheck={
                  model && !running && batch.scanned
                    ? async () => {
                        const missed = await call("scan_batch", 0, true);
                        if (missed.pending)
                          choose({ batch: missed, recheck: true });
                        else announce("No unmatched exchanges to recheck.");
                      }
                    : undefined
                }
              />
            )}
          </div>
          <div className="scanQueue">
            <ScheduleAlert info={info} resume={resume} running={running} />
            {last &&
              last.state !== "complete" &&
              !info.schedule_status?.paused && (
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
                  disabled={running}
                  onClick={() => {
                    announce("");
                    choose({ batch, recheck: false });
                  }}
                >
                  Review {batch.pending} pending{" "}
                  {batch.pending === 1 ? "exchange" : "exchanges"}
                </button>
              )
            )}
          </div>
          <div className="discoveryFolders">
            {folderButton("inbox", Inbox)}
            {folderButton("verify", ListChecks)}
            {(folder === "archive" || folder === "followup") && (
              <div className="eyebrow">
                {resolvedOnly ? "Resolved" : folders[folder]}
              </div>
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
                <span className="badge">
                  {entry.matches ? "Test needed" : "File changed"}
                </span>
              </span>
              <strong className="snippet">{entry.name}</strong>
              <small>
                {entry.classification} · {entry.outcome}
              </small>
            </button>
          ))}
          {filtered?.map((c) => (
            <button
              key={c.id}
              onClick={() => select(c.id)}
              className={"result " + (c.id === card?.id ? "active" : "")}
            >
              <span className="row">
                <small>
                  {c.count} {c.count === 1 ? "conversation" : "conversations"}
                </small>
                {folder === "archive" && (
                  <span className="badge">{cardLabel(c)}</span>
                )}
              </span>
              <strong className="snippet">{c.title}</strong>
              {folder === "verify" && (
                <small>{c.classification ?? "Category undetermined"}</small>
              )}
              {folder === "followup" && (
                <small>{c.fix && checkLabel(c.fix)}</small>
              )}
            </button>
          ))}
        </div>
      </aside>
      <main>
        {(folder === "followup" || (!cards && checkError)) && (
          <div className="verificationBar">
            <div>
              <strong>
                {checkError ? "Verification delayed" : "Automatic verification"}
              </strong>
              {checkError ? (
                <small role="alert">{checkError} Retrying in one minute.</small>
              ) : (
                <small>
                  Local files · Every minute
                  {snapshot &&
                    " · Last checked " +
                      new Date(snapshot.checked).toLocaleTimeString()}
                </small>
              )}
            </div>
            <button disabled={checking} onClick={() => check()}>
              <RefreshCw /> {checking ? "Checking…" : "Check now"}
            </button>
          </div>
        )}
        {message && (
          <div className="scanOutcome" role="status">
            <CircleCheck /> {message}
          </div>
        )}
        {!cards ? (
          <div className="empty">
            {checkError
              ? "Waiting to retry verification."
              : "Checking local history…"}
          </div>
        ) : fix ? (
          <Verification
            key={fix.id}
            matches={fix.matches}
            id={fix.id}
            open={open}
            selected={selected}
            changed={() => bump((n) => n + 1)}
          />
        ) : card?.bucket === "followup" &&
          card.fix?.review &&
          !card.fix.external ? (
          <Verification
            key={card.fix.id}
            id={card.fix.review}
            open={open}
            selected={selected}
            changed={() => bump((n) => n + 1)}
          />
        ) : !card ? (
          resolvedOnly && !needle ? (
            <div className="empty">
              <CircleCheck />
              <h2>No resolved discoveries</h2>
            </div>
          ) : (
            <EmptyFolder
              folder={folder}
              searching={!!needle}
              pending={batch?.pending ?? 0}
              counts={counts}
              model={!!model}
              switchTo={switchTo}
            />
          )
        ) : detail?.id !== card.id ? (
          renderHeader()
        ) : card.bucket === "followup" && card.fix ? (
          <>
            {renderHeader()}
            <VerifyChange
              key={card.fix.id}
              card={card}
              detail={detail}
              open={open}
              refresh={() => bump((n) => n + 1)}
              onDraftClose={() => {
                follow.current = card.id;
                bump((n) => n + 1);
              }}
            />
          </>
        ) : (
          <Evidence
            configuration={configuration}
            renderHeader={renderHeader}
            settings={settings}
            automatic={info.config.schedule?.review}
            key={detail.id + detail.version + card.bucket}
            detail={detail}
            refresh={() => bump((n) => n + 1)}
            connection={info.config.connection}
            card={card}
            decide={decide}
            dismiss={dismiss}
            installed={() => {
              follow.current = card.id;
              bump((n) => n + 1);
            }}
            review={async (start, turns, reload) => {
              launch({
                start,
                turns,
                step: card.action ?? undefined,
                detail: reload ? await call("discovery", detail.id) : detail,
              });
            }}
            open={open}
            analysed={(result) => {
              if (!result) {
                announce(
                  "No improvement found in the examples. Saved results are unchanged.",
                );
                return;
              }
              follow.current = card.id;
              show(
                "recommendation" in result
                  ? { ...detail, assessment: result, assessment_attempt: null }
                  : { ...detail, diagnosis: result },
              );
              bump((n) => n + 1);
            }}
          />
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
      {selection && (
        <Scan
          initial={selection.batch}
          recheck={selection.recheck}
          failed={() => bump((n) => n + 1)}
          subscription={info.config.connection?.provider === "codex"}
          close={() => choose(undefined)}
          done={() => {
            beforeScan.current = new Set(cards?.map((c) => c.id));
            refreshSchedule();
            choose(undefined);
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
  recheck,
  failed,
  subscription,
  close,
  done,
}: {
  initial: ScanBatch;
  recheck: boolean;
  failed: () => void;
  subscription: boolean;
  close: () => void;
  done: () => void;
}) {
  const [batch, setBatch] = useState(initial);
  const [error, warn] = useState("");
  const [offset, move] = useState(0);
  const [refs, select] = useState<string[]>(recheck ? [] : initial.refs);
  const [prior, compare] = useState(true);
  const [assets, selectAssets] = useState<AssetChoice[]>([]);
  const [preview, confirm] = useState<Preview>();
  const [busy, wait] = useState(false);
  async function page(start: number) {
    wait(true);
    try {
      const next = await call("scan_batch", start, recheck);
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
      const all = !recheck && refs.length === batch.pending;
      const result = await call(
        "preview_scan",
        refs,
        prior,
        all,
        recheck,
        assets,
      );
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
            const remaining = await call("scan_batch", 0, recheck);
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
            select(
              refs
                .slice(recheck && run?.state === "failed" ? run.completed : 0)
                .filter((ref) => pending.has(ref)),
            );
            setBatch(remaining);
            move(0);
          }
        }}
      />
    );
  return (
    <Dialog
      title={
        recheck ? "Recheck unmatched exchanges" : "Review pending exchanges"
      }
      close={busy ? undefined : close}
    >
      {error && (
        <div role="alert" className="notice scanWarning">
          {error} Review your selection before trying again.
        </div>
      )}
      <div className="pad scroll">
        <p>
          {recheck
            ? "These exchanges previously returned no patterns. Select related requests to analyse together. Rechecking uses your model again."
            : "Obo looks for recurring improvements. Multiple requests in one conversation can support a new skill proposal."}{" "}
          The preview includes your original request. Nothing is sent until you
          choose Analyse.
        </p>
        <small>
          Select all covers every page
          {!recheck && " and checks for new exchanges before preview"}. Long
          messages are shortened. Requests include Obo’s menu layout.
        </small>
        <CurrentAssets selected={assets} change={selectAssets} busy={busy} />
        {assets.length > 0 && (
          <small>
            Selected assets are included in every batch of this scan.
          </small>
        )}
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
              {recheck ? "unmatched" : "pending"}
            </small>
            <button
              disabled={busy || offset + batch.size >= batch.pending}
              onClick={() => page(offset + batch.size)}
            >
              Older
            </button>
          </div>
        )}
        {batch.scanned > 0 && batch.previous_limit > 0 && (
          <label>
            <input
              type="checkbox"
              checked={prior}
              disabled={busy}
              onChange={(e) => compare(e.target.checked)}
            />
            Compare with up to {batch.previous_limit} pattern titles from
            earlier runs
          </label>
        )}
        {batch.items.map(({ ref, session, stamp, reply, text }) => (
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
            <span className="scanExchange">
              <time dateTime={stamp} title={session}>
                {new Date(stamp).toLocaleString()}
              </time>
              <strong className="assistant">Codex</strong>
              <span>{reply}</span>
              <strong className="user">You</strong>
              <span>{text}</span>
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

function Reasoning({
  report,
  includeAdvice,
}: {
  report: DiscoveryAssessment;
  includeAdvice: boolean;
}) {
  return (
    <>
      <small>Model assessment · {report.status}</small>
      {includeAdvice && (
        <>
          <h3>Recommendation</h3>
          <p>{report.recommendation}</p>
        </>
      )}
      <h3>Reasoning</h3>
      <p>{report.reasoning}</p>
      <h3>Exceptions and uncertainty</h3>
      <p>{report.exceptions}</p>
      {includeAdvice && (
        <>
          <h3>Suggested check</h3>
          <p>{report.next_step}</p>
        </>
      )}
    </>
  );
}

function assetKind(report: DiscoveryAssessment) {
  return report.classification.replace(/ improvement$/, "").toLowerCase();
}

function InboxSummary({
  card,
  finding,
  report,
  save,
  children,
}: {
  card: Pattern;
  finding: Discovery["finding"];
  report?: DiscoveryAssessment;
  save: (next: string) => Promise<void>;
  children: ReactNode;
}) {
  const [draft, edit] = useState<string>();
  const [busy, wait] = useState(false);
  async function submit() {
    if (!draft?.trim() || busy) return;
    wait(true);
    try {
      await save(draft.trim());
      edit(undefined);
    } finally {
      wait(false);
    }
  }
  return (
    <section className="inboxStep" aria-label="Confirmed improvement">
      {report && finding && (
        <>
          <h3>{report.new_asset ? "New " + assetKind(report) : "Problem"}</h3>
          <p className="plain">{finding.observation}</p>
        </>
      )}
      <div className="nextStep">
        <div className="row">
          <h3>Recommended change</h3>
          {draft === undefined && card.classification && (
            <button
              className="link"
              aria-label="Edit next step"
              onClick={() => edit(card.action ?? "")}
            >
              Edit
            </button>
          )}
        </div>
        {draft === undefined ? (
          <p className="plain">{card.action}</p>
        ) : (
          <>
            <textarea
              autoFocus
              aria-label="Next action"
              rows={4}
              disabled={busy}
              value={draft}
              maxLength={2000}
              onChange={(e) => edit(e.target.value)}
            />
            <small>
              Automatic review shares the saved step with your model when
              enabled.
            </small>
            <div className="actions">
              <button
                className="primary"
                disabled={busy || !draft.trim() || draft.length > 2000}
                onClick={submit}
              >
                Save next step
              </button>
              <button disabled={busy} onClick={() => edit(undefined)}>
                Cancel
              </button>
            </div>
          </>
        )}
      </div>
      {draft === undefined && (
        <div className="actions inboxChoices">{children}</div>
      )}
    </section>
  );
}

function NextAction({
  decide,
  initial,
  label = "Still an issue",
  children,
  actions,
}: {
  decide: (action: string) => Promise<void>;
  initial: string | null;
  label?: string;
  children: ReactNode;
  actions?: ReactNode;
}) {
  const [step, setStep] = useState<string>();
  if (step === undefined)
    return (
      <>
        {children}
        <div className="actions">
          {initial !== null && (
            <button onClick={() => setStep(initial)}>{label}</button>
          )}
          {actions}
        </div>
      </>
    );
  return (
    <>
      <label>
        Next action
        <textarea
          autoFocus
          placeholder="Describe the change you confirmed is needed."
          value={step}
          maxLength={2000}
          onChange={(e) => setStep(e.target.value)}
        />
      </label>
      <small>
        {step.length > 2000
          ? "Shorten the next step to 2,000 characters."
          : "Saved locally. This won’t change any project files."}
      </small>
      <div className="actions">
        <button
          className="primary"
          disabled={!step.trim() || step.length > 2000}
          onClick={() => decide(step.trim())}
        >
          Move to Suggested Improvements
        </button>
        <button onClick={() => setStep(undefined)}>Cancel</button>
      </div>
    </>
  );
}

function Assessment({
  children,
  installed,
  report,
  card,
  decide,
}: {
  installed: boolean;
  children?: ReactNode;
  report: DiscoveryAssessment;
  card?: Pattern;
  decide: (action?: string) => Promise<void>;
}) {
  const cited = report.citations.length;

  return (
    <section className="discoveryAssessment" aria-label="Discovery assessment">
      <div className="row">
        <span className="badge">{report.classification}</span>
        <small>
          {report.model} · {report.created.slice(0, 10)} · Based on {cited}{" "}
          {cited === 1 ? "exchange" : "exchanges"}
        </small>
      </div>
      {report.matched && (
        <small className="matchNote">
          The model matched an earlier pattern by title. It saw only the
          excerpts in this request.
        </small>
      )}
      {card && (
        <>
          <h3>
            {report.new_asset
              ? "New " + assetKind(report)
              : "Recommended change"}
          </h3>
          <p>{report.recommendation}</p>
        </>
      )}
      {children}
      {card && !installed && (
        <div className="advice">
          <NextAction
            decide={decide}
            initial={
              card.previous_action ??
              (report.new_asset || report.status === "Needs review"
                ? report.recommendation
                : "")
            }
            label={
              report.new_asset
                ? "Plan this " + assetKind(report)
                : "Still an issue"
            }
          >
            <h3>Next action</h3>
            <small>{card.reason}</small>
            <p>{report.next_step}</p>
          </NextAction>
        </div>
      )}
      <DiscoverySection
        icon={Lightbulb}
        title={
          card?.bucket === "verify"
            ? "Reasoning and uncertainty"
            : "Recommendation and reasoning"
        }
      >
        <Reasoning report={report} includeAdvice={card?.bucket !== "verify"} />
      </DiscoverySection>
    </section>
  );
}

function Evidence({
  automatic,
  settings,
  configuration,
  renderHeader,
  detail,
  refresh,
  decide,
  dismiss,
  installed,
  connection,
  card,
  review,
  open,
  analysed,
}: {
  configuration: Props["configuration"];
  renderHeader: (tools?: ReactNode) => ReactNode;
  settings: Props["settings"];
  automatic?: string;
  detail: Discovery;
  refresh: () => void;
  installed: () => void;
  dismiss: () => Promise<void>;
  decide: (action?: string) => Promise<void>;
  connection: Info["config"]["connection"];
  card: Pattern;
  review: (
    start: ReviewStart,
    turns: Turn[],
    reload?: boolean,
  ) => Promise<void>;
  open: Props["open"];
  analysed: (result: DiscoveryAssessment | Discovery["diagnosis"]) => void;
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
  const archived = folderFor(card) === "archive";
  const verify = card.bucket === "verify";
  const inbox = card.bucket === "inbox";
  const [draftOpen, showDraft] = useState(false);
  const [preview, confirm] = useState<"assessment" | "diagnosis" | "draft">();
  const [preparing, wait] = useState(false);
  const { assessment, diagnosis, examples } = detail;
  const [minimum, maximum] = detail.assessment_limits;
  const paper = useRef<HTMLDivElement>(null);
  const [citation, showCitation] =
    useState<Omit<Discovery["examples"][number], "skills">>();
  const diagnosisPanel = useRef<HTMLElement>(null);
  const [failure, setFailure] = useState<string>();
  const attempt = detail.assessment_attempt;
  const error = failure ?? attempt?.error;
  const changed = assessment?.version !== detail.version;
  const earlier = changed || !!attempt || !!failure;
  const additionalCitations =
    assessment?.citations.filter(
      (ref) => !examples.some((item) => item.correction.ref === ref),
    ) ?? [];
  const skills = new Map<
    string,
    {
      name: string;
      count: number;
      managed: boolean;
      absolute?: string;
      focus: string;
    }
  >();
  for (const example of examples) {
    for (const skill of example.skills) {
      skills.set(skill.id, {
        ...skill,
        focus: example.reply.ref,
        count: (skills.get(skill.id)?.count || 0) + 1,
      });
    }
  }
  const fileKind =
    card.classification && card.classification !== "Skill improvement"
      ? card.classification.replace(" improvement", "").toLowerCase()
      : "";
  const newAsset = !changed && assessment?.new_asset;
  const availableFiles = detail.files.filter((f) => !f.missing);
  async function attach() {
    wait(true);
    try {
      const id = await call("attach_file", detail.id, detail.version);
      if (id) {
        refresh();
        await review({ target: id }, turns, true);
      }
    } finally {
      wait(false);
    }
  }
  const targets = [...skills].filter(([, s]) => s.managed);
  const target = !card.target && targets.length === 1 ? targets[0][0] : "";
  // Adjacent exchanges share a turn between the follow-up and the next request.
  const turns = Array.from(
    new Map(
      examples
        .flatMap((e) => [e.request, e.reply, e.correction])
        .map((turn) => [turn.ref, turn]),
    ).values(),
  );
  const harness = !newAsset && fileKind === "harness" && (
    <HarnessCard
      browse={() => configuration(card)}
      detail={detail}
      archived={archived}
      refresh={refresh}
      choose={attach}
      review={(id) => review({ target: id }, turns, true)}
    />
  );
  const report = assessment && (
    <Assessment
      key={assessment.created}
      installed={!!detail.installed_draft}
      report={assessment}
      card={!earlier && verify ? card : undefined}
      decide={decide}
    >
      {!earlier && verify && harness}
    </Assessment>
  );
  const finding = diagnosis && (
    <section ref={diagnosisPanel} className="diagnosis">
      <small>
        {diagnosis.classification && `${diagnosis.classification} · `}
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
  const oldDiagnosis =
    diagnosis &&
    (!diagnosis.classification || diagnosis.version !== detail.version);
  const needsAssessment = card.bucket === "earlier" || (!archived && earlier);
  const manual = verify && assessment && !detail.installed_draft;
  const assessmentLimit = !connection?.model
    ? "Connect a model in Settings to assess the examples."
    : examples.length < minimum
      ? `An assessment needs at least ${minimum === 2 ? "two" : minimum} examples.`
      : "";
  const assessButton = (
    <button
      className={needsAssessment && !attempt ? "primary" : ""}
      title={assessmentLimit || "Preview a request to replace this assessment."}
      disabled={!!assessmentLimit || preparing}
      onClick={() => confirm("assessment")}
    >
      {needsAssessment ? (
        <>
          <Sparkles /> Preview assessment
        </>
      ) : (
        "Reassess discovery…"
      )}
    </button>
  );
  const assessmentPrompt = (needsAssessment || attempt || failure) && (
    <section className="assessmentPrompt" aria-label="Assessment status">
      <NextAction
        key={failure ?? attempt?.created}
        decide={decide}
        initial={manual ? (card.previous_action ?? "") : null}
        actions={
          <>
            {verify && <button onClick={dismiss}>Dismiss pattern</button>}
            {needsAssessment && assessButton}
          </>
        }
      >
        <h3>
          {error
            ? "Assessment failed"
            : attempt
              ? "No improvement found"
              : assessment
                ? "Update this assessment"
                : "Assess this discovery"}
        </h3>
        {attempt && !failure && (
          <small>{new Date(attempt.created).toLocaleString()}</small>
        )}
        {error ? (
          <p role="alert">{error}</p>
        ) : attempt ? (
          <p>
            The model found no improvement in the selected examples.
            {assessment && " Your earlier assessment is still available below."}
          </p>
        ) : null}
        {manual && (
          <p>
            {!attempt && !failure && "The earlier assessment is out of date. "}
            Choose <strong>Still an issue</strong> to enter your own next step
            without reassessing.
          </p>
        )}
        {needsAssessment && assessmentLimit && <p>{assessmentLimit}</p>}
        {!manual && !attempt && !failure && !assessmentLimit && (
          <p>Assess the conversation examples. Project files stay local.</p>
        )}
      </NextAction>
    </section>
  );
  const sourcesPanel = fileKind ? (
    <section className="patternSummary" aria-label="Review files">
      <div className="row">
        <b>
          <BookOpen /> Attached files
        </b>
        {!archived && (
          <button
            className="link"
            disabled={preparing || !turns.length}
            onClick={attach}
          >
            Attach another file
          </button>
        )}
      </div>
      {detail.files.map((file) => (
        <div className="rule" key={file.id}>
          <code>{file.absolute}</code>
          {file.missing ? (
            <small>Unavailable. Check the file or choose it again.</small>
          ) : file.passage ? (
            <>
              <small>Matching passage · L{file.line}</small>
              <pre>{file.passage}</pre>
              {file.context !== file.passage.trim() && (
                <Fold title="Surrounding lines">
                  <pre>{file.context}</pre>
                </Fold>
              )}
            </>
          ) : (
            <small>
              No shared words with the examples. Check the file before review.
            </small>
          )}
          {!archived && (
            <div className="actions">
              {!file.missing && (
                <button
                  disabled={!turns.length}
                  onClick={() => review({ target: file.id }, turns)}
                >
                  Review {file.name}
                </button>
              )}
              <button
                className="link"
                onClick={async () => {
                  await call("detach_file", detail.id, file.id);
                  refresh();
                }}
              >
                Detach
              </button>
            </div>
          )}
        </div>
      ))}
      {!archived && (
        <small>
          Detaching keeps saved reviews. Reattach the same file to apply or undo
          a change.
        </small>
      )}
    </section>
  ) : (
    <section className="patternSummary" aria-label="Current skill instructions">
      <b>
        <BookOpen />
        Skills seen in these examples
      </b>
      <div className="observed">
        {[...skills].map(([id, s]) => (
          <div key={id}>
            <span className="badge">
              {s.name} · {s.count} of {examples.length}
              {s.managed ? "" : " · Read only"}
            </span>
          </div>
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
        Matches use shared words. Current instructions can differ from the ones
        Codex saw. A read alone doesn’t establish the cause.
      </small>
    </section>
  );
  const related = fileKind !== "harness" &&
    !detail.draft &&
    (fileKind ? detail.files.length > 0 : skills.size > 0) && (
      <DiscoverySection
        icon={fileKind ? FileText : BookOpen}
        title={fileKind ? "Review files" : "Related skills"}
      >
        {sourcesPanel}
      </DiscoverySection>
    );
  const scanFinding = detail.finding && (
    <section className="discoveryAssessment" aria-label="Scan finding">
      <h3>Observation</h3>
      <p>{detail.finding.observation}</p>
      {detail.finding.expected_behavior && (
        <>
          <h3>Expected behavior</h3>
          <p>{detail.finding.expected_behavior}</p>
        </>
      )}
    </section>
  );
  const evidenceContent = (
    <DiscoverySection title="Supporting evidence" icon={MessagesSquare}>
      {inbox && scanFinding}
      <div className="inboxEvidence">
        {examples.length < count && (
          <small>Showing the latest {examples.length} examples.</small>
        )}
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
                <strong>
                  {correction.stamp.slice(0, 10)} ·{" "}
                  {correction.session.slice(0, 12)}
                </strong>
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
                </div>
              ))}
              <Excerpt turn={reply} label="Codex" />
              <Excerpt turn={correction} label="Follow-up" />
            </article>
          );
        })}
      </div>
    </DiscoverySection>
  );
  const reviews = (
    <section className="linkedReviews" aria-label="Reviews and verification">
      {!inbox && <strong>Reviews and verification</strong>}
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
  );
  const skillDraft = !changed && detail.draft?.skill_draft;
  const draftAction = detail.can_draft ? (
    <button
      className="primary"
      disabled={!connection?.model || preparing}
      onClick={() => confirm("draft")}
      title={
        connection?.model
          ? "Preview a separate request to draft SKILL.md."
          : "Connect a model in Settings to draft a skill."
      }
    >
      Draft skill…
    </button>
  ) : (
    skillDraft && (
      <button className="primary" onClick={() => showDraft(true)}>
        {detail.installed_draft ? "View saved skill" : "Review and save"}
      </button>
    )
  );
  const reviewTarget = newAsset ? (
    <button onClick={() => configuration(card)}>
      Check existing{" "}
      {fileKind === "harness" ? "harnesses" : (fileKind || "skill") + "s"}
    </button>
  ) : (
    !harness && (
      <button
        className={inbox && !skillDraft ? "primary" : ""}
        disabled={!turns.length || preparing}
        onClick={() => {
          if (!fileKind) return review({ target }, turns);
          if (!availableFiles.length) return attach();
          const candidates = card.target
            ? availableFiles.filter((file) => file.name === card.target)
            : availableFiles;
          return review(
            { target: candidates.length === 1 ? candidates[0].id : "" },
            turns,
          );
        }}
      >
        {inbox
          ? fileKind === "instruction"
            ? "Review instructions"
            : "Review " + (fileKind || "skill")
          : fileKind
            ? (availableFiles.length ? "Review" : "Choose") +
              " " +
              fileKind +
              " file"
            : target
              ? "Review skill"
              : "Choose skill"}
      </button>
    )
  );
  const latest = detail.automatic_review;
  const entry = entries.find((e) => e.id === latest?.review);
  const discussButton = (
    <button
      className={inbox || draftAction ? "" : "primary"}
      disabled={!examples.length || preparing}
      onClick={() => discuss(true)}
    >
      <MessagesSquare /> Discuss fix
    </button>
  );
  return (
    <>
      {renderHeader(
        !archived && (
          <>
            {!needsAssessment && assessButton}
            <button
              title="Preview a separate diagnosis without changing the recommendation."
              disabled={!examples.length || !connection?.model || preparing}
              onClick={() => confirm("diagnosis")}
            >
              Diagnose separately…
            </button>
          </>
        ),
      )}
      <div className="scroll paper" ref={paper}>
        {inbox && (
          <InboxSummary
            key={card.action}
            card={card}
            finding={detail.finding}
            report={changed ? undefined : (assessment ?? undefined)}
            save={decide}
          >
            {draftAction || reviewTarget}
            {discussButton}
          </InboxSummary>
        )}
        {inbox && (
          <section className="assessmentPrompt" aria-label="Automatic review">
            <h3>Automatic review</h3>
            {latest ? (
              <>
                {latest.path && (
                  <small>
                    {latest.path}
                    {latest.lines && " · Lines " + latest.lines.join("–")}
                  </small>
                )}
                <p>{latest.reason}</p>
                {entry && (
                  <button
                    className={
                      entry.status === "proposed" || entry.status === "accepted"
                        ? "primary"
                        : ""
                    }
                    onClick={() => review({ saved: entry.id }, [])}
                  >
                    {entry.status === "proposed"
                      ? "Review proposal"
                      : entry.status === "accepted"
                        ? "Review accepted edit"
                        : "View review · " + label(entry.status)}
                  </button>
                )}
              </>
            ) : automatic && automatic !== "off" ? (
              <p>
                Obo will look for a matching file on the next available
                automatic check. Any edit needs your approval.
              </p>
            ) : (
              <p>
                Off for this project.{" "}
                <button className="link" onClick={settings}>
                  Set up automatic review
                </button>
              </p>
            )}
          </section>
        )}
        {assessmentPrompt}
        {card.reason && (archived || (verify && detail.fixes.length > 0)) && (
          <div className={verify ? "notice" : "resolution"}>
            <strong>{cardLabel(card)}</strong> · {card.reason}
          </div>
        )}
        {detail.fixes.length > 0 && (
          <DiscoverySection icon={History} title="Fix history" open={archived}>
            {detail.fixes.map((f) => (
              <FixRecord key={f.id} fix={f} />
            ))}
          </DiscoverySection>
        )}
        {!inbox && scanFinding}
        {!earlier && verify ? report : harness}
        {!earlier && verify && skillDraft && (
          <SkillDraft id={detail.id} text={skillDraft} />
        )}
        {!inbox && evidenceContent}
        {card.previous_action && (
          <DiscoverySection icon={FileText} title="Your previous next step">
            <p>{card.previous_action}</p>
          </DiscoverySection>
        )}
        {!inbox && entries.length > 0 && reviews}
        {!archived && oldDiagnosis && (
          <p className="notice">
            Earlier advice may be outdated. Check the current examples.
          </p>
        )}
        {(earlier || archived) && assessment && (
          <DiscoverySection icon={History} title="Earlier assessment">
            {report}
            {detail.draft && (
              <SkillDraft id={detail.id} text={detail.draft.skill_draft} />
            )}
          </DiscoverySection>
        )}
        {diagnosis && (oldDiagnosis || archived || inbox) ? (
          <DiscoverySection
            icon={History}
            title={oldDiagnosis || archived ? "Earlier diagnosis" : "Diagnosis"}
          >
            {finding}
          </DiscoverySection>
        ) : (
          finding
        )}
        {inbox ? (
          <div className="inboxDetails">
            {evidenceContent}
            {assessment && !earlier && (
              <DiscoverySection
                icon={Lightbulb}
                title="Reasoning and exceptions"
              >
                <div className="discoveryAssessment">
                  <small>{card.reason}</small>
                  <small>
                    {assessment.model} · {assessment.created.slice(0, 10)} ·{" "}
                    {assessment.citations.length} cited
                  </small>
                  {assessment.matched && (
                    <p>
                      The model matched an earlier title using only the latest
                      excerpts.
                    </p>
                  )}
                  <Reasoning report={assessment} includeAdvice />
                </div>
              </DiscoverySection>
            )}
            {related}
            {entries.length > 0 && (
              <DiscoverySection
                icon={History}
                title={`Review history · ${entries.length}`}
              >
                {reviews}
              </DiscoverySection>
            )}
          </div>
        ) : (
          related
        )}
      </div>
      {!archived && !inbox && (
        <footer>
          {card.classification && (draftAction || reviewTarget)}
          {discussButton}
        </footer>
      )}
      {draftOpen && skillDraft && detail.skill_path && (
        <InstallDraft
          key={skillDraft}
          id={detail.id}
          text={skillDraft}
          version={detail.version}
          path={detail.skill_path}
          saved={!!detail.installed_draft}
          refresh={installed}
          close={() => showDraft(false)}
        />
      )}
      {chat && (
        <FixDiscussion
          title={title}
          pattern={detail.id}
          step={card.action ?? undefined}
          examples={examples}
          connection={connection}
          close={() => discuss(false)}
        />
      )}
      {preview && (
        <EvidencePreview
          items={exampleItems(
            examples.slice(
              0,
              preview === "assessment"
                ? maximum
                : preview === "diagnosis"
                  ? detail.diagnosis_limits[1]
                  : examples.length,
            ),
          )}
          minimum={
            preview === "diagnosis" ? 1 : preview === "assessment" ? minimum : 2
          }
          allowAssets={preview !== "draft"}
          build={(refs, assets) =>
            preview === "draft"
              ? call("preview_skill_draft", detail.id, refs)
              : call(
                  "preview_discovery",
                  detail.id,
                  refs,
                  preview === "assessment",
                  assets,
                )
          }
          subscription={connection?.provider === "codex"}
          close={() => confirm(undefined)}
          submit={async (token) => {
            if (preview === "draft") {
              await call("generate_skill_draft", token);
              refresh();
              paper.current?.scrollTo(0, 0);
              return;
            }
            if (preview === "assessment") {
              setFailure(undefined);
              try {
                const result = await call("analyse_discovery", token);
                if (result) analysed(result);
                else refresh();
              } catch (err) {
                setFailure(
                  err instanceof Error
                    ? err.message
                    : "Review the request and try again.",
                );
                refresh();
              }
              paper.current?.scrollTo(0, 0);
              return;
            }
            const result = await call("analyse_discovery", token);
            analysed(result);
            if (!result) return;
            requestAnimationFrame(() => {
              const panel = diagnosisPanel.current;
              const fold = panel?.closest("details");
              if (fold) fold.open = true;
              panel?.scrollIntoView({ block: "start" });
            });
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
