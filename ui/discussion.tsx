import { useEffect, useRef, useState } from "react";
import { MessagesSquare, Send, Trash2 } from "lucide-react";
import { call, type Discussion, type Info } from "./api";
import { Dialog, Fold } from "./common";

type Props = {
  title: string;
  pattern: string;
  refs: string[];
  connection: Info["config"]["connection"];
  close: () => void;
};

const suggestions = [
  "What would you change and why?",
  "Which exceptions should we keep?",
  "Draft a fix and a test for it.",
];

export function CurrentObo({
  sources,
  registration,
}: {
  sources: Discussion["sources"];
  registration: string;
}) {
  const labels = sources.map(
    (s) => s.name + (s.available ? "" : " (unavailable)"),
  );
  return (
    <section className="currentObo" aria-label="Current Obo setup">
      <strong>
        {labels.length ? "Registered in Obo" : "No sources registered in Obo"}
      </strong>
      {labels.length > 0 && " · " + labels.slice(0, 3).join(", ")}
      {labels.length > 3 && " and " + (labels.length - 3) + " more"}
      <Fold title="What registration covers">
        {labels.length > 3 && <p>{labels.join(", ")}</p>}
        <p>{registration}</p>
        <small>
          Obo checks source folders locally. The model receives counts and
          matching names mentioned in the selected text or your questions. It
          cannot inspect project files.
        </small>
      </Fold>
    </section>
  );
}

function DraftPreview({ token, draft }: { token: string; draft: string }) {
  const [body, set] = useState("Preparing preview…");
  useEffect(() => {
    let active = true;
    call("preview_discussion", token, draft)
      .then((result) => {
        if (active) set(JSON.stringify(result, null, 2));
      })
      .catch((err) => {
        if (active) set(err.message);
      });
    return () => {
      active = false;
    };
  }, [token, draft]);
  return <pre>{body}</pre>;
}

function Context({
  chat,
  title,
  draft,
  endpoint,
}: {
  chat: Discussion;
  title: string;
  draft: string;
  endpoint?: string;
}) {
  const [preview, toggle] = useState(false);
  const { assessment, diagnosis, examples } = chat.context;
  return (
    <div className="chatContext">
      <button className="link" onClick={() => toggle(!preview)}>
        {preview ? "Show discovery" : "Preview request"}
      </button>
      <div className="scroll" key={String(preview)}>
        {preview ? (
          <>
            <h3>Model request</h3>
            <code>{endpoint}</code>
            <Fold title="Instructions">
              <pre>{chat.prompt}</pre>
            </Fold>
            <DraftPreview
              key={chat.token + draft}
              token={chat.token}
              draft={draft}
            />
          </>
        ) : (
          <>
            <div className="eyebrow">Discovery</div>
            <h3>{title}</h3>
            <CurrentObo
              sources={chat.sources}
              registration={chat.context.current_obo.registration}
            />
            {assessment && (
              <>
                <strong>Recommendation</strong>
                <p className="plain">{assessment.recommendation}</p>
                <Fold title="Reasoning and exceptions">
                  <p className="plain">{assessment.reasoning}</p>
                  <p className="plain">{assessment.exceptions}</p>
                  <p className="plain">{assessment.next_step}</p>
                </Fold>
              </>
            )}
            {diagnosis && (
              <Fold title="Diagnosis">
                <p>{diagnosis.finding}</p>
                <p>{diagnosis.explanation}</p>
                <p>{diagnosis.next_step}</p>
              </Fold>
            )}
            {!assessment && !diagnosis && (
              <p>
                Discuss the selected examples directly. Obo leaves out summaries
                that rely on other evidence.
              </p>
            )}
            <h3>Selected evidence</h3>
            {examples.map((e, i) => (
              <Fold key={e.id} title={"Example " + (i + 1)}>
                <small>Request</small>
                <p className="plain">{e.request}</p>
                <small>Codex</small>
                <p className="plain">{e.reply}</p>
                <small>Follow-up</small>
                <p className="plain">{e.feedback}</p>
              </Fold>
            ))}
          </>
        )}
      </div>
    </div>
  );
}

function Waiting() {
  const [start] = useState(Date.now);
  const [seconds, set] = useState(0);
  useEffect(() => {
    const timer = window.setInterval(
      () => set(Math.floor((Date.now() - start) / 1000)),
      1000,
    );
    return () => window.clearInterval(timer);
  }, [start]);
  return (
    <div role="status">
      <small>Waiting for a reply · {seconds}s</small>
      <progress aria-label="Waiting for a reply" />
    </div>
  );
}

