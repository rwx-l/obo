import { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  BookOpen,
  CircleCheck,
  FolderGit2,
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
  type Turn,
  type Summary,
} from "./api";
import { Conversations, type SearchState } from "./conversations";
import { Dialog, Settings } from "./common";
import { Skills, Improvements } from "./review";
import "./style.css";

const blank: SearchState = {
  filters: defaults,
  matches: { items: [], more: false, skipped: 0, cancelled: false },
  turns: [],
  focus: "",
};
const tabs = ["Conversations", "Skills", "Improvements"];
function App() {
  const [tab, select] = useState(0);
  const [info, update] = useState<Info>({ config: {}, profiles: [] });
  const [settings, configure] = useState(false);
  const [report, showReport] = useState(false);
  const [error, warn] = useState("");
  const [busy, wait] = useState("");
  const [state, set] = useState(blank);
  const [refs, choose] = useState<string[]>([]);
  const [skill, setSkill] = useState<Skill>();
  const [skillList, catalog] = useState<{
    skills: Summary[];
    warnings: string[];
  }>({ skills: [], warnings: [] });
  const [turns, evidence] = useState<Turn[]>([]);
  const [entries, history] = useState<Entry[]>([]);
  const [details, display] = useState<Details>();
  const stats = info.report;
  const project = info.config.project;

  useEffect(() => {
    window.addEventListener("unhandledrejection", (e) => {
      e.preventDefault();
      warn(e.reason?.message || "Action failed.");
    });
    async function boot() {
      const data = await call("info");
      update(data);
      if (data.config.project) await refresh();
      else await options();
    }
    boot();
  }, []);
  async function options() {
    await call("settings");
    configure(true);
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
    wait("Refreshing history…");
    try {
      update(await call("refresh"));
      await find(state.filters);
      if (tab === 1) await browse();
      if (tab === 2) await improvements();
    } finally {
      wait("");
    }
  }
  async function activate(data: Info) {
    configure(false);
    update(data);
    warn("");
    if (
      project &&
      project === data.config.project &&
      info.config.source === data.config.source &&
      info.config.skills === data.config.skills &&
      info.config.scope === data.config.scope
    ) {
      if (tab === 2) await improvements();
      else if (tab === 0) await find(state.filters);
      return;
    }
    choose([]);
    setSkill(undefined);
    set(blank);
    display(undefined);
    history([]);
    select(0);
    warn("");
    await find(defaults);
  }
  async function open(ref: string) {
    select(0);
    const turns = await call("context", ref);
    set((s) => ({ ...s, turns, focus: ref }));
  }
  async function browse(ids = refs) {
    const data = await call("catalog", ids);
    const target =
      skill && data.skills.some((s) => s.id === skill.id)
        ? await call("skill", skill.id)
        : undefined;
    catalog(data);
    evidence(await call("evidence", ids));
    history(await call("reviews"));
    setSkill(target);
    select(1);
  }
  async function inspect(id: string) {
    display(await call("inspect", id));
    history(await call("reviews"));
    setSkill(undefined);
    select(2);
  }
  async function improvements() {
    const list = await call("reviews");
    history(list);
    const id = list.find((e) => e.id === details?.review.id)?.id || list[0]?.id;
    display(id ? await call("inspect", id) : undefined);
    setSkill(undefined);
    select(2);
  }
  function toggle(id: string) {
    choose((ids) =>
      ids.includes(id) ? ids.filter((n) => n !== id) : [...ids, id],
    );
  }
  const shared = { entries, inspect, open, selected: refs };
  return (
    <div className="app">
      <nav>
        <div className="brand">
          <Layers3 />
          Obo
        </div>
        {tabs.map((name, i) => (
          <button
            disabled={!project}
            key={i}
            className={i === tab ? "current" : ""}
            onClick={() =>
              i === 0 ? select(0) : i === 1 ? browse() : improvements()
            }
          >
            {[<MessagesSquare />, <BookOpen />, <GitPullRequest />][i]}
            {name}
          </button>
        ))}
        <div className="spacer" />
        {project && (
          <>
            <div className="project">
              <FolderGit2 />
              <select
                aria-label="Active project"
                title={project}
                value={project}
                onChange={async (e) =>
                  activate(await call("switch", e.target.value))
                }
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
      </nav>
      <Conversations
        state={state}
        refs={refs}
        clear={() => choose([])}
        toggle={toggle}
        review={() => browse()}
        open={open}
        find={find}
        visible={tab === 0}
      />
      {tab === 1 && (
        <Skills
          {...shared}
          config={info.config}
          {...skillList}
          skill={skill}
          setSkill={setSkill}
          remove={toggle}
          turns={turns}
          related={(q) => {
            select(0);
            if (q) find({ ...defaults, q, related: true });
          }}
        />
      )}
      {tab === 2 && (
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
          close={() => configure(false)}
          activate={activate}
          deleted={() => {
            history([]);
            display(undefined);
            setSkill(undefined);
            configure(false);
            select(0);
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
