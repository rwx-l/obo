import { useState } from "react";
import { ArrowRight, FolderPlus, RefreshCw } from "lucide-react";
import { call, type Library, type Update } from "./api";
import { Dialog } from "./common";
import { SourceDetails, SourceName } from "./source";

type Props = {
  libraries: Library[];
  refresh: () => Promise<void>;
  show: (id: string) => void;
  close: () => void;
  settings: () => void;
};

const fileStatus: Record<string, string> = {
  A: "Added",
  D: "Deleted",
  M: "Modified",
  T: "Type changed",
};

export function UpdatePreview({ plan }: { plan: Update }) {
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

export function Libraries({
  libraries,
  refresh,
  show,
  close,
  settings,
}: Props) {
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
                selected.label +
                " to " +
                plan.target.slice(0, 10) +
                "."
            : "Registration removed. Existing links and files are unchanged.",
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
            : "Skill sources"
      }
      close={busy ? undefined : selected ? back : close}
    >
      <div className="scroll pad libraries">
        {selected ? (
          <>
            <SourceName source={selected} />
            <code>{selected.root}</code>
            {plan ? (
              <UpdatePreview plan={plan} />
            ) : (
              <p>
                Obo will stop offering this library to all projects. The files
                and existing links stay on disk. Projects may need to register
                the source again to inspect linked skills.
              </p>
            )}
          </>
        ) : (
          <>
            <p>
              Register directories and repositories in Settings. Choose Show
              skills to review or link a skill.
            </p>
            {libraries.map((lib) => (
              <article key={lib.id} className="library">
                <SourceDetails source={lib} count={lib.count} />
                {lib.unavailable && (
                  <p className="notice">
                    Verify the folder before registering again.
                  </p>
                )}
                {lib.partial && (
                  <p className="notice">Some skills could not be read.</p>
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
          <button className="primary" disabled={!!busy} onClick={settings}>
            <FolderPlus />
            Add in Settings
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
