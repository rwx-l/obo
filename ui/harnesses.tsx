import { useEffect, useRef, useState } from "react";
import { FileCode2, Plus, Workflow } from "lucide-react";
import {
  call,
  type Discovery,
  type HarnessLibraryData,
  type ReviewFile,
} from "./api";
import { Dialog } from "./common";
import "./harnesses.css";

type File = ReviewFile & {
  uses?: number;
  reason?: string;
  registered?: string;
  attached?: string;
};

function files(data: HarnessLibraryData, detail?: Discovery): File[] {
  const attached = detail?.files ?? [];
  const local = attached.map((file) => ({
    ...file,
    attached: file.id,
    registered: data.items.find((item) => item.absolute === file.absolute)?.id,
  }));
  return [
    ...local,
    ...data.items
      .filter(
        (item) => !attached.some((file) => file.absolute === item.absolute),
      )
      .map((item) => ({ ...item, registered: item.id })),
  ];
}

// Show enough parent folders to distinguish runners with the same filename.
function fileLabel(file: File, options: File[]) {
  const parts = file.absolute.split("/");
  for (let i = parts.length - 1; i > 0; i--) {
    const suffix = parts.slice(i).join("/");
    if (!options.some((f) => f !== file && f.absolute.endsWith("/" + suffix)))
      return suffix;
  }
  return file.absolute;
}

function useLibrary(detail?: Discovery, enabled = true) {
  const [data, set] = useState<HarnessLibraryData>();
  const [error, warn] = useState("");
  const [revision, reload] = useState(0);
  useEffect(() => {
    let active = true;
    if (!enabled) return;
    call("harness_library", detail?.id, detail?.version).then(
      (result) => {
        if (active) {
          set(result);
          warn("");
        }
      },
      (err) => {
        if (active) warn(err.message);
      },
    );
    return () => {
      active = false;
    };
  }, [detail, revision, enabled]);
  return { data, error, refresh: () => reload((n) => n + 1) };
}

function Source({ file, pattern }: { file: File; pattern?: string }) {
  const [text, show] = useState<string>();
  const [error, warn] = useState("");
  const focus = useRef<HTMLElement>(null);
  useEffect(() => {
    if (file.missing) return;
    let active = true;
    call(
      "harness_text",
      file.id,
      file.sha256,
      file.attached ? pattern : null,
    ).then(
      (value) => {
        if (active) show(value);
      },
      (err) => {
        if (active) warn(err.message);
      },
    );
    return () => {
      active = false;
    };
  }, [file.id, file.sha256, file.missing, pattern]);
  useEffect(() => {
    focus.current?.scrollIntoView({ block: "center" });
  }, [text, file.line]);
  if (file.missing || error)
    return (
      <p className="notice" role="alert">
        {error ||
          "File unavailable. Check the original location or choose the file again."}
      </p>
    );
  if (text === undefined) return <p role="status">Reading local file…</p>;
  if (!text) return <p>This file is empty.</p>;
  const lines = text.split(/\r\n|[\n\r]/);
  const i = file.line ? file.line - 1 : -1;
  return (
    <pre className="harnessCode" aria-label="Harness source" tabIndex={0}>
      {i < 0 ? (
        text
      ) : (
        <>
          {i > 0 && lines.slice(0, i).join("\n") + "\n"}
          <mark ref={focus}>{lines[i]}</mark>
          {i + 1 < lines.length && "\n" + lines.slice(i + 1).join("\n")}
        </>
      )}
    </pre>
  );
}

type Manage = {
  detail: Discovery;
  initial?: string;
  changed: () => void;
  close: () => void;
};

