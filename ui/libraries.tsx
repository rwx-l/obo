import { useState } from "react";
import {
  ArrowRight,
  FolderGit2,
  FolderPlus,
  GitBranch,
  GitCommitHorizontal,
  RefreshCw,
} from "lucide-react";
import { call, short, type Library, type Update } from "./api";
import { Dialog } from "./common";

type Props = {
  libraries: Library[];
  refresh: () => Promise<void>;
  show: (id: string) => void;
  close: () => void;
};

const fileStatus: Record<string, string> = {
  A: "Added",
  D: "Deleted",
  M: "Modified",
  T: "Type changed",
};

function UpdatePreview({ plan }: { plan: Update }) {
  return (
    <>
      <div className="row revisions">
        <div>
          <small>{plan.branch}</small>
          <code>{plan.head.slice(0, 12)}</code>
        </div>
        <ArrowRight />
        <div>
          <small>{plan.upstream}</small>
          <code>{plan.target.slice(0, 12)}</code>
        </div>
      </div>
      <p>
        {plan.behind} behind · {plan.ahead} ahead
      </p>
      {plan.reason && (
        <p className={plan.ahead || plan.behind ? "notice" : "signal"}>
          {plan.reason}
        </p>
      )}
      {plan.files && (
        <>
          <h3>Project impact</h3>
          {plan.affected?.length ? (
            plan.affected.map((a) => (
              <div className="where" key={a.path}>
                <b>{a.name}</b>
                {a.projects.map((p) => (
                  <code key={p}>{p}</code>
                ))}
              </div>
            ))
          ) : (
            <p>
              No installed skill folders matched these changes in the scanned
              projects.
            </p>
          )}
          {plan.partial && (
            <p className="notice">Some project folders could not be checked.</p>
          )}
          <small>
            Only saved projects and enabled sources are included. Other links
            may also see these changes.
          </small>
          <h3>Changed files · {plan.files.length}</h3>
          {plan.files.map((f) => (
            <div className="changedFile" key={f.path}>
              <span>{fileStatus[f.status] || f.status}</span>
              <code>{f.path}</code>
            </div>
          ))}
          {plan.token && (
            <p className="notice">
              Updating advances the entire checkout. All links follow the new
              files, including scripts. Deleted or moved skills can leave broken
              links.
            </p>
          )}
        </>
      )}
    </>
  );
}

export function Libraries({ libraries, refresh, show, close }: Props) {
  const [busy, setBusy] = useState("");
  const [error, warn] = useState("");
  const [note, notify] = useState("");
  const [selected, select] = useState<Library>();
  const [plan, preview] = useState<Update>();
  async function run(label: string, work: () => Promise<void>) {
    if (busy) return;
    setBusy(label);
    warn("");
    notify("");
    try {
      await work();
    } catch (e) {
      warn(e instanceof Error ? e.message : "Could not complete this action.");
    } finally {
      setBusy("");
    }
  }
  function register() {
    run("Choosing a checkout…", async () => {
      const id = await call("register_library");
      if (!id) return;
      await refresh();
      notify("Library registered. Use Show skills to choose what to link.");
    });
  }
  function check(lib: Library) {
    run("Fetching " + lib.upstream + "…", async () => {
      const result = await call("check_update", lib.id);
      select(lib);
      preview(result);
    });
  }
  function back() {
    run("Returning to libraries…", async () => {
      if (plan) await call("cancel_update");
      preview(undefined);
      select(undefined);
    });
  }
  function confirm() {
    if (!selected) return;
    run(plan ? "Updating checkout…" : "Removing registration…", async () => {
      try {
        if (plan?.token) await call("apply_update", plan.token);
        else if (!plan) await call("unregister_library", selected.id);
        notify(
          plan
            ? "Updated " +
                short(selected.root) +
                " to " +
                plan.target.slice(0, 10) +
                "."
            : "Registration removed. Existing links and checkout files are unchanged.",
        );
      } finally {
        select(undefined);
        preview(undefined);
        await refresh();
      }
    });
  }
  return (
    <Dialog
      title={
        plan
          ? "Review Git update"
          : selected
            ? "Unregister library?"
            : "Git libraries"
      }
      close={busy ? undefined : selected ? back : close}
    >
      <div className="scroll pad libraries">
        {selected ? (
          <>
            <b>
              <FolderGit2 />
              {short(selected.root)}
            </b>
            <code>{selected.root}</code>
            {plan ? (
              <UpdatePreview plan={plan} />
            ) : (
              <p>
                Obo will stop offering this library to all projects. The
                checkout and existing links stay on disk. Projects may need to
                register the source again to inspect linked skills.
              </p>
            )}
          </>
        ) : (
          <>
            <p>
              Register a trusted Git checkout once for all projects. Choose the
              repository or its skills folder. You decide which skills to link
              in each project.
            </p>
            {libraries.map((lib) => (
              <article key={lib.id} className="library">
                <div className="row">
                  <b>
                    <FolderGit2 />
                    {short(lib.root)}
                  </b>
                  <small>
                    {lib.count} {lib.count === 1 ? "skill" : "skills"}
                  </small>
                </div>
                <code>{lib.folder}</code>
                {lib.unavailable ? (
                  <p className="notice">
                    Checkout unavailable or replaced. Verify the folder before
                    registering again.
                  </p>
                ) : (
                  <>
                    <div className="gitState">
                      <span>
                        <GitBranch />
                        {lib.branch || "Detached HEAD"}
                      </span>
                      <span>
                        <GitCommitHorizontal />
                        {lib.head?.slice(0, 10) || "No commit"}
                      </span>
                      <span>{lib.upstream || "No upstream"}</span>
                    </div>
                    {lib.partial && (
                      <p className="notice">
                        Some tracked skills could not be read.
                      </p>
                    )}
                  </>
                )}
                <div className="actions">
                  <button
                    disabled={!!busy || !lib.count}
                    onClick={() => show(lib.id)}
                  >
                    Show skills
                  </button>
                  {lib.upstream && (
                    <button disabled={!!busy} onClick={() => check(lib)}>
                      <RefreshCw />
                      Check for updates
                    </button>
                  )}
                  <button
                    className="link"
                    disabled={!!busy}
                    onClick={() => {
                      select(lib);
                      notify("");
                      warn("");
                    }}
                  >
                    Unregister…
                  </button>
                </div>
              </article>
            ))}
            <small>
              Checking for updates fetches the configured upstream. You can
              review the affected projects before approving a fast-forward.
            </small>
          </>
        )}
        {error && (
          <p className="notice" role="alert">
            {error}
          </p>
        )}
      </div>
      <footer>
        {selected ? (
          <button disabled={!!busy} onClick={back}>
            Back
          </button>
        ) : null}
        <span role="status">{busy || note}</span>
        {!selected ? (
          <button className="primary" disabled={!!busy} onClick={register}>
            <FolderPlus />
            Register checkout
          </button>
        ) : !plan ? (
          <button disabled={!!busy} className="danger" onClick={confirm}>
            Unregister
          </button>
        ) : plan.token ? (
          <button disabled={!!busy} className="primary" onClick={confirm}>
            Fast-forward checkout
          </button>
        ) : null}
      </footer>
    </Dialog>
  );
}
