import { useEffect, useRef, useState } from "react";
import {
  Check,
  ExternalLink,
  Copy,
  Download,
  GitBranch,
  CloudUpload,
  Undo2,
  Redo2,
  ListChecks,
  ChevronRight,
} from "lucide-react";
import {
  call,
  type Fix,
  type SkillCommit,
  type SkillInstall,
  type SkillScope,
  type SkillDestinations,
} from "./api";
import { Dialog } from "./common";
import { Diff } from "./diff";

type DraftProps = { id: string; text: string };
type Destination = SkillDestinations["choices"][number];
export type GitReview = { target: Destination; git: SkillCommit };

function pendingPush(fix?: Fix) {
  return (
    fix?.action === "Committed" &&
    fix.commit &&
    fix.remote_id &&
    !fix.published &&
    !fix.pushed
  );
}

export function pushStatus(fix: Fix) {
  const commit = fix.commit?.slice(0, 8);
  if (!fix.push_requested) {
    return {
      title: "Commit ready to push",
      message: `Review and push ${commit} to publish this skill.`,
    };
  }
  if (fix.message?.includes("Git could not sign in")) {
    return {
      title: "Push failed",
      message: `HTTPS sign-in failed. Commit ${commit} is safe locally. Retry with your SSH key or Git credential helper.`,
    };
  }
  return {
    title: "Push unconfirmed",
    message: fix.message?.replace("Committed locally. Push unconfirmed. ", ""),
  };
}

export function gitNextStep(destinations: SkillDestinations | null, fix: Fix) {
  if (!destinations || fix.published || fix.pushed || fix.tested) return;
  const { choices, recommended } = destinations;
  if (pendingPush(fix)) {
    const target = choices.find((c) => c.path === fix.path && c.git);
    if (target)
      return {
        target,
        operation: "push",
        label: fix.push_requested ? "Retry push" : "Review push",
      };
  }
  if (fix.commit) return;
  const candidates = choices.filter((c) => c.git && c.installed && !c.tracked);
  const preferred = candidates.filter((c) => c.scope === recommended);
  const target =
    preferred.length === 1
      ? preferred[0]
      : candidates.find((c) => c.path === fix.path);
  if (target)
    return { target, operation: "installed", label: "Review Git changes" };
}

export function CommitLink({ id, fix }: { id: string; fix: Fix }) {
  const [error, warn] = useState("");
  if (!fix.commit_url || !fix.commit) return null;
  const provider = fix.commit_url.startsWith("https://github.com/")
    ? "GitHub"
    : "GitLab";
  return (
    <>
      <a
        className="commitLink"
        href={fix.commit_url}
        title={fix.commit_url}
        onClick={async (event) => {
          event.preventDefault();
          try {
            await call("open_fix_commit", id, fix.id);
          } catch {
            warn(
              "Could not open the browser. Copy the link to view the commit.",
            );
          }
        }}
      >
        View {fix.commit.slice(0, 8)} on {provider} <ExternalLink />
      </a>
      {error && <small role="alert">{error}</small>}
    </>
  );
}

export function SkillDraft({ id, text }: DraftProps) {
  const draft = useRef<HTMLTextAreaElement>(null);
  const [status, setStatus] = useState<
    "idle" | "copying" | "copied" | "manual"
  >("idle");

  useEffect(() => {
    if (status !== "copied") return;
    const timer = window.setTimeout(() => setStatus("idle"), 3000);
    return () => window.clearTimeout(timer);
  }, [status]);

  async function copy() {
    setStatus("copying");
    try {
      if (navigator.clipboard?.writeText)
        await navigator.clipboard.writeText(text);
      else {
        draft.current?.focus();
        draft.current?.select();
        if (!document.execCommand("copy")) throw Error();
      }
      setStatus("copied");
    } catch {
      try {
        await call("copy_skill_draft", id, text);
        setStatus("copied");
      } catch {
        draft.current?.focus();
        draft.current?.select();
        setStatus("manual");
      }
    }
  }
  return (
    <section className="skillDraft">
      <div className="row">
        <h3>Draft SKILL.md</h3>
        <button
          className="link"
          aria-label={status === "copied" ? "Copied" : "Copy draft"}
          disabled={status === "copying"}
          onClick={copy}
        >
          {status === "copied" ? <Check /> : <Copy />}
          <span role="status">
            {status === "copied" ? "Copied" : "Copy draft"}
          </span>
        </button>
      </div>
      {status === "manual" && (
        <small role="alert">
          Clipboard unavailable. Press Ctrl+C to copy the selected draft.
        </small>
      )}
      <textarea
        ref={draft}
        aria-label="Draft SKILL.md"
        rows={10}
        readOnly
        value={text}
      />
    </section>
  );
}

