import { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  LayoutDashboard,
  GitBranch,
  Workflow,
  ChartColumn,
  CircleHelp,
  MoreHorizontal,
  ScanSearch,
  CircleCheck,
  ChevronDown,
  FolderGit2,
  Table2,
  GitPullRequest,
  Layers3,
  MessagesSquare,
  RefreshCw,
  Settings2,
  SquareTerminal,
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
  type Pattern,
} from "./api";
import { Conversations, type SearchState } from "./conversations";
import { Dialog, Settings } from "./common";
import { Skills, Improvements } from "./review";
import { AgentConfiguration } from "./configuration";
import { FindInPage } from "./find";
import { Deployments } from "./deployments";
import { useDiscoverySchedule, scheduledTests } from "./automatic";
import { useVerification } from "./verification";
import { Discoveries, type DiscoveryFolder } from "./discoveries";
import { Evolution } from "./evolution";
import { Overview } from "./overview";
import { useLocalChecks } from "./evaluations";
import { Metrics } from "./metrics";
import { useSubscription } from "./subscription";
import { navigation } from "./navigation";
import { About } from "./about";
import "./style.css";

const blank: SearchState = {
  filters: defaults,
  matches: { items: [], more: false, skipped: 0, cancelled: false },
  turns: [],
  focus: "",
};
const { checkout, resume } = document.body.dataset;
const icons = {
  Conversations: MessagesSquare,
  Library: Workflow,
  "Improvement history": GitPullRequest,
  Deployments: Table2,
  About: CircleHelp,
};
type Tab =
  | "Skills"
  | typeof navigation.home
  | typeof navigation.discoveries
  | typeof navigation.terminal
  | typeof navigation.evolution
  | typeof navigation.metrics
  | (typeof navigation.more)[number];