export function HarnessLibrary({ manage }: { manage?: Manage }) {
  const { data, error, refresh } = useLibrary(manage?.detail);
  const [selected, select] = useState(manage?.initial);
  const [query, search] = useState("");
  const [remove, confirm] = useState("");
  const [busy, wait] = useState(false);
  const [failure, warn] = useState("");
  const rows = data ? files(data, manage?.detail) : [];
  const filtered = rows.filter((f) =>
    f.absolute.toLowerCase().includes(query.trim().toLowerCase()),
  );
  const current =
    filtered.find(
      (f) =>
        f.absolute === selected ||
        f.id === selected ||
        f.registered === selected,
    ) ?? filtered[0];

  async function act(
    run: () => Promise<string | null | void>,
    finish?: "attach" | "detach",
  ) {
    wait(true);
    warn("");
    try {
      const result = await run();
      if (finish === "attach" && !result) return;
      if (result) {
        search("");
        select(result);
      }
      confirm("");
      if (finish && manage) manage.close();
      else refresh();
      manage?.changed();
    } catch (e) {
      warn(e instanceof Error ? e.message : "Could not update harnesses.");
    } finally {
      wait(false);
    }
  }
  return (
    <div className="split harnessLibrary">
      <aside>
        <div className="pad">
          <h2>Harnesses</h2>
          <small>
            Register a runner, check or configuration file once for use across
            projects.
          </small>
          <button
            className="primary"
            disabled={busy}
            onClick={() => act(() => call("register_harness"))}
          >
            <Plus /> Register harness
          </button>
          {manage && (
            <button
              disabled={busy}
              onClick={() =>
                act(
                  () =>
                    call(
                      "attach_file",
                      manage.detail.id,
                      manage.detail.version,
                    ),
                  "attach",
                )
              }
            >
              {manage.detail.files.length
                ? "Attach another file"
                : "Attach here only"}
            </button>
          )}
          {(rows.length > 1 || query) && (
            <input
              type="search"
              aria-label="Search harnesses"
              placeholder="Find by name or path"
              value={query}
              onChange={(e) => {
                search(e.target.value);
                confirm("");
              }}
            />
          )}
        </div>
        <div className="scroll">
          {filtered.map((file) => (
            <button
              className="result"
              key={file.id}
              aria-pressed={file === current}
              onClick={() => {
                select(file.absolute);
                confirm("");
                warn("");
              }}
            >
              <b>
                <FileCode2 /> {file.name}
              </b>
              <small>{file.absolute}</small>
              <small>
                {file.missing
                  ? "Unavailable"
                  : file.attached
                    ? "Attached here"
                    : file.reason
                      ? "Suggested"
                      : "Registered"}
              </small>
            </button>
          ))}
        </div>
      </aside>
      <main>
        {(error || failure) && (
          <div role="alert" className="notice">
            {failure || error}
          </div>
        )}
        {current ? (
          <>
            <div className="harnessHeading">
              <h3>{current.name}</h3>
              <code>{current.absolute}</code>
              <small>
                {current.lines !== undefined &&
                  current.lines +
                    (current.lines === 1 ? " line · " : " lines · ")}
                {current.attached
                  ? "Attached to this discovery"
                  : current.uses +
                    (current.uses === 1 ? " attachment" : " attachments")}
                {current.line && " · Matching line " + current.line}
              </small>
              {current.reason && <small>{current.reason}</small>}
              <div className="actions">
                {manage &&
                  (current.attached ? (
                    <button
                      disabled={busy}
                      onClick={() =>
                        act(
                          () =>
                            call("detach_file", manage.detail.id, current.id),
                          "detach",
                        )
                      }
                    >
                      Detach
                    </button>
                  ) : (
                    <button
                      className="primary"
                      disabled={busy || current.missing}
                      onClick={() =>
                        act(
                          () =>
                            call(
                              "attach_harness",
                              manage.detail.id,
                              manage.detail.version,
                              current.id,
                              current.sha256,
                            ),
                          "attach",
                        )
                      }
                    >
                      Attach to discovery
                    </button>
                  ))}
                {current.registered ? (
                  <button
                    className="link"
                    disabled={busy}
                    onClick={() => confirm(current.id)}
                  >
                    Remove from library
                  </button>
                ) : (
                  manage && (
                    <button
                      disabled={busy || current.missing}
                      onClick={() =>
                        act(() =>
                          call("save_harness", manage.detail.id, current.id),
                        )
                      }
                    >
                      Add to library
                    </button>
                  )
                )}
              </div>
              {remove === current.id && (
                <div className="notice">
                  Remove {current.name} from the library across projects? The
                  file and existing attachments will stay in place.
                  <div className="actions">
                    <button disabled={busy} onClick={() => confirm("")}>
                      Cancel
                    </button>
                    <button
                      className="danger"
                      disabled={busy}
                      onClick={() =>
                        act(() =>
                          call("unregister_harness", current.registered),
                        )
                      }
                    >
                      Remove registration
                    </button>
                  </div>
                </div>
              )}
            </div>
            <Source
              key={current.id + current.sha256}
              file={current}
              pattern={manage?.detail.id}
            />
          </>
        ) : (
          <div className="empty">
            <Workflow />
            <h3>
              {!data
                ? "Loading harnesses…"
                : rows.length
                  ? "No matching harnesses"
                  : "No registered harnesses"}
            </h3>
            {data && !rows.length && (
              <p>
                Register a local file to see its code here and let Obo suggest
                it in discoveries. Obo never runs it.
              </p>
            )}
          </div>
        )}
      </main>
    </div>
  );
}