const scopes = ["project", "shared", "personal"] as const;
const labels = {
  project: ["Project", "Only this project", "Installed in this project"],
  shared: [
    "Shared library",
    "Link to selected projects",
    "Saved in the shared library",
  ],
  personal: [
    "Personal",
    "All your projects on this machine",
    "Installed for your account",
  ],
};

export function GitSummary({
  git,
  busy,
  ssh,
  selectSsh,
  revise,
}: {
  git: SkillCommit;
  busy: boolean;
  ssh: boolean;
  selectSsh: (next: boolean) => void;
  revise: (omitted: number[]) => Promise<boolean>;
}) {
  const [history, record] = useState<number[][]>([[]]);
  const [index, move] = useState(0);
  const omitted = history[index];
  const count = git.sections.length - omitted.length;
  async function toggle(i: number) {
    const next = omitted.includes(i)
      ? omitted.filter((n) => n !== i)
      : [...omitted, i];
    record([...history.slice(0, index + 1), next]);
    move(index + 1);
    if (!(await revise(next))) {
      record(history);
      move(index);
    }
  }
  async function jump(to: number) {
    if (await revise(history[to])) move(to);
  }
  return (
    <>
      <div className="gitSummary">
        <h3>
          {git.commit
            ? "Push existing commit " + git.commit.slice(0, 8)
            : git.original
              ? git.working
                ? "Commit changes to one skill"
                : "Merge into the library skill"
              : "Commit one new file"}
        </h3>
        <span>
          <GitBranch /> {git.branch}
        </span>
        <code>
          {git.root}/{git.path}
        </code>
        {git.url ? (
          <div>
            <CloudUpload /> Push to {ssh ? git.sshUrl : git.url} ·{" "}
            {git.branchToPush}
          </div>
        ) : (
          <small>
            Local commit only. Push requires a branch synced with a single
            upstream.
          </small>
        )}
        {git.sshUrl && (
          <label>
            <input
              type="checkbox"
              checked={ssh}
              disabled={busy}
              onChange={(e) => selectSsh(e.target.checked)}
            />
            <span>Use SSH for this push</span>
          </label>
        )}
        {git.sshUrl && (
          <small>
            {ssh
              ? "Uses your SSH key or agent."
              : "Uses your Git credential helper."}{" "}
            Obo remembers the method after a successful push.
          </small>
        )}
      </div>
      {git.original && !git.commit && !git.working && (
        <>
          <div className="mergeControls">
            {git.sections.length > 1 && (
              <>
                <details>
                  <summary>
                    <ListChecks />
                    Choose additions · {count}/{git.sections.length}
                  </summary>
                  <div className="mergeChoices">
                    {git.sections.map((part, i) => (
                      <label key={i}>
                        <input
                          type="checkbox"
                          aria-label={"Include addition " + (i + 1)}
                          checked={!omitted.includes(i)}
                          disabled={
                            busy || (count === 1 && !omitted.includes(i))
                          }
                          onChange={() => toggle(i)}
                        />
                        <span>{part}</span>
                      </label>
                    ))}
                  </div>
                </details>
                <button
                  disabled={busy || index === 0}
                  aria-label="Undo selection"
                  title="Undo selection"
                  onClick={() => jump(index - 1)}
                >
                  <Undo2 />
                </button>
                <button
                  disabled={busy || index === history.length - 1}
                  aria-label="Redo selection"
                  title="Redo selection"
                  onClick={() => jump(index + 1)}
                >
                  <Redo2 />
                </button>
              </>
            )}
            <details>
              <summary>
                <ChevronRight />
                Existing library instructions
              </summary>
              <pre>{git.original}</pre>
            </details>
          </div>
        </>
      )}
    </>
  );
}

