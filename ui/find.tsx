import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { ArrowDown, ArrowUp, Search, X } from "lucide-react";
import "./find.css";

function scope() {
  const dialogs = document.querySelectorAll<HTMLElement>('[role="dialog"]');
  return (
    dialogs[dialogs.length - 1] ?? document.querySelector<HTMLElement>(".app")!
  );
}

// CSS highlights need text nodes. Mirror the live draft in a transparent,
// non-interactive layer so finding text never rewrites the editor or its undo stack.
function mirrorEditor(editor: HTMLTextAreaElement) {
  const layer = document.createElement("div");
  layer.className = "findDraft";
  layer.setAttribute("aria-hidden", "true");
  editor.after(layer);
  const sync = () => {
    layer.scrollTop = editor.scrollTop;
    layer.scrollLeft = editor.scrollLeft;
  };
  function layout() {
    const style = getComputedStyle(editor);
    Object.assign(layer.style, {
      top: editor.offsetTop + editor.clientTop + "px",
      left: editor.offsetLeft + editor.clientLeft + "px",
      width: editor.clientWidth + "px",
      height: editor.clientHeight + "px",
      font: style.font,
      lineHeight: style.lineHeight,
      padding: style.padding,
      tabSize: style.tabSize,
    });
    sync();
  }
  const update = () => {
    layer.textContent = editor.value;
    layout();
  };
  update();
  const resize = new ResizeObserver(layout);
  resize.observe(editor);
  editor.addEventListener("scroll", sync);
  editor.addEventListener("input", update);
  return {
    refresh() {
      if (editor.value !== layer.textContent) update();
      else layout();
    },
    remove() {
      resize.disconnect();
      editor.removeEventListener("scroll", sync);
      editor.removeEventListener("input", update);
      layer.remove();
    },
  };
}

// Join adjacent inline text (including highlighted code) without matching across rows.
function matches(root: HTMLElement, query: string) {
  const hits: Range[] = [];
  if (!query) return hits;
  const pattern = new RegExp(
    query.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"),
    "giu",
  );
  const parts: { node: Text; offset: number }[] = [];
  let text = "";
  function flush() {
    if (!parts.length) return;
    let i = 0;
    for (const match of text.matchAll(pattern)) {
      const start = match.index!;
      const end = start + match[0].length;
      while (parts[i + 1]?.offset <= start) i++;
      const range = new Range();
      range.setStart(parts[i].node, start - parts[i].offset);
      while (parts[i + 1]?.offset < end) i++;
      range.setEnd(parts[i].node, end - parts[i].offset);
      hits.push(range);
    }
    parts.length = 0;
    text = "";
  }
  function visit(parent: Element) {
    for (const child of parent.childNodes) {
      if (child instanceof Text) {
        parts.push({ node: child, offset: text.length });
        text += child.data;
      } else if (child instanceof HTMLElement) {
        if (
          child.matches(".pageFind, select, textarea, script, style, [hidden]")
        )
          continue;
        const style = getComputedStyle(child);
        if (style.display === "none" || style.visibility === "hidden") continue;
        const block = style.display !== "inline" || child.tagName === "BR";
        if (block) flush();
        if (child instanceof HTMLDetailsElement && !child.open) {
          const summary = child.querySelector(":scope > summary");
          if (summary) visit(summary);
        } else visit(child);
        if (block) flush();
      }
    }
  }
  visit(root);
  flush();
  return hits;
}

// An element may contain a whole transcript. Reveal the actual line in each scroll pane.
function reveal(range: Range) {
  for (let el = range.startContainer.parentElement; el; el = el.parentElement) {
    if (el.scrollHeight <= el.clientHeight && el.scrollWidth <= el.clientWidth)
      continue;
    const rect = range.getBoundingClientRect();
    const box = el.getBoundingClientRect();
    if (rect.top < box.top || rect.bottom > box.bottom)
      el.scrollTop += rect.top - box.top - (el.clientHeight - rect.height) / 2;
    if (rect.left < box.left || rect.right > box.right)
      el.scrollLeft += rect.left - box.left - (el.clientWidth - rect.width) / 2;
    if (
      el.classList.contains("findDraft") &&
      el.previousElementSibling instanceof HTMLTextAreaElement
    ) {
      const editor = el.previousElementSibling;
      editor.scrollTop = el.scrollTop;
      editor.scrollLeft = el.scrollLeft;
    }
  }
}

