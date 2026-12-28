import { useLayoutEffect, useMemo, useRef, useState } from "react";
import {
  ArrowDown,
  ArrowUp,
  Columns2,
  List,
  Maximize2,
  Minimize2,
  Search,
  X,
} from "lucide-react";
import "./diff.css";

type Line = { n: number; value: string; eof?: boolean };
type Row = { left?: Line; right?: Line; change?: number; gap?: string };

// Obo emits a single-file unified patch. The two panes share one row and
// scroll container so even wrapped replacements stay aligned.
function align(text: string, unified: boolean, before?: string) {
  const rows: Row[] = [];
  const original = before?.split(/\r?\n/);
  if (original?.at(-1) === "") original.pop();
  const starts: number[] = [];
  let old = 1,
    next = 1,
    added = 0,
    removed = 0;
  let minus: Line[] = [],
    plus: Line[] = [];
  let previous: Line | undefined;
  function flush() {
    if (!minus.length && !plus.length) return;
    const change = starts.length;
    starts.push(rows.length);
    if (unified) {
      for (const left of minus) rows.push({ left, change });
      for (const right of plus) rows.push({ right, change });
    } else {
      for (let i = 0; i < Math.max(minus.length, plus.length); i++)
        rows.push({ left: minus[i], right: plus[i], change });
    }
    minus = [];
    plus = [];
  }
  function context(value: string) {
    const left = { n: old++, value },
      right = { n: next++, value };
    rows.push({ left, right });
    previous = right;
  }
  function fill(until: number) {
    if (original)
      while (old < until && old <= original.length) context(original[old - 1]);
  }
  const lines = text.split(/\r?\n/);
  for (const raw of lines.slice(2)) {
    const range = /^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@/.exec(raw);
    if (range) {
      flush();
      const start = Number(range[1]) + (range[2] === "0" ? 1 : 0);
      fill(start);
      if (!original) rows.push({ gap: raw });
      old = start;
      next = Number(range[3]) + (range[4] === "0" ? 1 : 0);
    } else if (raw[0] === "-") {
      previous = { n: old++, value: raw.slice(1) };
      minus.push(previous);
      removed++;
    } else if (raw[0] === "+") {
      previous = { n: next++, value: raw.slice(1) };
      plus.push(previous);
      added++;
    } else if (raw[0] === " ") {
      flush();
      context(raw.slice(1));
    } else if (raw.startsWith("\\ No newline") && previous) previous.eof = true;
  }
  flush();
  if (original) fill(original.length + 1);
  return { rows, starts, added, removed };
}

function highlight(value: string, query: string) {
  if (!query) return value;
  const pattern = new RegExp(
    "(" + query.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + ")",
    "gi",
  );
  return value
    .split(pattern)
    .map((part, i) => (i % 2 ? <mark key={i}>{part}</mark> : part));
}

function content(value: string, other: string | undefined, query: string) {
  if (!other || query || value === other) return highlight(value, query);
  let start = 0,
    end = 0;
  const limit = Math.min(value.length, other.length);
  while (start < limit && value[start] === other[start]) start++;
  while (end < limit - start && value.at(-end - 1) === other.at(-end - 1))
    end++;
  // Never split a UTF-16 surrogate pair across highlight elements.
  if (start && /[\uD800-\uDBFF]/.test(value[start - 1])) start--;
  if (end && /[\uDC00-\uDFFF]/.test(value[value.length - end])) end--;
  if (!start && !end) return value;
  return (
    <>
      {value.slice(0, start)}
      <em>{value.slice(start, value.length - end)}</em>
      {value.slice(value.length - end)}
    </>
  );
}

type Props = { text: string; before?: string; left?: string; right?: string };
export function Diff({
  text,
  before,
  left = "Original",
  right = "Proposed",
}: Props) {
  // Keep giant patches readable without creating thousands of interactive rows.
  if (text.length > 500000 || text.split("\n", 5001).length > 5000)
    return <pre className="diff rawDiff">{text}</pre>;
  return <Comparison text={text} before={before} left={left} right={right} />;
}