export function FixDiscussion({
  title,
  pattern,
  refs,
  connection,
  close,
}: Props) {
  const [chat, show] = useState<Discussion>();
  const [error, warn] = useState("");
  const [draft, write] = useState("");
  const [sending, wait] = useState(false);
  const [clearing, confirm] = useState(false);
  const [loading, load] = useState(true);
  const [selection] = useState(refs);
  const log = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const busy = sending || loading;
  const enabled = !!connection?.model;
  const ready =
    enabled && !!chat?.token && !busy && !clearing && !!draft.trim();
  const prior = chat?.context.previous.length ?? 0;
  const count = chat?.context.examples.length ?? 0;

  useEffect(() => {
    let active = true;
    call("discussion", pattern, selection)
      .then((result) => {
        if (active) show(result);
      })
      .catch((err) => {
        if (active) warn(err.message);
      })
      .finally(() => {
        if (active) load(false);
      });
    return () => {
      active = false;
    };
  }, [pattern, selection]);

  useEffect(() => {
    if (log.current) {
      const last = log.current.lastElementChild;
      if (last && last.clientHeight > log.current.clientHeight)
        last.scrollIntoView({ block: "start" });
      else log.current.scrollTop = log.current.scrollHeight;
    }
    if (chat && !busy && !clearing) input.current?.focus();
  }, [chat, busy, clearing]);

  async function send() {
    if (!chat || !ready) return;
    wait(true);
    warn("");
    try {
      show(await call("send_discussion", chat.token, draft));
      write("");
    } catch (err) {
      warn(
        err instanceof Error
          ? err.message
          : "Message failed. Check your connection.",
      );
      // A send consumes the context token even on failure. Never resubmit automatically.
      try {
        show(await call("discussion", pattern, selection));
      } catch {
        show({ ...chat, token: "" });
        warn(
          "The evidence is no longer available. Copy your draft, then close the chat and refresh Discoveries.",
        );
      }
    } finally {
      wait(false);
    }
  }
  async function clear() {
    if (!chat) return;
    load(true);
    warn("");
    try {
      show(await call("clear_discussion", chat.token));
      confirm(false);
    } catch (err) {
      warn(err instanceof Error ? err.message : "Could not clear this chat.");
    } finally {
      load(false);
    }
  }
  async function dismiss() {
    await call("discard");
    close();
  }
  return (
    <Dialog
      title="Discuss fix"
      className="fixDiscussion"
      close={busy ? undefined : dismiss}
    >
      {!chat && (
        <div className="pad" role={error ? "alert" : "status"}>
          {error || "Preparing context…"}
        </div>
      )}
      {chat && (
        <div className="chatLayout">
          <Context
            chat={chat}
            title={title}
            draft={draft}
            endpoint={connection?.endpoint}
          />
          <div className="chatBody">
            <div className="row chatTools">
              <small>
                {connection?.model || "Model off"} · Read-only · Saved locally
              </small>
              {clearing ? (
                <div className="actions">
                  <button disabled={busy} onClick={() => confirm(false)}>
                    Cancel
                  </button>
                  <button className="danger" disabled={busy} onClick={clear}>
                    Confirm clear
                  </button>
                </div>
              ) : (
                <button
                  className="link"
                  disabled={busy || !chat.token || !chat.messages.length}
                  onClick={() => confirm(true)}
                >
                  <Trash2 /> Clear chat
                </button>
              )}
            </div>
            {clearing && (
              <p className="notice">
                Delete all saved messages for this discovery? The assessment and
                examples will stay.
              </p>
            )}
            <div
              className="scroll chatLog"
              ref={log}
              role="log"
              aria-label="Discussion"
            >
              {!chat.messages.length && !sending && (
                <div className="chatStart">
                  <MessagesSquare />
                  <h3>Talk through the fix</h3>
                  <p>
                    Question the recommendation or work out how to test it.
                    Nothing here changes files.
                  </p>
                  {enabled &&
                    !draft &&
                    suggestions.map((text) => (
                      <button
                        key={text}
                        onClick={() => {
                          write(text);
                          input.current?.focus();
                        }}
                      >
                        {text}
                      </button>
                    ))}
                </div>
              )}
              {chat.messages.length > prior && (
                <small>
                  Earlier messages may refer to a different setup. Only the last{" "}
                  {prior} exchanges are included in this request.
                </small>
              )}
              {chat.messages.map((pair, i) => (
                <div className="chatPair" key={i}>
                  <div className="plain question">{pair.question}</div>
                  <small>
                    {pair.model} · {new Date(pair.created).toLocaleString()}
                  </small>
                  <div className="plain">{pair.reply}</div>
                </div>
              ))}
              {sending && (
                <>
                  <div className="plain question">{draft.trim()}</div>
                  <Waiting />
                </>
              )}
            </div>
            <div className="composer">
              {error && (
                <div className="notice" role="alert">
                  {error}
                </div>
              )}
              {enabled ? (
                <>
                  <small>
                    Current Obo setup · {count} selected{" "}
                    {count === 1 ? "example" : "examples"}
                    {chat.context.assessment && " · Assessment"}
                    {chat.context.diagnosis && " · Diagnosis"}
                    {prior > 0 &&
                      " · " +
                        prior +
                        (prior === 1 ? " prior exchange" : " prior exchanges")}
                    {" · "}
                    {connection?.provider === "codex"
                      ? "Plan limits apply."
                      : "API use may be billable."}
                  </small>
                  {prior < chat.messages.length && (
                    <small>
                      Older messages outside this context stay local.
                    </small>
                  )}
                  <textarea
                    ref={input}
                    aria-label="Message"
                    rows={3}
                    maxLength={8000}
                    disabled={busy || clearing}
                    value={draft}
                    placeholder="Ask about the fix…"
                    onChange={(e) => write(e.target.value)}
                    onKeyDown={(e) => {
                      if (
                        e.key === "Enter" &&
                        !e.shiftKey &&
                        !e.nativeEvent.isComposing
                      ) {
                        e.preventDefault();
                        void send();
                      }
                    }}
                  />
                  <div className="row">
                    <small>
                      Enter sends with context · Shift + Enter adds a line
                    </small>
                    <button
                      className="primary"
                      disabled={!ready}
                      onClick={send}
                    >
                      <Send />
                      Send
                    </button>
                  </div>
                </>
              ) : (
                <p>Connect a model in Settings to send messages.</p>
              )}
            </div>
          </div>
        </div>
      )}
    </Dialog>
  );
}
