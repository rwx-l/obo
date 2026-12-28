import { useEffect, useState } from "react";
import {
  ArrowRight,
  CheckCircle2,
  GitBranch,
  GitBranchPlus,
  GitMerge,
  FolderOpen,
  RefreshCw,
  CloudUpload,
  FileDiff,
} from "lucide-react";
import {
  call,
  type Discovery,
  type GitWorkspaceData,
  type SkillCommit,
  type Update,
} from "./api";
import { AddRepository, Dialog } from "./common";
import { Diff } from "./diff";
import { UpdatePreview } from "./libraries";
import {
  GitActions,
  GitSummary,
  InstallDraft,
  type GitReview,
  gitNextStep,
} from "./skillDraft";
import { SourceDetails } from "./source";
import "./git.css";

type Draft = GitWorkspaceData["drafts"][number];

export function GitWorkspace({
  settings,
  deployments,
}: {
  settings: () => void;
  deployments: (source: string) => void;
}) {
  const [data, setData] = useState<GitWorkspaceData>();
  const [busy, wait] = useState("");
  const [error, warn] = useState("");
  const [notice, notify] = useState("");
  const [parent, clone] = useState("");
  const [skill, choose] = useState("");
  const [destination, select] = useState("");
  const [update, setUpdate] = useState<Update>();
  const [draft, openDraft] = useState<{
    detail: Discovery;
    review?: GitReview;
    draft: Draft;
  }>();
  const [git, review] = useState<SkillCommit>();
  const [ssh, selectSsh] = useState(false);

  async function refresh() {
    const result = await call("git_workspace");
    setData(result);
    choose((current) =>
      result.skills.some((s) => s.id === current)
        ? current
        : (result.skills[0]?.id ?? ""),
    );
    select((current) =>
      result.destinations.includes(current)
        ? current
        : result.destinations.length === 1
          ? result.destinations[0]
          : "",
    );
  }

  async function run(label: string, action: () => Promise<void>) {
    if (busy) return false;
    wait(label);
    warn("");
    notify("");
    try {
      await action();
      return true;
    } catch (e) {
      warn(e instanceof Error ? e.message : "Refresh Git and try again.");
      return false;
    } finally {
      wait("");
    }
  }
  useEffect(() => {
    void run("Checking local changes…", refresh);
  }, []);

  function inspect(item: string, library = "") {
    void run("Preparing comparison…", async () => {
      const plan = await call("preview_git_change", item, library);
      selectSsh(!!plan.preferSsh);
      review(plan);
    });
  }
  function publish(push = false) {
    if (!git) return;
    void run(push ? "Publishing…" : "Committing…", async () => {
      try {
        notify(await call("commit_skill_draft", git.token, push, push && ssh));
      } finally {
        review(undefined);
        await refresh();
      }
    });
  }
  function showDraft(item: Draft, path?: string, library?: string) {
    void run("Opening draft…", async () => {
      const detail = await call("discovery", item.id);
      const text = detail.draft?.skill_draft;
      if (!text || !detail.destinations)
        throw Error("Draft changed. Refresh Git.");
      let review: GitReview | undefined;
      const next = item.fix && gitNextStep(detail.destinations, item.fix);
      const target = library
        ? detail.destinations.choices.find(
            (c) => c.library === library && c.git,
          )
        : path
          ? detail.destinations.choices.find(
              (c) => c.path === path && c.installed && c.git && !c.tracked,
            )
          : next?.operation === "push"
            ? next.target
            : undefined;
      if (
        library &&
        (!target ||
          !detail.destinations.choices.some(
            (c) => c.scope === "project" && c.installed,
          ))
      )
        throw Error("The project skill or library changed. Refresh Git.");
      if (library && target?.installed && target.tracked)
        throw Error("This skill is already included in the library.");
      if (target) {
        const git = await call(
          "preview_skill_commit",
          item.id,
          detail.version,
          text,
          target.scope,
          target.library,
          library
            ? target.merge
              ? "merge"
              : target.installed
                ? "installed"
                : "add"
            : path
              ? "installed"
              : "push",
        );
        review = { target, git };
      }
      openDraft({ detail, review, draft: item });
    });
  }
  function closeReview() {
    void run("Closing…", async () => {
      await call("discard");
      review(undefined);
    });
  }
  function finishUpdate(token?: string) {
    void run(token ? "Updating checkout…" : "Refreshing…", async () => {
      try {
        if (token) {
          await call("apply_update", token);
          notify("Updated checkout to " + update?.target.slice(0, 10) + ".");
        } else await call("cancel_update");
      } finally {
        setUpdate(undefined);
        await refresh();
      }
    });
  }

  const repos = data?.repositories ?? [];
  const destinations = repos.filter((r) => data?.destinations.includes(r.id));
  const pending =
    data?.drafts.filter(
      (d) => !repos.some((r) => r.changes.some((c) => c.draft === d.id)),
    ) ?? [];
  const selectedDraft = data?.drafts.find(
    (d) => d.id === data.skills.find((s) => s.id === skill)?.draft,
  );
  const total = repos.reduce((n, r) => n + r.changes.length, 0);
  return (
    <main className="gitPage">
      <header>
        <div>
          <h2>Git</h2>
          <small>
            Review skill changes in this project and registered repositories.
          </small>
        </div>
        <div className="actions">
          <button
            disabled={!!busy}
            onClick={() =>
              run("Registering…", async () => {
                if (await call("register_library")) await refresh();
              })
            }
          >
            <FolderOpen /> Register checkout
          </button>
          <button
            className="primary"
            disabled={!!busy}
            onClick={() =>
              run("Opening…", async () =>
                clone((await call("settings")).repository_parent),
              )
            }
          >
            <GitBranchPlus /> Add repository
          </button>
        </div>
      </header>
      {!git && !update && (error || busy || notice) && (
        <div className="gitNotice" role={error ? "alert" : "status"}>
          {error || busy || notice}
        </div>
      )}
      {data && (
        <div className="scroll">
          <div className="gitColumns">
            <section>
              <div className="row gitHeading">
                <h3>Repositories · {repos.length}</h3>
                <small>{total} pending</small>
              </div>
              {!repos.length && (
                <p>
                  No Git checkout found. Register a local skills checkout or add
                  a repository by URL.
                </p>
              )}
              {repos.map((repo) => (
                <article className="gitRepo" key={repo.id}>
                  <div className="gitRepoTitle">
                    {repo.id === "project" ? (
                      <b title={repo.root}>
                        <FolderOpen />
                        {repo.label}
                      </b>
                    ) : (
                      <SourceDetails source={repo} />
                    )}
                    {repo.project && <span className="badge">Project</span>}
                    <div className="spacer" />
                    {repo.id !== "project" &&
                      !repo.unavailable &&
                      repo.upstream && (
                        <button
                          disabled={!!busy}
                          onClick={() =>
                            run("Fetching " + repo.upstream + "…", async () => {
                              setUpdate(await call("check_update", repo.id));
                            })
                          }
                        >
                          <RefreshCw /> Check for updates
                        </button>
                      )}
                  </div>
                  {repo.unavailable ? (
                    <p className="notice">
                      Checkout unavailable. Check the registered folder in
                      Settings.
                    </p>
                  ) : (
                    <>
                      <div className="gitRefs">
                        <GitBranch />
                        {repo.branch || "Detached HEAD"}{" "}
                        <code title={repo.head}>
                          {repo.head?.slice(0, 8) || "No commit"}
                        </code>
                        <ArrowRight /> {repo.upstream || "No upstream"}
                        {!!repo.ahead && <span>{repo.ahead} ahead</span>}
                        {!!repo.behind && <span>{repo.behind} behind</span>}
                        {repo.id !== "project" && (
                          <button
                            className="link"
                            onClick={() => deployments(repo.id)}
                          >
                            Show skills
                          </button>
                        )}
                      </div>
                      {repo.partial && (
                        <p className="notice">
                          Some changes could not be read.
                        </p>
                      )}
                      {!repo.partial && !repo.changes.length && (
                        <div className="gitClean">
                          <CheckCircle2 />
                          No pending skill changes
                        </div>
                      )}
                      {repo.changes.map((change) => {
                        const path = repo.root + "/" + change.path;
                        const related = data.drafts.find(
                          (d) =>
                            d.id === change.draft ||
                            (change.status === "New" && d.fix?.path === path),
                        );
                        const blocked = ["Check index", "Deleted"].includes(
                          change.status,
                        );
                        return (
                          <div className="gitFile" key={change.id}>
                            <span className="badge">
                              {change.commit
                                ? change.commit.slice(0, 8)
                                : change.status}
                            </span>
                            <code>{change.path}</code>
                            {blocked ? (
                              <small>Review in Git</small>
                            ) : (
                              <button
                                disabled={!!busy}
                                onClick={() =>
                                  related
                                    ? showDraft(
                                        related,
                                        change.commit ? undefined : path,
                                      )
                                    : inspect(change.id)
                                }
                              >
                                {change.commit ? <CloudUpload /> : <FileDiff />}
                                {change.commit
                                  ? change.status
                                  : "Review changes"}
                              </button>
                            )}
                          </div>
                        );
                      })}
                    </>
                  )}
                </article>
              ))}
              {!!repos.length && (
                <small>
                  Showing SKILL.md files only. Refresh reads local files. Check
                  for updates fetches a registered library’s upstream.
                </small>
              )}
            </section>
            <section>
              <h3>Share a project skill</h3>
              <div className="gitShare">
                {!data.skills.length ? (
                  <small>No shareable skills in .agents/skills yet.</small>
                ) : !destinations.length ? (
                  <small>
                    Register a writable Git library to share a project skill.
                  </small>
                ) : (
                  <>
                    <label>
                      Project skill
                      <select
                        value={skill}
                        onChange={(e) => choose(e.target.value)}
                      >
                        {data.skills.map((s) => (
                          <option key={s.id} value={s.id}>
                            {s.name}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label>
                      Git library
                      <select
                        value={destination}
                        onChange={(e) => select(e.target.value)}
                      >
                        <option disabled value="">
                          Choose a library…
                        </option>
                        {destinations.map((r) => (
                          <option key={r.id} value={r.id}>
                            {r.label}
                            {destinations.some(
                              (o) => o.id !== r.id && o.label === r.label,
                            )
                              ? " · " + r.folder
                              : ""}
                          </option>
                        ))}
                      </select>
                    </label>
                    <small>
                      If the skill already exists, choose which additions to
                      merge. The project copy stays in place.
                    </small>
                    <button
                      disabled={!!busy || !destination || !skill}
                      onClick={() =>
                        selectedDraft
                          ? showDraft(selectedDraft, undefined, destination)
                          : inspect(skill, destination)
                      }
                    >
                      <GitMerge />
                      Review changes or merge
                    </button>
                  </>
                )}
              </div>
              <h3>Skill drafts · {pending.length}</h3>
              {!pending.length && (
                <small>No pending drafts from Discoveries.</small>
              )}
              {pending.map((item) => (
                <div className="gitDraft" key={item.id}>
                  <b>{item.name}</b>
                  <small>{item.title}</small>
                  <button disabled={!!busy} onClick={() => showDraft(item)}>
                    {item.fix?.action === "Committed" && item.fix.remote_id
                      ? item.fix.push_requested
                        ? "Retry push"
                        : "Review push"
                      : "Review draft"}
                    <ArrowRight />
                  </button>
                </div>
              ))}
            </section>
          </div>
        </div>
      )}
      {parent && (
        <AddRepository
          parent={parent}
          close={() => clone("")}
          registered={refresh}
        />
      )}
      {draft && (
        <InstallDraft
          id={draft.detail.id}
          text={draft.detail.draft!.skill_draft}
          version={draft.detail.version}
          destinations={draft.detail.destinations!}
          fix={draft.draft.fix ?? undefined}
          initialReview={draft.review}
          registerLibrary={settings}
          close={() => openDraft(undefined)}
          refresh={() => run("Refreshing…", refresh)}
        />
      )}
      {git && (
        <Dialog
          title="Review Git changes"
          className="draftReview gitReview"
          close={busy ? undefined : closeReview}
        >
          <div className="pad scroll">
            <GitSummary
              git={git}
              busy={!!busy}
              ssh={ssh}
              selectSsh={selectSsh}
              revise={(omitted) =>
                run("Updating comparison…", async () =>
                  review(await call("revise_skill_merge", git.token, omitted)),
                )
              }
            />
            {error && (
              <div className="notice" role="alert">
                {error}
              </div>
            )}
            <Diff
              text={git.diff}
              before={git.original ?? ""}
              left={
                git.original
                  ? git.sections.length
                    ? "Current library skill"
                    : "Previous commit"
                  : "New file"
              }
              right={git.commit ? "Local commit" : "Proposed commit"}
            />
          </div>
          <footer>
            <button disabled={!!busy} onClick={closeReview}>
              Cancel
            </button>
            <span role="status">{busy}</span>
            <GitActions git={git} ssh={ssh} busy={!!busy} publish={publish} />
          </footer>
        </Dialog>
      )}
      {update && (
        <Dialog
          title="Review Git update"
          close={busy ? undefined : () => finishUpdate()}
        >
          <div className="pad scroll libraries">
            <code>{repos.find((r) => r.id === update.id)?.root}</code>
            <UpdatePreview plan={update} />
          </div>
          <footer>
            <button disabled={!!busy} onClick={() => finishUpdate()}>
              Back
            </button>
            <span role="status">{busy}</span>
            {update.token && (
              <button
                className="primary"
                disabled={!!busy}
                onClick={() => finishUpdate(update.token)}
              >
                Fast-forward checkout
              </button>
            )}
          </footer>
        </Dialog>
      )}
    </main>
  );
}