export function FindInPage({ terminal }: { terminal: boolean }) {
  const [root, open] = useState<HTMLElement>();
  const [query, search] = useState("");
  const [hits, setHits] = useState<Range[]>([]);
  const [index, select] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const prior = useRef<HTMLElement | null>(null);

  function close() {
    open(undefined);
    prior.current?.focus({ preventScroll: true });
  }

  useEffect(() => {
    function shortcut(e: KeyboardEvent) {
      if (e.isComposing || e.defaultPrevented) return;
      if (e.key === "Escape" && root) {
        e.preventDefault();
        e.stopPropagation();
        close();
        return;
      }
      if (!(e.ctrlKey || e.metaKey) || e.altKey || e.key.toLowerCase() !== "f")
        return;
      const target = scope();
      if (terminal && target.classList.contains("app")) return;
      if (
        e.target instanceof Element &&
        e.target.closest(".diff:not(.rawDiff), dialog[open]")
      ) {
        open(undefined);
        return;
      }
      e.preventDefault();
      if (!input.current?.parentElement?.contains(document.activeElement))
        prior.current = document.activeElement as HTMLElement;
      if (root) input.current?.select();
      else open(target);
    }
    window.addEventListener("keydown", shortcut, true);
    return () => window.removeEventListener("keydown", shortcut, true);
  }, [root, terminal]);

  useLayoutEffect(() => {
    if (!root) return;
    input.current?.select();
    const mirrors = new Map<
      HTMLTextAreaElement,
      ReturnType<typeof mirrorEditor>
    >();
    function syncEditors() {
      for (const [editor, layer] of mirrors) {
        if (!editor.isConnected) {
          layer.remove();
          mirrors.delete(editor);
        } else layer.refresh();
      }
      for (const editor of root!.querySelectorAll("textarea")) {
        if (!mirrors.has(editor)) mirrors.set(editor, mirrorEditor(editor));
      }
    }
    syncEditors();
    let frame = 0;
    const observer = new MutationObserver((records) => {
      if (scope() !== root || document.querySelector("dialog[open]")) {
        open(undefined);
        return;
      }
      if (
        records.every((r) => input.current?.parentElement?.contains(r.target))
      )
        return;
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        syncEditors();
        setHits(matches(root, input.current?.value ?? ""));
      });
    });
    observer.observe(document.querySelector(".app")!, {
      subtree: true,
      characterData: true,
      childList: true,
      attributes: true,
      attributeFilter: ["hidden", "open"],
    });
    return () => {
      observer.disconnect();
      for (const layer of mirrors.values()) layer.remove();
      cancelAnimationFrame(frame);
    };
  }, [root]);

  useLayoutEffect(() => {
    setHits(root ? matches(root, query) : []);
    select(0);
  }, [root, query]);

  const current = Math.min(index, hits.length - 1);
  useLayoutEffect(() => {
    if (!hits.length) return;
    const all = new Highlight();
    for (const hit of hits) all.add(hit);
    CSS.highlights.set("obo-match", all);
    return () => {
      CSS.highlights.delete("obo-match");
    };
  }, [hits]);
  useLayoutEffect(() => {
    const hit = hits[current];
    if (!hit) return;
    CSS.highlights.set("obo-current", new Highlight(hit));
    reveal(hit);
    return () => {
      CSS.highlights.delete("obo-current");
    };
  }, [hits, current]);

  function move(delta: number) {
    if (hits.length) select((current + delta + hits.length) % hits.length);
    input.current?.focus();
  }
  if (!root) return null;
  return createPortal(
    <div className="pageFind" role="search" aria-label="Find in page">
      <Search />
      <input
        type="search"
        ref={input}
        aria-label="Find in page"
        placeholder="Find in page"
        autoFocus
        autoComplete="off"
        spellCheck={false}
        value={query}
        onChange={(e) => search(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.nativeEvent.isComposing) {
            e.preventDefault();
            move(e.shiftKey ? -1 : 1);
          }
        }}
      />
      <span role="status" aria-label="Find results">
        {!query
          ? ""
          : hits.length
            ? `${current + 1} of ${hits.length}`
            : "No matches"}
      </span>
      <button
        aria-label="Previous match"
        title="Previous match (Shift+Enter)"
        disabled={!hits.length}
        onClick={() => move(-1)}
      >
        <ArrowUp />
      </button>
      <button
        aria-label="Next match"
        title="Next match (Enter)"
        disabled={!hits.length}
        onClick={() => move(1)}
      >
        <ArrowDown />
      </button>
      <button aria-label="Close find" title="Close find (Esc)" onClick={close}>
        <X />
      </button>
    </div>,
    root,
  );
}
