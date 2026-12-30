import { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrowLeft,
  GitBranch,
  CircleCheck,
  BookOpen,
  ChevronDown,
  FolderGit2,
  Layers3,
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
import { EvidencePicker, type SearchState } from "./conversations";
import { Dialog, Settings } from "./common";
import { Tutorial } from "./tutorial";
import { Skills, ReviewDetail } from "./review";
import { AgentConfiguration } from "./configuration";
import { FindInPage } from "./find";

import { useDiscoverySchedule } from "./automatic";
import { useVerification } from "./verification";
import { Finding } from "./discoveries";
import { Evolution, type Section } from "./evolution";

import { useLocalChecks } from "./evaluations";

import { useSubscription } from "./subscription";
import { navigation } from "./navigation";

import "./style.css";

const blank: SearchState = {
  filters: defaults,
  matches: { items: [], more: false, skipped: 0, cancelled: false },
  turns: [],
  focus: "",
};
const { checkout, resume } = document.body.dataset;
type Tab =
  | "Skills"
  | "Evidence"
  | "Review"
  | "Agent files"
  | "Finding"
  | "Codex"
  | "Evolution";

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
  const [tab, select] = useState<Tab>(
    resume === "obo" || resume === navigation.terminal
      ? navigation.terminal
      : navigation.home,
  );
  const [section, setSection] = useState<Section>("Direction");
  const [finding, setFinding] = useState("");
  const [context, cite] = useState<{ focus: string; turns: Turn[] }>();
  const [configurationStart, setConfigurationStart] = useState<
    Pattern | "integrity"
  >();
  function showFinding(id: string) {
    setFinding(id);
    select("Finding");
  }
  function evolution() {
    if (tab === "Evolution" || tab === "Codex") setSection("Direction");
    select("Evolution");
  }
  function files(target?: Pattern | "integrity") {
    configure(undefined);
    setConfigurationStart(target);
    select("Agent files");
  }
  const [editingObo, editObo] = useState(resume === "obo");
  const [info, update] = useState<Info>({ config: {}, profiles: [] });
  const [settings, configure] = useState<Draft>();
  const [guide, showGuide] = useState<"manual" | "tutorial">();
  const [report, showReport] = useState(false);
  const [error, warn] = useState("");
  const [busy, wait] = useState("");
  const [state, set] = useState(blank);
  const [refs, choose] = useState<string[]>([]);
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
  const localChecks = useLocalChecks(info, tab === "Evolution");
  const active = !!project && !!stats && !info.needs_setup;
  useEffect(() => {
    if (active) void monitor.check();
  }, [monitor.check, active, info, tab]);
  const attention = monitor.work.attention + monitor.work.pending;
  async function refreshSchedule() {
    if (info.schedule_scope) update(await call("info"));
  }

  useEffect(() => {
    if (
      info.schedule_scope ||
      tab !== "Evolution" ||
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
    if (tab === "Agent files") return bump((n) => n + 1);

    wait("Refreshing history…");
    try {
      update(await call("refresh"));
      if (tab === "Evidence") await find(state.filters);
      if (tab === "Skills") await browse(refs, skillList.context?.ref);
      if (tab === "Review") await inspect(details!.review.id);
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
      if (tab === "Review") await inspect(details!.review.id);
      else if (tab === "Evidence") await find(state.filters);
      else if (tab === "Agent files") bump((n) => n + 1);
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
    cite(undefined);
    setSection("Direction");
    select(navigation.home);
    warn("");
  }
  async function evidencePicker() {
    if (!state.focus) await find(state.filters);
    select("Evidence");
  }
  async function open(ref: string) {
    cite({ focus: ref, turns: await call("context", ref) });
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
    select("Review");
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
          disabled={!active}
          aria-label={navigation.evolution}
          className={tab !== navigation.terminal ? "current" : ""}
          aria-pressed={tab !== navigation.terminal}
          onClick={evolution}
        >
          <GitBranch /> {navigation.evolution}
          {(attention > 0 ||
            info.schedule_status?.paused ||
            (info.schedule_status?.reason &&
              info.config.schedule?.mode === "notify")) && (
            <span className="attentionDot" title="Needs attention" />
          )}
        </button>
        <button
          disabled={!active}
          aria-label="Codex"
          title="Open interactive Codex CLI in this project"
          className={tab === navigation.terminal ? "current" : ""}
          aria-pressed={tab === navigation.terminal}
          onClick={() => select(navigation.terminal)}
        >
          <SquareTerminal /> {navigation.terminal}
        </button>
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
        <button
          title="User manual and tutorial"
          aria-label="Docs"
          onClick={() => showGuide("manual")}
        >
          <BookOpen /> Docs
        </button>
        <button title="Settings" aria-label="Settings" onClick={options}>
          <Settings2 />
        </button>
      </nav>
      {tab !== "Codex" && tab !== "Evolution" && (
        <div className="detailBar">
          <button className="link" onClick={evolution}>
            <ArrowLeft />
            Back to {section}
          </button>
          {tab === "Agent files" &&
            configurationStart &&
            configurationStart !== "integrity" && (
              <button
                className="link"
                onClick={() => showFinding(configurationStart.id)}
              >
                Back to finding
              </button>
            )}
          <span>{tab}</span>
        </div>
      )}
      {tab === "Evolution" && active && project && info.config.source && (
        <Evolution
          conversation={open}
          settings={options}
          key={JSON.stringify([project, info.config.source])}
          project={project}
          source={info.config.source}
          local={localChecks.report}
          info={info}
          activate={activate}
          tab={section}
          select={setSection}
          integrity={() => files("integrity")}
          open={showFinding}
          inspect={inspect}
          monitor={monitor}
          running={!!schedule.activity}
          resume={schedule.resume}
          refreshSchedule={refreshSchedule}
          evidence={evidencePicker}
        />
      )}
      {tab === "Finding" && project && stats && (
        <Finding
          key={finding}
          info={info}
          initialPattern={finding}
          configuration={files}
          monitor={monitor}
          open={open}
          settings={options}
          selected={refs}
        />
      )}
      <EvidencePicker
        state={state}
        refs={refs}
        clear={() => choose([])}
        toggle={toggle}
        review={() => browse()}
        sources={(id) => browse(refs, id, "")}
        open={async (ref) => {
          const turns = await call("context", ref);
          set((s) => ({ ...s, turns, focus: ref }));
        }}
        find={find}
        visible={tab === "Evidence"}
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
            void evidencePicker();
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
            select("Evidence");
          }}
        />
      )}
      {tab === "Review" && details && (
        <main className="reviewDetail">
          <ReviewDetail
            key={details.review.id}
            {...shared}
            details={details}
            restart={(ids) => {
              choose(ids);
              browse(ids);
            }}
          />
        </main>
      )}
      {tab === "Agent files" && project && (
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
      {tab === navigation.terminal && active && project ? (
        <Codex
          project={editingObo && checkout ? checkout : project}
          switchTarget={
            checkout && checkout !== project
              ? () => editObo(!editingObo)
              : undefined
          }
          covered={
            !!guide || !!settings || report || !!error || !!subscription.panel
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
              <button
                className="link"
                onClick={() => {
                  setSection("Direction");
                  select("Evolution");
                }}
              >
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
          tutorial={() => showGuide("tutorial")}
          draft={settings}
          files={() => files()}
          report={() => showReport(true)}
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
            setSection("Direction");
            select("Evolution");
            bump((n) => n + 1);
          }}
        />
      )}
      {guide && <Tutorial start={guide} close={() => showGuide(undefined)} />}
      {context && (
        <Dialog title="Source exchange" close={() => cite(undefined)}>
          <div className="scroll pad">
            {context.turns.map((t) => (
              <article
                key={t.ref}
                className={
                  t.ref === context.focus ? "cite highlighted" : "cite"
                }
                ref={(el) => {
                  if (el && t.ref === context.focus)
                    el.scrollIntoView({ block: "center" });
                }}
              >
                <strong>
                  {t.role === "user" ? "You" : "Codex"} · Line {t.line}
                </strong>
                <p className="plain">{t.text}</p>
                <button onClick={() => toggle(t.ref)}>
                  {refs.includes(t.ref) ? "Deselect" : "Select"}
                </button>
              </article>
            ))}
          </div>
        </Dialog>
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
