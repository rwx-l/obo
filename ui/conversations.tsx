import { useState, useEffect } from "react";
import {
  Search,
  SlidersHorizontal,
  Check,
  ChevronLeft,
  ChevronRight,
  BookOpen,
  MessagesSquare,
} from "lucide-react";
import { call, defaults, type Turn, type Filters, type Matches } from "./api";
import { Speaker } from "./common";

function matchReason(turn?: Turn) {
  const signal = turn?.signal;
  if (!signal) return "Context";
  return `${signal.event} · L${signal.line}${signal.via_alias ? " (linked path)" : ""}`;
}

function Mark({ text, filters }: { text: string; filters: Filters }) {
  const terms = filters.literal
    ? [filters.q]
    : filters.q.match(/[\p{L}\p{N}_]+/gu) || [];
  if (!terms.length || !filters.q.trim()) return <>{text}</>;
  const pattern = terms
    .map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))
    .join("|");
  return (
    <>
      {text
        .split(new RegExp("(" + pattern + ")", "ig"))
        .map((s, i) => (i % 2 ? <mark key={i}>{s}</mark> : s))}
    </>
  );
}
export type SearchState = {
  filters: Filters;
  matches: Matches;
  turns: Turn[];
  focus: string;
};
type Props = {
  state: SearchState;
  refs: string[];
  toggle: (ref: string) => void;
  review: () => void;
  sources: (ref: string) => void;
  open: (ref: string) => void;
  find: (f: Filters) => Promise<void>;
  visible: boolean;
  clear: () => void;
};
export function Conversations({
  state,
  refs,
  toggle,
  review,
  sources,
  open,
  find,
  visible,
  clear,
}: Props) {
  const { filters, matches, turns, focus } = state;
  const [f, set] = useState(filters);
  const [advanced, show] = useState(false);
  const [scanning, scan] = useState(false);
  const [count, progress] = useState(0);
  useEffect(() => {
    set(filters);
    if (filters.after && filters.after === filters.before) show(true);
  }, [filters]);
  useEffect(() => {
    if (focus)
      document
        .getElementById("turn-" + focus)
        ?.scrollIntoView({ block: "nearest" });
  }, [focus, turns]);
  async function search(next: Filters) {
    progress(0);
    scan(true);
    const timer = setInterval(
      async () => progress((await call("progress")).scanned),
      200,
    );
    try {
      await find(next);
    } finally {
      clearInterval(timer);
      scan(false);
    }
  }
  return (
    <section hidden={!visible} className="split">
      <aside>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            search({ ...f, offset: 0 });
          }}
        >
          <div className="row">
            <h2>{filters.related ? "Related replies" : "Search history"}</h2>
            <button
              type="button"
              aria-label="Filters"
              className={advanced ? "tinted" : "icon"}
              onClick={() => show(!advanced)}
            >
              <SlidersHorizontal />
            </button>
          </div>
          {filters.related && (
            <div className="relatedSource">
              <b>{filters.related.name}</b>
              <small>
                First Codex reply after each recorded file read or skill block.
              </small>
              <button
                type="button"
                className="link"
                onClick={() => search(defaults)}
              >
                Show all turns
              </button>
            </div>
          )}
          <div className="search">
            <input
              aria-label="Search conversations"
              type="search"
              placeholder={
                f.related
                  ? "Filter related replies"
                  : f.literal
                    ? "Exact text, e.g. --format"
                    : 'Words or "a phrase"'
              }
              value={f.q}
              maxLength={400}
              onChange={(e) => set({ ...f, q: e.target.value })}
            />
            <button
              className="primary"
              title="Search"
              aria-label="Search"
              disabled={scanning}
            >
              <Search />
            </button>
          </div>
          <div className="segment">
            {["Ranked", "Literal"].map((name, i) => (
              <button
                key={i}
                type="button"
                aria-pressed={f.literal === !!i}
                onClick={() => set({ ...f, literal: !!i })}
              >
                {name}
              </button>
            ))}
          </div>
          {advanced && (
            <div className="filters">
              {!f.related && (
                <select
                  aria-label="Speaker"
                  value={f.role}
                  onChange={(e) => set({ ...f, role: e.target.value })}
                >
                  <option value="">All speakers</option>
                  <option value="user">You</option>
                  <option value="assistant">Codex</option>
                </select>
              )}
              <input
                aria-label="Session"
                placeholder="Session ID"
                value={f.session}
                onChange={(e) => set({ ...f, session: e.target.value })}
              />
              <label>
                From
                <input
                  type="date"
                  value={f.after}
                  onChange={(e) => set({ ...f, after: e.target.value })}
                />
              </label>
              <label>
                Through
                <input
                  type="date"
                  value={f.before}
                  onChange={(e) => set({ ...f, before: e.target.value })}
                />
              </label>
              <button
                type="button"
                onClick={() => {
                  const next = {
                    ...f,
                    role: "",
                    session: "",
                    after: "",
                    before: "",
                    offset: 0,
                  };
                  set(next);
                  search(next);
                }}
              >
                Clear filters
              </button>
              <button>Apply filters</button>
            </div>
          )}
        </form>
        <div className="row caption">
          {scanning ? (
            <>
              {count} checked
              <button onClick={() => call("cancel")}>Cancel</button>
            </>
          ) : (
            <>
              {matches.cancelled
                ? "Cancelled"
                : filters.related
                  ? "Related turns"
                  : filters.q
                    ? "Matches"
                    : "Recent turns"}{" "}
              · {matches.items.length}
              {matches.more ? "+" : ""}
              {(filters.offset > 0 || matches.more) && (
                <div className="actions">
                  <button
                    disabled={!filters.offset}
                    onClick={() =>
                      search({ ...filters, offset: filters.offset - 40 })
                    }
                  >
                    <ChevronLeft />
                  </button>
                  <button
                    disabled={!matches.more}
                    onClick={() =>
                      search({ ...filters, offset: filters.offset + 40 })
                    }
                  >
                    <ChevronRight />
                  </button>
                </div>
              )}
            </>
          )}
        </div>
        {matches.skipped > 0 && (
          <p className="notice">Source changed. Refresh to update results.</p>
        )}
        <div className="scroll results" key={JSON.stringify(filters)}>
          {matches.items.map((t) => (
            <button
              key={t.ref}
              className={"result " + (focus === t.ref ? "active" : "")}
              onClick={() => open(t.ref)}
            >
              <Speaker turn={t} />
              {t.signal && <small className="match">{matchReason(t)}</small>}
              <span className="snippet">
                <Mark text={t.text} filters={filters} />
              </span>
              <small>
                {t.session} · L{t.line}
              </small>
            </button>
          ))}
          {!matches.items.length && !filters.related && (
            <p className="pad">
              No turns found. Try fewer terms or check the import report.
            </p>
          )}
        </div>
      </aside>
      <main>
        {turns.length ? (
          <>
            <header>
              <div>
                <div className="eyebrow">Codex session</div>
                <h3>{turns[0].session}</h3>
              </div>
              <button onClick={() => sources(focus)}>
                <BookOpen />
                Skill context
              </button>
            </header>
            <div className="scroll paper">
              {turns.map((t) => (
                <article
                  className={
                    "turn " +
                    (focus === t.ref ? "focused " : "") +
                    (refs.includes(t.ref) ? "chosen" : "")
                  }
                  key={t.ref}
                  id={"turn-" + t.ref}
                >
                  <div className="row">
                    <Speaker turn={t} />
                    <div className="actions">
                      <button className="link" onClick={() => sources(t.ref)}>
                        View context
                      </button>
                      <button
                        aria-pressed={refs.includes(t.ref)}
                        onClick={() => toggle(t.ref)}
                      >
                        {refs.includes(t.ref) ? (
                          <>
                            <Check />
                            Selected
                          </>
                        ) : (
                          "Select"
                        )}
                      </button>
                    </div>
                  </div>
                  {filters.related && (
                    <small className="match">
                      {matchReason(
                        matches.items.find((item) => item.ref === t.ref),
                      )}
                    </small>
                  )}
                  <p className="plain">
                    <Mark text={t.text} filters={filters} />
                  </p>
                  <button
                    className="source"
                    title={t.native || ""}
                    onClick={() => open(t.ref)}
                  >
                    {t.path} · Line {t.line}
                  </button>
                </article>
              ))}
              {turns.length >= 12 && (
                <div className="row">
                  <button onClick={() => open(turns[0].ref)}>
                    Earlier context
                  </button>
                  <button onClick={() => open(turns.at(-1)!.ref)}>
                    Later context
                  </button>
                </div>
              )}
            </div>
          </>
        ) : (
          <div className="empty">
            <MessagesSquare />
            {filters.related ? (
              <>
                <h2>No related replies found</h2>
                <p>
                  Check your filters or choose Show all turns to search by
                  keyword. A skill listing alone doesn’t tell us whether Codex
                  read it.
                </p>
              </>
            ) : (
              <>
                <h2>Find a correction</h2>
                <p>
                  Search a command, a phrase or a decision. Open a turn to read
                  it in context.
                </p>
              </>
            )}
          </div>
        )}
        <footer>
          <div className="actions">
            <b>{refs.length} selected</b>
            {!!refs.length && (
              <button className="link" onClick={clear}>
                Clear
              </button>
            )}
          </div>
          <button className="primary" disabled={!refs.length} onClick={review}>
            <BookOpen />
            Review skill
          </button>
        </footer>
      </main>
    </section>
  );
}
