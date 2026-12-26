import { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  BookOpen,
  MoreHorizontal,
  ScanSearch,
  CircleCheck,
  FolderGit2,
  Table2,
  GitPullRequest,
  Layers3,
  MessagesSquare,
  RefreshCw,
  Settings2,
  X,
} from "lucide-react";
import {
  call,
  defaults,
  short,
  type Details,
  type Entry,
  type Filters,
  type Info,
  type Skill,
  type Draft,
  type Turn,
  type Catalog,
} from "./api";
import { Conversations, type SearchState } from "./conversations";
import { Dialog, Settings } from "./common";
import { Skills, Improvements } from "./review";
import { Deployments } from "./deployments";
import { Discoveries } from "./discoveries";
import "./style.css";

const blank: SearchState = {
  filters: defaults,
  matches: { items: [], more: false, skipped: 0, cancelled: false },
  turns: [],
  focus: "",
};
const tools = [
  ["Conversations", MessagesSquare],
  ["Skills", BookOpen],
  ["Improvements", GitPullRequest],
  ["Deployments", Table2],
] as const;
function App() {
  const [tab, select] = useState<"Discoveries" | (typeof tools)[number][0]>(
    "Discoveries",
  );
  const [more, expand] = useState(false);
  const menu = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!more) return;
    function outside(event: PointerEvent) {
      if (!menu.current?.contains(event.target as Node)) expand(false);
    }
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, [more]);
  const [info, update] = useState<Info>({ config: {}, profiles: [] });
  const [settings, configure] = useState<Draft>();
  const [report, showReport] = useState(false);
  const [error, warn] = useState("");
  const [busy, wait] = useState("");
  const [state, set] = useState(blank);
  const [refs, choose] = useState<string[]>([]);
  const [origin, locate] = useState("");
  function deployments(path = "") {
    locate(path);
    select("Deployments");
    bump((n) => n + 1);
  }
  const [skill, setSkill] = useState<Skill>();
  const [skillList, catalog] = useState<Catalog>({ skills: [], warnings: [] });
  const [revision, bump] = useState(0);
  const [turns, evidence] = useState<Turn[]>([]);
  const [entries, history] = useState<Entry[]>([]);
  const [details, display] = useState<Details>();
  const stats = info.report;
  const project = info.config.project;

  useEffect(() => {
    if (tab !== "Discoveries" || !stats || settings || busy) return;
    const timer = window.setInterval(
      () => {
        if (!document.hidden && !document.querySelector('[role="dialog"]')) {
          refresh();
        }
      },
      5 * 60 * 1000,
    );
    return () => window.clearInterval(timer);
  }, [tab, stats, settings, busy, state.filters]);

  useEffect(() => {
    window.addEventListener("unhandledrejection", (e) => {
      e.preventDefault();
      warn(e.reason?.message || "Action failed.");
    });
    async function boot() {
      const data = await call("info");
      update(data);
      if (data.config.project && !data.needs_setup) await refresh();
      else await options();
    }
    boot();
  }, []);
  async function options() {
    configure(await call("settings"));
  }
  async function find(filters: Filters) {
    const matches = await call("search", filters);
    if (matches.cancelled) {
      set((s) => ({ ...s, matches }));
      return;
    }
    const focus = matches.items[0]?.ref || "";
    const turns = focus ? await call("context", focus) : [];
    set({ filters, matches, focus, turns });
  }
  async function refresh() {
    if (tab === "Deployments") {
      deployments(origin);
      return;
    }
    wait("Refreshing history…");
    try {
      update(await call("refresh"));
      if (tab === "Conversations") await find(state.filters);
      if (tab === "Skills") await browse(refs, skillList.context?.ref);
      if (tab === "Improvements") await improvements();
    } finally {
      wait("");
    }
  }
  async function activate(data: Info) {
    configure(undefined);
    update(data);
    warn("");
    if (
      project &&
      project === data.config.project &&
      info.config.source === data.config.source &&
      JSON.stringify(info.config.worktrees) ===
        JSON.stringify(data.config.worktrees)
    ) {
      if (tab === "Improvements") await improvements();
      else if (tab === "Conversations") await find(state.filters);
      else if (tab === "Deployments") deployments(origin);
      else if (tab === "Skills") await browse(refs, skillList.context?.ref);
      return;
    }
    choose([]);
    setSkill(undefined);
    set(blank);
    display(undefined);
    history([]);
    if (tab === "Deployments") deployments(origin);
    else select("Discoveries");
    warn("");
  }
  async function conversations() {
    if (!state.focus) await find(state.filters);
    select("Conversations");
  }
  async function open(ref: string) {
    await conversations();
    const turns = await call("context", ref);
    set((s) => ({ ...s, turns, focus: ref }));
  }
  async function browse(
    ids = refs,
    focus = ids.at(-1) || state.focus,
    targetId = skill?.id,
    expected?: string,
    external = false,
  ) {
    const data = await call("catalog", ids, focus, external);
    const source = data.skills.find((s) => s.registered && s.id === targetId);
    const target = source ? await call("skill", source.id, ids) : undefined;
    if (
      (expected && expected !== target?.sha256) ||
      (target && target.sha256 !== source?.sha256)
    ) {
      throw new Error("The skill changed. Refresh before reviewing it.");
    }
    catalog(data);
    bump((n) => n + 1);
    evidence(await call("evidence", ids));
    history(await call("reviews"));
    setSkill(target);
    select("Skills");
  }
  async function inspect(id: string) {
    display(await call("inspect", id));
    history(await call("reviews"));
    setSkill(undefined);
    select("Improvements");
  }
  async function improvements() {
    const list = await call("reviews");
    history(list);
    const id = list.find((e) => e.id === details?.review.id)?.id || list[0]?.id;
    display(id ? await call("inspect", id) : undefined);
    setSkill(undefined);
    select("Improvements");
  }
  function toggle(id: string) {
    choose((ids) =>
      ids.includes(id) ? ids.filter((n) => n !== id) : [...ids, id],
    );
  }
  const shared = {
    entries,
    inspect,
    open,
    selected: refs,
    impact: deployments,
  };
  return (
    <div className="app">
      <nav>
        <div className="brand">
          <Layers3 />
          Obo
        </div>
        <button
          disabled={!project}
          className={tab === "Discoveries" ? "current" : ""}
          onClick={() => select("Discoveries")}
        >
          <ScanSearch /> Discoveries
        </button>
        {tab !== "Discoveries" && (
          <span className="toolName">
            / {tab === "Improvements" ? "Improvement history" : tab}
          </span>
        )}
        <div className="spacer" />
        {project && (
          <>
            <div className="project">
              <FolderGit2 />
              <select
                aria-label="Active project"
                title={project}
                value={project}
                onChange={async (e) => {
                  const result = await call("switch", e.target.value);
                  if ("draft" in result) configure(result.draft);
                  else await activate(result);
                }}
              >
                {info.profiles.map((p) => (
                  <option key={p} value={p}>
                    {short(p)}
                    {info.profiles.filter((v) => short(v) === short(p)).length >
                    1
                      ? " · " + p
                      : ""}
                  </option>
                ))}
              </select>
            </div>
            <button
              title="Refresh"
              aria-label="Refresh"
              disabled={!!busy}
              onClick={refresh}
            >
              <RefreshCw />
            </button>
          </>
        )}
        <button title="Settings" aria-label="Settings" onClick={options}>
          <Settings2 />
        </button>
        <div
          className="more"
          ref={menu}
          onBlur={(e) => {
            if (!e.currentTarget.contains(e.relatedTarget)) expand(false);
          }}
          onKeyDown={(e) => {
            if (e.key === "Escape") {
              expand(false);
              trigger.current?.focus();
            }
          }}
        >
          <button
            ref={trigger}
            disabled={!project}
            aria-expanded={more}
            onClick={() => expand(!more)}
          >
            <MoreHorizontal /> More
          </button>
          {more && (
            <div className="tools">
              {tools.map(([name, Icon]) => (
                <button
                  key={name}
                  aria-current={tab === name ? "page" : undefined}
                  onClick={() => {
                    expand(false);
                    if (name === "Conversations") return conversations();
                    if (name === "Skills") return browse();
                    if (name === "Improvements") return improvements();
                    deployments();
                  }}
                >
                  <Icon />
                  {name === "Improvements" ? "Improvement history" : name}
                </button>
              ))}
            </div>
          )}
        </div>
      </nav>
      {tab === "Discoveries" && project && stats && (
        <Discoveries
          key={JSON.stringify([project, info.config.source, revision])}
          info={info}
          open={open}
          settings={options}
          conversations={conversations}
          selected={refs}
        />
      )}
      <Conversations
        state={state}
        refs={refs}
        clear={() => choose([])}
        toggle={toggle}
        review={() => browse()}
        sources={(id) => browse(refs, id, "")}
        open={open}
        find={find}
        visible={tab === "Conversations"}
      />
      {tab === "Skills" && (
        <Skills
          {...shared}
          config={info.config}
          {...skillList}
          skill={skill}
          setSkill={setSkill}
          key={revision}
          focusTurn={(id) => browse(refs, id)}
          inspectExternal={(ref, include) =>
            browse(refs, ref, "", undefined, include)
          }
          registered={(id) => browse(refs, skillList.context?.ref ?? "", id)}
          remove={toggle}
          skip={() => {
            choose([]);
            setSkill(undefined);
            void conversations();
          }}
          turns={turns}
          related={async (source) => {
            if (source) {
              await find({
                ...defaults,
                related: {
                  id: source.id,
                  name: source.name,
                  focus: skillList.context?.ref,
                },
              });
            }
            select("Conversations");
          }}
        />
      )}
      {tab === "Improvements" && (
        <Improvements
          key={details?.review.id}
          {...shared}
          details={details}
          restart={(ids) => {
            choose(ids);
            browse(ids);
          }}
        />
      )}
      {tab === "Deployments" && project && (
        <Deployments
          key={revision}
          project={project}
          origin={origin}
          locate={locate}
          reload={deployments}
          browse={(id, sha) => browse(refs, "", id, sha)}
          related={async (name, id, sha, registered) => {
            const next = registered ? await call("skill", id) : undefined;
            if (next && next.sha256 !== sha)
              throw Error("The skill changed. Refresh before reviewing it.");
            await find({ ...defaults, related: { name, id } });
            setSkill(next);
            select("Conversations");
          }}
          settings={options}
        />
      )}
      <div className="status">
        <button
          className="link"
          onClick={() => showReport(true)}
          disabled={!stats}
        >
          <CircleCheck />
          {busy ||
            (stats
              ? stats.available
                ? stats.count +
                  " turns · " +
                  stats.sessions +
                  (stats.sessions === 1 ? " session" : " sessions")
                : "History unavailable"
              : "Local workspace")}
          {stats && !!Object.keys(stats.notes).length && (
            <b>Review import report</b>
          )}
        </button>
        <span title={project}>{project}</span>
        <span>{info.config.connection?.model || "Analysis off"}</span>
      </div>
      {settings && (
        <Settings
          info={info}
          draft={settings}
          libraryAdded={() => {
            if (tab === "Deployments") deployments(origin);
            if (tab === "Skills") void browse(refs, skillList.context?.ref);
            if (tab === "Discoveries") bump((n) => n + 1);
          }}
          close={() => configure(undefined)}
          activate={activate}
          deleted={() => {
            history([]);
            display(undefined);
            setSkill(undefined);
            configure(undefined);
            select("Discoveries");
            bump((n) => n + 1);
          }}
        />
      )}
      {report && stats && (
        <Dialog title="Import report" close={() => showReport(false)}>
          <div className="scroll pad">
            <code>{info.config.source}</code>
            <p>
              {stats.available
                ? stats.count + " turns across " + stats.sessions + " sessions."
                : "History unavailable. Check the source directory."}
            </p>
            {Object.entries(stats.notes).map(([reason, count]) => (
              <div className="row path" key={reason}>
                <b>{reason}</b>
                {count}
              </div>
            ))}
            {stats.samples.map((line, i) => (
              <code key={i}>{line}</code>
            ))}
          </div>
        </Dialog>
      )}
      {error && (
        <div role="alert" className="error">
          {error}
          <button aria-label="Dismiss" onClick={() => warn("")}>
            <X />
          </button>
        </div>
      )}
    </div>
  );
}
function boot() {
  createRoot(document.getElementById("root")!).render(<App />);
}
if (typeof window.pywebview?.api?.invoke === "function") boot();
else window.addEventListener("pywebviewready", boot, { once: true });