function Comparison({ text, before, left, right }: Props) {
  const [unified, mode] = useState(before === "");
  const [full, expand] = useState(false);
  const [searching, find] = useState(false);
  const [query, search] = useState("");
  const [position, select] = useState(0);
  const [match, choose] = useState(0);
  const [all, showAll] = useState(false);
  const viewport = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const modal = useRef<HTMLDialogElement>(null);
  const canExpand =
    !!before &&
    before.length < 300000 &&
    before.split("\n", 2501).length <= 2500;
  const { rows, starts, added, removed } = useMemo(
    () => align(text, unified, canExpand && all ? before : undefined),
    [text, unified, canExpand, all, before],
  );
  const hits = useMemo(() => {
    if (!query) return [];
    const needle = query.toLowerCase();
    return rows.flatMap((r, i) =>
      r.left?.value.toLowerCase().includes(needle) ||
      r.right?.value.toLowerCase().includes(needle)
        ? [i]
        : [],
    );
  }, [query, rows]);
  const current = Math.min(position, starts.length - 1);
  const currentHit = Math.min(match, hits.length - 1);
  const active = query ? hits[currentHit] : starts[current];
  useLayoutEffect(() => {
    if (full) modal.current?.showModal();
  }, [full]);
  useLayoutEffect(() => {
    const box = viewport.current;
    if (!box || active === undefined) return;
    const row = box.children[active] as HTMLElement;
    if (row)
      box.scrollTop = Math.max(
        0,
        row.offsetTop - Math.min(65, box.clientHeight / 4),
      );
  }, [active, rows, full]);
  useLayoutEffect(() => {
    if (searching) input.current?.focus();
  }, [full, searching]);
  function move(delta: number) {
    const total = query ? hits.length : starts.length;
    if (total)
      (query ? choose : select)(
        ((query ? currentHit : current) + total + delta) % total,
      );
  }
  function closeSearch() {
    find(false);
    search("");
    choose(0);
  }
  function side(
    line: Line | undefined,
    other: Line | undefined,
    sign: string,
    changed: boolean,
  ) {
    if (!line) return <div className="diffBlank" aria-hidden />;
    const symbol = changed ? sign : "";
    return (
      <div
        className={
          "diffCell " +
          (symbol === "+" ? "diffAdd" : symbol === "-" ? "diffRemove" : "")
        }
      >
        <span className="diffNumber">{line.n}</span>
        <span className="diffValue">
          <i>{symbol}</i>
          {content(line.value, changed ? other?.value : undefined, query)}
          {line.eof && <small> No newline at end of file</small>}
        </span>
      </div>
    );
  }
  const panel = (
    <div
      className="diff"
      role="region"
      aria-label="File comparison"
      tabIndex={0}
      onKeyDown={(event) => {
        if (
          (event.ctrlKey || event.metaKey) &&
          event.key.toLowerCase() === "f"
        ) {
          event.preventDefault();
          find(true);
          input.current?.select();
        } else if (event.key === "Escape" && searching) {
          event.preventDefault();
          closeSearch();
        } else if (
          event.key === "F3" ||
          (event.altKey && ["ArrowDown", "ArrowUp"].includes(event.key))
        ) {
          event.preventDefault();
          move(event.shiftKey || event.key === "ArrowUp" ? -1 : 1);
        }
      }}
    >
      <div className="diffBar">
        <div className="diffModes">
          <button
            title="Side by side"
            aria-label="Side by side"
            aria-pressed={!unified}
            onClick={() => {
              mode(false);
              choose(0);
            }}
          >
            <Columns2 /> <span>Split</span>
          </button>
          <button
            title="Unified diff"
            aria-label="Unified diff"
            aria-pressed={unified}
            onClick={() => {
              mode(true);
              choose(0);
            }}
          >
            <List /> <span>Unified</span>
          </button>
        </div>
        <span className="diffStats">
          <strong>+{added}</strong> <strong>−{removed}</strong>
        </span>
        {canExpand && (
          <button
            className="contextButton"
            aria-pressed={all}
            onClick={() => {
              showAll(!all);
              choose(0);
            }}
          >
            Full file
          </button>
        )}
        <div className="diffNav">
          <button
            title="Previous (Alt+↑)"
            aria-label={query ? "Previous match" : "Previous change"}
            disabled={(query ? hits.length : starts.length) < 2}
            onClick={() => move(-1)}
          >
            <ArrowUp />
          </button>
          <span aria-live="polite">
            {query ? currentHit + 1 : current + 1} /{" "}
            {query ? hits.length : starts.length}
          </span>
          <button
            title="Next (Alt+↓)"
            aria-label={query ? "Next match" : "Next change"}
            disabled={(query ? hits.length : starts.length) < 2}
            onClick={() => move(1)}
          >
            <ArrowDown />
          </button>
        </div>
        <button
          aria-label="Find in diff"
          title="Find in diff"
          aria-pressed={searching}
          onClick={() => (searching ? closeSearch() : find(true))}
        >
          <Search />
        </button>
        <button
          aria-label={full ? "Exit expanded diff" : "Expand diff"}
          title={full ? "Exit expanded diff" : "Expand diff"}
          onClick={() => expand(!full)}
        >
          {full ? <Minimize2 /> : <Maximize2 />}
        </button>
      </div>
      {searching && (
        <div className="diffSearch">
          <input
            type="search"
            ref={input}
            aria-label="Find text in comparison"
            placeholder="Find text · Enter for next match"
            value={query}
            onChange={(e) => {
              search(e.target.value);
              choose(0);
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                move(e.shiftKey ? -1 : 1);
              }
            }}
          />
          <button aria-label="Close search" onClick={closeSearch}>
            <X />
          </button>
        </div>
      )}
      {!unified && (
        <div className="diffTitles">
          <span>{left}</span>
          <span>{right}</span>
        </div>
      )}
      <div className="diffBody">
        <div
          ref={viewport}
          className={"diffLines" + (unified ? " inlineDiff" : "")}
          tabIndex={0}
        >
          {rows.map((row, index) =>
            row.gap ? (
              <div className="diffGap" key={index}>
                {row.gap}
              </div>
            ) : (
              <div
                key={index}
                className={
                  "diffPair" +
                  (query
                    ? index === active
                      ? " found"
                      : ""
                    : row.change === current
                      ? " activeChange"
                      : "")
                }
              >
                {unified ? (
                  row.left ? (
                    side(
                      row.right ?? row.left,
                      undefined,
                      "-",
                      row.change !== undefined,
                    )
                  ) : (
                    side(row.right, undefined, "+", true)
                  )
                ) : (
                  <>
                    {side(row.left, row.right, "-", row.change !== undefined)}
                    {side(row.right, row.left, "+", row.change !== undefined)}
                  </>
                )}
              </div>
            ),
          )}
        </div>
        {starts.length > 1 && (
          <div className="diffMap">
            {starts.map((index, i) => (
              <button
                key={i}
                title={"Change " + (i + 1)}
                aria-label={"Jump to change " + (i + 1)}
                className={i === current ? "current" : ""}
                style={{ top: (index / rows.length) * 96 + "%" }}
                onClick={() => {
                  search("");
                  select(i);
                }}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  );
  return full ? (
    <dialog
      ref={modal}
      className="diffModal"
      aria-label="Expanded comparison"
      onCancel={() => expand(false)}
    >
      {panel}
    </dialog>
  ) : (
    panel
  );
}