export function HarnessCard({
  browse,
  detail,
  refresh,
  review,
  choose,
  archived,
}: {
  detail: Discovery;
  refresh: () => void;
  review: (target: string) => Promise<void>;
  browse: () => void;
  choose: () => Promise<void>;
  archived: boolean;
}) {
  const attached = detail.files.length > 0;
  const { data, error } = useLibrary(detail, !attached && !archived);
  const [modal, open] = useState<"manage" | "view">();
  const [selected, select] = useState("");
  const [busy, wait] = useState(false);
  const [failure, warn] = useState("");
  const options = files(data ?? { items: [], hints: [] }, detail).filter((f) =>
    attached ? f.attached : !archived && f.reason,
  );
  const file = options.find((f) => f.id === selected) ?? options[0];
  async function start() {
    wait(true);
    warn("");
    try {
      if (!file || file.missing) return await choose();
      const target =
        file.attached ??
        (await call(
          "attach_harness",
          detail.id,
          detail.version,
          file.id,
          file.sha256,
        ));
      if (!file.attached) refresh();
      await review(target);
    } catch (e) {
      warn(e instanceof Error ? e.message : "Could not review this harness.");
    } finally {
      wait(false);
    }
  }
  if (archived && !attached) return null;
  return (
    <section className="harnessCard" aria-label="Harness">
      <div className="row">
        <b>
          <Workflow /> Harness
        </b>
        {file && (
          <span className="badge">
            {file.missing ? "Unavailable" : attached ? "Attached" : "Suggested"}
          </span>
        )}
        {!archived && (
          <button className="link" onClick={() => open("manage")}>
            Manage
          </button>
        )}
      </div>
      {file ? (
        <>
          {options.length > 1 && (
            <select
              aria-label="Harness file"
              value={file.id}
              onChange={(e) => {
                select(e.target.value);
                warn("");
              }}
            >
              {options.map((f) => (
                <option key={f.id} value={f.id}>
                  {fileLabel(f, options)}
                </option>
              ))}
            </select>
          )}
          <code>{file.absolute}</code>
          {file.reason && (
            <small>{file.reason} Review attaches this file.</small>
          )}
          {file.passage && (
            <pre>
              <span>L{file.line}</span> {file.passage}
            </pre>
          )}
          {file.missing && (
            <small>
              {archived
                ? "Check the file location."
                : "Check the file location or detach it in Manage."}
            </small>
          )}
        </>
      ) : !data && !error ? (
        <small>Checking the local library…</small>
      ) : data?.hints.length ? (
        <small>
          Referenced in the conversation · {data.hints.join(", ")}. Choose the
          file to confirm it.
        </small>
      ) : (
        <small>
          No registered match. Browse detected harnesses or choose a local file.
        </small>
      )}
      {(error || failure) && (
        <p role="alert" className="notice">
          {failure || error}
        </p>
      )}
      <div className="actions">
        {!archived && (!file || file.missing) && (
          <button onClick={browse}>Browse harnesses</button>
        )}
        {file && !file.missing && (
          <button onClick={() => open("view")}>View</button>
        )}
        {!archived && (
          <button
            className="primary"
            disabled={busy || (!file && !data && !error)}
            onClick={start}
          >
            {file && !file.missing ? "Review changes" : "Choose harness file"}
          </button>
        )}
      </div>
      {modal === "view" && file && (
        <Dialog
          title={file.name}
          className="harnessViewer"
          close={() => open(undefined)}
        >
          <div className="harnessHeading">
            <code>{file.absolute}</code>
            <small>
              Local file · Read only
              {file.line && " · Matching line " + file.line}
            </small>
          </div>
          <Source key={file.id + file.sha256} file={file} pattern={detail.id} />
        </Dialog>
      )}
      {modal === "manage" && (
        <Dialog
          title="Manage harnesses"
          className="manageHarnesses"
          close={() => open(undefined)}
        >
          <HarnessLibrary
            manage={{
              detail,
              initial: file?.absolute,
              changed: refresh,
              close: () => open(undefined),
            }}
          />
        </Dialog>
      )}
    </section>
  );
}