export function GitActions({
  git,
  ssh,
  busy,
  publish,
}: {
  git: SkillCommit;
  ssh: boolean;
  busy: boolean;
  publish: (push?: boolean) => void;
}) {
  return (
    <>
      {" "}
      {!git.commit && (
        <button
          className={git.url ? "" : "primary"}
          disabled={busy}
          onClick={() => publish()}
        >
          Commit skill
        </button>
      )}
      {git.url && (
        <button
          className="primary"
          disabled={busy}
          onClick={() => publish(true)}
        >
          {git.commit
            ? ssh
              ? "Push with SSH"
              : "Push commit"
            : "Commit and push"}
        </button>
      )}
    </>
  );
}

export function InstallDraft({
  id,
  text,
  version,
  destinations,
  fix,
  initialReview,
  registerLibrary,
  close,
  refresh,
}: DraftProps & {
  version: string;
  destinations: SkillDestinations;
  fix?: Fix;
  initialReview?: GitReview;
  registerLibrary: () => void;
  close: () => void;
  refresh: () => void;
}) {
  const { choices, recommended, reason } = destinations;
  const existing = choices.some((c) => c.installed);
  const libraries = choices.filter((c) => c.scope === "shared");
  const installedLibraries = libraries.filter((c) => c.installed);
  const repositories = libraries.filter((c) => c.git);
  const [scope, select] = useState<SkillScope>(
    initialReview?.target.scope ?? recommended,
  );
  const [library, choose] = useState(
    initialReview?.target.library ||
      (libraries.length === 1
        ? libraries[0].library
        : installedLibraries.length === 1
          ? installedLibraries[0].library
          : ""),
  );
  const target = choices.find(
    (c) => c.scope === scope && (scope !== "shared" || c.library === library),
  );
  const [saved, save] = useState<string[]>([]);
  const done =
    !!target &&
    (target.installed ||
      saved.includes(target.path) ||
      (!!fix?.commit && fix.path === target.path));
  const libraryGit = scope === "shared" && target?.git;
  const merge = !!target?.merge && !done;
  const [plan, preview] = useState<SkillInstall>();
  const [git, review] = useState<SkillCommit | undefined>(initialReview?.git);
  const [ssh, selectSsh] = useState(!!initialReview?.git.preferSsh);
  const [result, report] = useState("");
  const [receipt, setReceipt] = useState<Fix>();
  const currentFix = receipt ?? fix;
  const retry =
    currentFix && target?.path === currentFix.path && pendingPush(currentFix)
      ? pushStatus(currentFix)
      : undefined;
  const needsCommit = done && target.git && !target.tracked && !result;
  const pending = !!retry || needsCommit;
  const [gitError, gitWarn] = useState("");
  const [error, warn] = useState("");
  const [busy, wait] = useState(false);

  function change(scope: SkillScope, key = library) {
    select(scope);
    gitWarn("");
    review(undefined);
    report("");
    setReceipt(undefined);
    choose(key);
    preview(undefined);
    warn("");
  }

  useEffect(() => {
    if (!target || done || merge || git) return;
    preview(undefined);
    let active = true;
    call("preview_skill_install", id, version, text, scope, target.library)
      .then((result) => {
        if (!active) return;
        if (result.path !== target.path)
          warn("Destination changed. Reopen the draft.");
        else preview(result);
      })
      .catch((err) => {
        if (active) warn(err.message);
      });
    return () => {
      active = false;
    };
  }, [id, version, text, scope, target, done, merge, git]);

  async function install() {
    if (!plan || busy || plan.path !== target?.path) return;
    wait(true);
    try {
      await call("install_skill_draft", plan.token);
      save([...saved, plan.path]);
      preview(undefined);
    } catch (err) {
      warn(
        err instanceof Error
          ? err.message
          : "Check the destination and reopen the draft.",
      );
    } finally {
      wait(false);
    }
  }

  async function publish(push = false) {
    if (busy || !target) return;
    wait(true);
    gitWarn("");
    try {
      if (!git) {
        const next = await call(
          "preview_skill_commit",
          id,
          version,
          text,
          scope,
          target.library,
          retry ? "push" : done ? "installed" : merge ? "merge" : "add",
        );
        selectSsh(!!next.preferSsh);
        review(next);
      } else {
        report(await call("commit_skill_draft", git.token, push, push && ssh));
        save([...saved, target.path]);
        review(undefined);
        const latest = (await call("discovery", id)).fixes[0];
        if (latest?.path === target.path) setReceipt(latest);
      }
    } catch (err) {
      review(undefined);
      gitWarn(
        err instanceof Error
          ? err.message
          : "Check Git status and review again.",
      );
    } finally {
      wait(false);
    }
  }

  async function revise(omitted: number[]) {
    if (!git || busy) return false;
    wait(true);
    gitWarn("");
    try {
      review(await call("revise_skill_merge", git.token, omitted));
      return true;
    } catch (err) {
      gitWarn(err instanceof Error ? err.message : "Reopen the Git preview.");
      return false;
    } finally {
      wait(false);
    }
  }

  async function dismiss() {
    await call("discard");
    close();
    if (saved.length || fix) refresh();
  }

  return (
    <Dialog
      title="Review draft"
      className={git ? "draftReview gitReview" : "draftReview"}
      close={busy ? undefined : dismiss}
    >
      <div className="pad scroll">
        {git ? (
          <GitSummary
            git={git}
            busy={busy}
            ssh={ssh}
            selectSsh={selectSsh}
            revise={revise}
          />
        ) : (
          <>
            <fieldset className="draftTargets" disabled={busy}>
              <legend>Install destination</legend>
              <div>
                {scopes.map((s) => (
                  <label key={s} className={scope === s ? "chosen" : ""}>
                    <span>
                      <input
                        type="radio"
                        name="destination"
                        aria-label={labels[s][0]}
                        aria-describedby={
                          s === recommended
                            ? "recommendedDestination"
                            : undefined
                        }
                        checked={scope === s}
                        onChange={() => change(s)}
                      />
                      {labels[s][0]}
                      {s === recommended && (
                        <strong id="recommendedDestination">Recommended</strong>
                      )}
                    </span>
                    <small>{labels[s][1]}</small>
                  </label>
                ))}
              </div>
            </fieldset>
            <p className="draftAdvice">
              {scope !== recommended && (
                <strong>Why {labels[recommended][0]}? </strong>
              )}
              {reason}
            </p>
            {scope === "shared" &&
              (libraries.length === 0 ? (
                <p className="notice">
                  No writable library is available.{" "}
                  <button
                    className="link"
                    onClick={async () => {
                      await dismiss();
                      registerLibrary();
                    }}
                  >
                    Register a library
                  </button>
                </p>
              ) : (
                libraries.length > 1 && (
                  <select
                    aria-label="Shared skill library"
                    value={library}
                    disabled={busy}
                    onChange={(e) => change(scope, e.target.value)}
                  >
                    <option value="">Choose a library…</option>
                    {libraries.map((c) => (
                      <option key={c.library} value={c.library}>
                        {c.git ? "Git" : "Folder"} · {c.folder}
                      </option>
                    ))}
                  </select>
                )
              ))}
            {target && <code>{target.path}</code>}
            {done ? (
              <div
                className={
                  pending || (receipt?.push_requested && !receipt.published)
                    ? "notice"
                    : "resolution"
                }
                role="status"
              >
                <strong>
                  {retry
                    ? retry.title
                    : target.included || (target.merge && result)
                      ? "Merged into the library skill"
                      : labels[scope][2]}
                </strong>{" "}
                {retry ? (
                  <p>{retry.message}</p>
                ) : (
                  result && <span>{result}</span>
                )}
                {receipt && <CommitLink id={id} fix={receipt} />}
                <div>
                  {retry
                    ? "Closing leaves this commit local. Resume from Metrics → Verification queue."
                    : needsCommit
                      ? "Review Git changes to commit and push this skill. To publish later, open Metrics → Verification queue."
                      : receipt?.auto_resolved
                        ? "Resolved automatically. The published file matches the reviewed change."
                        : receipt?.partial
                          ? "Only selected additions were merged. Verify the result in a fresh session."
                          : scope === "shared"
                            ? "Link the skill to a project from Deployments."
                            : "Obo checks the file automatically. See Metrics → Verification queue."}
                </div>
                {scope === "project" && repositories.length > 0 && (
                  <button
                    className="link"
                    disabled={busy}
                    onClick={() =>
                      change(
                        "shared",
                        repositories.length === 1
                          ? repositories[0].library
                          : "",
                      )
                    }
                  >
                    Share in Git library
                  </button>
                )}
              </div>
            ) : merge ? (
              <p className="notice">
                This library already has a skill with that name. Review how the
                instructions would combine.
              </p>
            ) : (
              target &&
              !error && (
                <small>
                  {!plan
                    ? "Checking destination…"
                    : libraryGit
                      ? "Review the Git changes before saving, or install locally without committing."
                      : existing || saved.length
                        ? "Creates a separate copy. Existing installations stay in place."
                        : target.git
                          ? "Creates one file. Committing and pushing require a separate review."
                          : "Creates one local file. Check the instructions before installing."}
                </small>
              )
            )}
          </>
        )}
        {(error || gitError) && (
          <div role="alert" className="notice">
            {error || gitError}
          </div>
        )}
        {git ? (
          <Diff
            text={git.diff}
            before={git.original ?? ""}
            left={git.original ? "Current library skill" : "New file"}
            right={git.commit ? "Local commit" : "Proposed commit"}
          />
        ) : (
          <SkillDraft id={id} text={text} />
        )}
      </div>
      <footer>
        {git ? (
          <>
            <button
              disabled={busy}
              onClick={async () => {
                await call("discard");
                preview(undefined);
                review(undefined);
              }}
            >
              Back
            </button>
            <GitActions git={git} ssh={ssh} busy={busy} publish={publish} />
          </>
        ) : (
          <>
            <button disabled={busy} onClick={dismiss}>
              {pending ? "Close for now" : done ? "Done" : "Cancel"}
            </button>
            {done ? (
              <>
                {pending && (
                  <button
                    className="primary"
                    disabled={busy}
                    onClick={() => publish()}
                  >
                    {retry
                      ? currentFix?.push_requested
                        ? "Retry push"
                        : "Review push"
                      : "Review Git changes"}
                  </button>
                )}
              </>
            ) : (
              <>
                {!merge && (
                  <button
                    className={libraryGit ? "" : "primary"}
                    disabled={
                      !target ||
                      !plan ||
                      plan.path !== target.path ||
                      !!error ||
                      busy
                    }
                    onClick={install}
                  >
                    <Download />
                    {libraryGit
                      ? "Install locally"
                      : existing || saved.length
                        ? "Install copy"
                        : "Install skill"}
                  </button>
                )}
                {libraryGit && (
                  <button
                    className="primary"
                    disabled={busy || (!merge && (!plan || !!error))}
                    onClick={() => publish()}
                  >
                    {merge ? "Review merge" : "Review Git changes"}
                  </button>
                )}
              </>
            )}
          </>
        )}
      </footer>
    </Dialog>
  );
}