// pywebview runs calls on separate threads. Keep tab changes in display order.
let terminalChange = Promise.resolve();
function Codex({
  project,
  covered,
  activity,
  subscription,
  switchTarget,
}: {
  project: string;
  covered: boolean;
  activity: React.ReactNode;
  subscription: React.ReactNode;
  switchTarget?: () => void;
}) {
  const [failure, setFailure] = useState("");
  const [attempt, retry] = useState(0);
  useEffect(() => {
    if (covered) return;
    let active = true;
    setFailure("");
    terminalChange = terminalChange
      .then(() => call("codex_tab", project))
      .catch((e) => {
        if (active) setFailure(e.message);
      });
    return () => {
      active = false;
      terminalChange = terminalChange
        .then(() => call("codex_tab", null))
        .catch(() => {});
    };
  }, [project, covered, attempt]);
  return (
    <>
      <main className="codexTab" aria-label="Codex terminal">
        {failure ? (
          <div role="alert">
            <h2>Couldn’t open Codex</h2>
            <p>{failure}</p>
            <button onClick={() => retry((n) => n + 1)}>Try again</button>
          </div>
        ) : (
          !covered && "Opening Codex…"
        )}
      </main>
      <div className="status codexBar">
        <SquareTerminal />
        {checkout && !switchTarget && <span>Editing Obo</span>}
        {checkout && switchTarget && (
          <button
            className="link"
            title={
              project === checkout ? "Return to the active project" : checkout
            }
            onClick={switchTarget}
          >
            {project === checkout ? "Project Codex" : "Edit Obo"}
          </button>
        )}
        <span title={project}>{project}</span>
        {activity || <span>Ctrl+Shift+C to copy · Ctrl+Shift+V to paste</span>}
        {subscription}
      </div>
    </>
  );
}
function App() {
  const [tab, select] = useState<Tab>(navigation.home);
  const [discoveryFolder, setDiscoveryFolder] =
    useState<DiscoveryFolder>("inbox");
  const [configurationStart, setConfigurationStart] = useState<
    Pattern | "integrity"
  >();
  const [initialPattern, focusPattern] = useState("");
  function openDiscoveries(folder: DiscoveryFolder = "inbox", pattern = "") {
    focusPattern(pattern);
    setDiscoveryFolder(folder);
    select(navigation.discoveries);
  }
  const [editingObo, editObo] = useState(resume === "obo");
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
  const subscribed = info.config.connection?.provider === "codex";
  const subscription = useSubscription(project, subscribed);
  const schedule = useDiscoverySchedule(info, update);
  const monitor = useVerification(info);
  const localChecks = useLocalChecks(info, tab === navigation.home);
  async function refreshSchedule() {
    if (info.schedule_scope) update(await call("info"));
  }

  useEffect(() => {
    if (
      info.schedule_scope ||
      (tab !== navigation.home &&
        tab !== navigation.discoveries &&
        tab !== navigation.metrics) ||
      !stats ||
      settings ||
      busy
    )
      return;
    const timer = window.setInterval(
      () => {
        if (!document.hidden && !document.querySelector('[role="dialog"]')) {
          refresh();
        }
      },
      5 * 60 * 1000,
    );
    return () => window.clearInterval(timer);
  }, [tab, stats, settings, busy, state.filters, info.schedule_scope]);

  useEffect(() => {
    window.addEventListener("unhandledrejection", (e) => {
      e.preventDefault();
      warn(e.reason?.message || "Action failed.");
    });
    async function boot() {
      const data = await call("info");
      update(data);
      if (!data.config.project || data.needs_setup) return options();
      if (!resume || !data.report) await refresh();
      if (resume === "obo" || resume === navigation.terminal)
        select(navigation.terminal);
      else if (resume === navigation.discoveries) openDiscoveries();
      else if (resume === navigation.evolution) select(navigation.evolution);
      else if (resume === navigation.metrics) select(navigation.metrics);
      else if (resume === "Conversations") await conversations();
      else if (resume === "Skills") await browse();
      else if (resume === "Improvement history") await improvements();
      else if (resume === "Deployments") deployments();
      else if (resume === "Library" || resume === "About") select(resume);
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
    if (tab === "Library") return bump((n) => n + 1);
    if (tab === "Deployments") {
      deployments(origin);
      return;
    }
    wait("Refreshing history…");
    try {
      update(await call("refresh"));
      if (tab === "Conversations") await find(state.filters);
      if (tab === "Skills") await browse(refs, skillList.context?.ref);
      if (tab === "Improvement history") await improvements();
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
      if (tab === "Improvement history") await improvements();
      else if (tab === "Conversations") await find(state.filters);
      else if (tab === "Deployments") deployments(origin);
      else if (tab === "Library") bump((n) => n + 1);
      else if (tab === "Skills") await browse(refs, skillList.context?.ref);
      return;
    }
    choose([]);
    setConfigurationStart(undefined);
    editObo(false);
    setSkill(undefined);
    set(blank);
    display(undefined);
    history([]);
    if (tab === "Deployments") deployments(origin);
    else if (tab === "Library") bump((n) => n + 1);
    else if (tab !== navigation.metrics && tab !== "About")
      select(navigation.home);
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
    const source = data.skills.find((s) => s.managed && s.id === targetId);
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
    select("Improvement history");
  }
  async function improvements() {
    const list = await call("reviews");
    history(list);
    const id = list.find((e) => e.id === details?.review.id)?.id || list[0]?.id;
    display(id ? await call("inspect", id) : undefined);
    setSkill(undefined);
    select("Improvement history");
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
  };
  return (
    <div
      className="app"
      data-resume={
        checkout && (tab === navigation.terminal && editingObo ? "obo" : tab)
      }
    >
      <FindInPage key={tab} terminal={tab === navigation.terminal} />
      <nav>
        <div className="brand">
          <Layers3 />
          Obo
        </div>
        <button
          disabled={!project}
          aria-label="Project overview"
          className={tab === navigation.home ? "current" : ""}
          aria-pressed={tab === navigation.home}
          onClick={() => select(navigation.home)}
        >
          <LayoutDashboard /> {navigation.home}
        </button>
        <button
          disabled={!project}
          aria-label={navigation.discoveries}
          className={tab === "Discoveries" ? "current" : ""}
          onClick={() => openDiscoveries()}
        >
          <ScanSearch /> Discoveries
        </button>
        <button
          disabled={!project}
          aria-label="Codex"
          title="Open interactive Codex CLI in this project"
          className={tab === navigation.terminal ? "current" : ""}
          aria-pressed={tab === navigation.terminal}
          onClick={() => select(navigation.terminal)}
        >
          <SquareTerminal /> {navigation.terminal}
        </button>
        <button
          disabled={!project}
          aria-label={navigation.metrics}
          className={tab === navigation.metrics ? "current" : ""}
          aria-pressed={tab === navigation.metrics}
          onClick={() => select(navigation.metrics)}
        >
          <ChartColumn /> {navigation.metrics}
        </button>
        <button
          disabled={!project}
          aria-label={navigation.evolution}
          className={tab === navigation.evolution ? "current" : ""}
          aria-pressed={tab === navigation.evolution}
          onClick={() => select(navigation.evolution)}
        >
          <GitBranch /> {navigation.evolution}
        </button>
        {(tab === "Skills" || navigation.more.some((name) => name === tab)) && (
          <span className="toolName">/ {tab}</span>
        )}
        <div className="spacer" />
        {project && (
          <>
            <div className="project">
              <FolderGit2 />
              <select
                aria-label="Active project"
                disabled={!!schedule.activity}
                title={project}
                value={project}
                onChange={async (e) => {
                  const result = await call("switch", e.target.value);
                  if ("draft" in result) {
                    configure(result.draft);
                  } else await activate(result);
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
              <ChevronDown />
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
              {navigation.more.map((name) => {
                const Icon = icons[name];
                return (
                  <button
                    key={name}
                    aria-current={tab === name ? "page" : undefined}
                    onClick={() => {
                      expand(false);
                      if (name === "Conversations") return conversations();
                      if (name === "Improvement history") return improvements();
                      if (name === "Library") setConfigurationStart(undefined);
                      if (name === "Deployments") return deployments();
                      select(name);
                    }}
                  >
                    <Icon />
                    {name}
                  </button>
                );
              })}
            </div>
          )}
        </div>
      </nav>
      {tab === "About" && (
        <About
          info={info}
          report={() => showReport(true)}
          settings={options}
          discoveries={() => openDiscoveries()}
          library={() => {
            setConfigurationStart(undefined);
            select("Library");
          }}
        />
      )}
      {tab === navigation.home && project && stats && (
        <Overview
          local={localChecks.report}
          check={localChecks.check}
          activate={activate}
          integrity={() => {
            setConfigurationStart("integrity");
            select("Library");
          }}
          key={JSON.stringify([
            project,
            info.config.source,
            info.config.worktrees,
          ])}
          info={info}
          running={!!schedule.activity}
          resume={schedule.resume}
          open={(id) => openDiscoveries("inbox", id)}
          conversation={open}
          metrics={() => select(navigation.metrics)}
          settings={options}
        />
      )}
      {tab === navigation.evolution &&
        project &&
        stats &&
        info.config.source && (
          <Evolution
            conversation={open}
            settings={options}
            key={JSON.stringify([project, info.config.source])}
            project={project}
            source={info.config.source}
            local={localChecks.report}
            info={info}
            activate={activate}
            overview={() => select(navigation.home)}
            integrity={() => {
              setConfigurationStart("integrity");
              select("Library");
            }}
          />
        )}
      {tab === navigation.metrics && project && stats && (
        <Metrics
          key={JSON.stringify([
            project,
            info.config.source,
            info.config.worktrees,
            revision,
          ])}
          report={stats}
          remaining={
            info.config.schedule?.mode === "automatic" ||
            scheduledTests(info.config.schedule)
              ? info.schedule_status?.remaining
              : undefined
          }
          info={info}
          verification={monitor.snapshot}
          running={!!schedule.activity}
          resume={schedule.resume}
          discoveries={openDiscoveries}
          improvements={improvements}
          conversations={async (day) => {
            await find({ ...defaults, after: day, before: day });
            select("Conversations");
          }}
        />
      )}
      {tab === "Discoveries" && project && stats && (
        <Discoveries
          key={JSON.stringify([
            project,
            info.config.source,
            revision,
            discoveryFolder,
          ])}
          info={info}
          initialFolder={discoveryFolder}
          initialPattern={initialPattern}
          configuration={(card) => {
            setConfigurationStart(card);
            select("Library");
          }}
          monitor={monitor}
          running={!!schedule.activity}
          resume={schedule.resume}
          refreshSchedule={refreshSchedule}
          open={open}
          settings={options}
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
      {tab === "Improvement history" && (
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
      {tab === "Library" && project && (
        <AgentConfiguration
          update={update}
          initial={
            configurationStart === "integrity" ? undefined : configurationStart
          }
          integrity={configurationStart === "integrity"}
          key={project}
          revision={revision}
          info={info}
          open={open}
          selected={refs}
          skill={(id, sha) => browse(refs, "", id, sha)}
        />
      )}
      {tab === "Deployments" && project && (
        <Deployments
          key={revision}
          project={project}
          origin={origin}
          locate={locate}
          related={async (name, id) => {
            await find({ ...defaults, related: { name, id } });
            setSkill(undefined);
            select("Conversations");
          }}
        />
      )}
      {tab === navigation.terminal && project ? (
        <Codex
          project={editingObo && checkout ? checkout : project}
          switchTarget={
            checkout && checkout !== project
              ? () => editObo(!editingObo)
              : undefined
          }
          covered={
            more || !!settings || report || !!error || !!subscription.panel
          }
          activity={schedule.activity}
          subscription={subscription.button}
        />
      ) : (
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
          {schedule.activity ||
            (schedule.label && (
              <button className="link" onClick={() => openDiscoveries()}>
                {schedule.label}
              </button>
            ))}
          <span title={project}>{project}</span>
          {!subscribed && (
            <span>{info.config.connection?.model || "Analysis off"}</span>
          )}
          {subscription.button}
        </div>
      )}
      {subscription.panel}
      {settings && (
        <Settings
          info={info}
          draft={settings}
          close={() => {
            configure(undefined);
          }}
          activate={activate}
          deleted={() => {
            void refreshSchedule();
            history([]);
            display(undefined);
            setSkill(undefined);
            configure(undefined);
            openDiscoveries();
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
