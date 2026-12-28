import { useEffect, useRef, useState } from "react";
import { Check, Copy } from "lucide-react";
import { call } from "./api";
import { Dialog } from "./common";
type DraftProps = { id: string; text: string };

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

export function InstallDraft({
  id,
  text,
  version,
  path,
  saved,
  refresh,
  close,
}: DraftProps & {
  version: string;
  path: string;
  saved: boolean;
  refresh: () => void;
  close: () => void;
}) {
  const [error, warn] = useState("");
  const [token, preview] = useState("");
  const [busy, wait] = useState(false);
  useEffect(() => {
    if (saved) return;
    let active = true;
    call("preview_skill_install", id, version, text).then(
      (plan) => {
        if (!active) return;
        if (plan.path === path) preview(plan.token);
        else warn("The destination changed. Refresh Discoveries.");
      },
      (e) => {
        if (active) warn(e.message);
      },
    );
    return () => {
      active = false;
    };
  }, [id, version, text, path, saved]);
  async function save() {
    wait(true);
    try {
      await call("install_skill_draft", token);
      close();
      refresh();
    } catch (e) {
      warn(e instanceof Error ? e.message : "Unable to save this skill.");
      preview("");
    } finally {
      wait(false);
    }
  }
  return (
    <Dialog
      title={saved ? "Saved skill" : "Save skill to Library"}
      close={busy ? undefined : close}
    >
      <div className="scroll paper">
        <code>{path}</code>
        <p>
          This skill is stored locally in Obo. Project files stay unchanged.
        </p>
        <SkillDraft id={id} text={text} />
        {error && <p role="alert">{error}</p>}
      </div>
      <footer>
        <button disabled={busy} onClick={close}>
          {saved ? "Done" : "Cancel"}
        </button>
        {!saved && (
          <button className="primary" disabled={!token || busy} onClick={save}>
            Save to Library
          </button>
        )}
      </footer>
    </Dialog>
  );
}
