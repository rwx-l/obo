import {
  useEffect,
  useRef,
  useState,
  type Dispatch,
  type ReactNode,
  type SetStateAction,
} from "react";
import {
  call,
  type Info,
  type Schedule,
  type ScanRun,
  type ScanProgress,
} from "./api";

export function scheduledTests(s?: Schedule) {
  return (
    s?.audit ||
    s?.evaluate ||
    s?.experiments === "compare" ||
    s?.experiments === "adopt"
  );
}

export function ScheduleSettings({
  schedule,
  change,
  connected,
  practiceCheck,
}: {
  schedule: Schedule;
  change: (value: Schedule) => void;
  connected: boolean;
  practiceCheck?: ReactNode;
}) {
  const automatic = schedule.mode === "automatic";
  function number(
    key: "conversations" | "exchanges" | "idle" | "daily",
    label: string,
  ) {
    return (
      <label className="row">
        {label}
        <input
          type="number"
          min={key === "daily" ? 1 : 0}
          max={10000}
          value={Number.isNaN(schedule[key]) ? "" : schedule[key]}
          onChange={(e) =>
            change({ ...schedule, [key]: e.target.valueAsNumber })
          }
        />
      </label>
    );
  }
  return (
    <section className="scheduleSettings">
      <div className="row">
        <label htmlFor="schedule">Automatic discovery</label>
        <select
          id="schedule"
          disabled={!connected}
          value={schedule.mode}
          onChange={(e) =>
            change({
              ...schedule,
              mode: e.target.value as Schedule["mode"],
              review: "off",
            })
          }
        >
          <option value="manual">Manual</option>
          <option value="notify">Notify</option>
          <option value="automatic">Automatic</option>
        </select>
      </div>
      {schedule.mode === "manual" ? (
        <small>
          {connected
            ? "Review and approve each selection of conversations before analysis."
            : "Connect a model to schedule discovery."}
        </small>
      ) : (
        <>
          <p>
            {automatic
              ? "Saving turns on analysis without further approval. Obo will send existing and future pending excerpts, earlier pattern titles and the menu layout to the selected model. Usage limits or charges apply."
              : "Obo will flag pending exchanges for review. You approve each selection before it goes to the model."}
          </p>
          <small>
            Checks the active project at startup and every minute while Obo is
            open. The first condition met triggers discovery. Set a count or
            minutes to 0 to disable it.
          </small>
          {number("conversations", "Conversations with pending exchanges")}
          {number("exchanges", "Pending exchanges")}
          {number("idle", "Minutes without a new message")}
          <label>
            <input
              type="checkbox"
              checked={schedule.compaction}
              onChange={(e) =>
                change({ ...schedule, compaction: e.target.checked })
              }
            />
            After context compaction
          </label>
          {(!automatic || !schedule.review || schedule.review === "off") &&
            !schedule.compaction &&
            !schedule.idle &&
            !schedule.conversations &&
            !schedule.exchanges && (
              <p className="notice">Enable at least one trigger.</p>
            )}
          {automatic && (
            <>
              <div className="row">
                <label htmlFor="automaticReview">Confirmed improvements</label>
                <select
                  id="automaticReview"
                  value={schedule.review ?? "off"}
                  onChange={(event) =>
                    change({
                      ...schedule,
                      review: event.target.value as Schedule["review"],
                    })
                  }
                >
                  <option value="off">Manual review</option>
                  <option value="propose">Diagnose and propose edits</option>
                  <option value="resolve">
                    Propose edits and auto-resolve
                  </option>
                </select>
              </div>
              {schedule.review && schedule.review !== "off" && (
                <p>
                  Saving allows the model to review existing and future
                  confirmed improvements. Obo sends your saved next step,
                  conversation excerpts and relevant text from a linked file,
                  Git-tracked project source or a named Library skill.
                  {schedule.review === "resolve" &&
                    " The model can resolve a discovery without running tests when the file shows the requirement is met. You can reopen it."}
                </p>
              )}
            </>
          )}
        </>
      )}
      <small>
        Obo checks for improvements locally every five minutes in all modes. The
        checks use no model requests.
      </small>
      {connected && (
        <label>
          <input
            type="checkbox"
            checked={!!schedule.evaluate}
            onChange={(e) =>
              change({ ...schedule, evaluate: e.target.checked })
            }
          />
          Also run model benchmarks for Discovery changes
        </label>
      )}
      {schedule.evaluate && (
        <p>
          Saving allows Obo to send built-in prompts, synthetic examples and the
          menu layout to the selected model. The initial baseline uses 17
          requests at default settings. Changes rerun affected operations, one
          request per idle minute while Obo is open. Usage limits or charges
          apply. See Evolution for results.
        </p>
      )}
      {connected && (
        <label>
          <input
            type="checkbox"
            checked={!!schedule.audit}
            onChange={(e) => change({ ...schedule, audit: e.target.checked })}
          />
          Audit a sample of live Discovery results
        </label>
      )}
      {schedule.audit && (
        <p>
          Saving allows a separate review by the same model. Obo resends sampled
          inputs and replies, including selected conversation excerpts,
          discussions, shared steps and any included asset text. This includes
          manual requests. Five synthetic checks per configuration each UTC
          month come first. Obo then audits the first and every fifth request
          after that per operation while open. Usage limits or charges apply.
          See Evolution → Progress.
        </p>
      )}
      {connected && (
        <div className="row">
          <label htmlFor="experiments">Discovery experiments</label>
          <select
            id="experiments"
            value={schedule.experiments ?? "adopt"}
            onChange={(e) =>
              change({
                ...schedule,
                experiments: e.target.value as Schedule["experiments"],
                recheck_empty:
                  e.target.value === "off" ? false : schedule.recheck_empty,
              })
            }
          >
            <option value="off">Local checks only</option>
            <option value="compare">Compare with model</option>
            <option value="adopt">Compare and adopt supported changes</option>
          </select>
        </div>
      )}
      {schedule.experiments && schedule.experiments !== "off" && (
        <p>
          Self-Improvement sends diagnostic counts, limits, built-in prompts,
          menu layout and synthetic examples to the selected model. Problem
          reviews use one request each to suggest a fix or a check from counts
          and timings. They send no conversation text. A comparison typically
          takes 9–13 requests. Promising discussion changes use 20 more for
          validation, up to 33 including audit cases. Obo sends one request per
          idle minute while open. Usage limits or charges apply. Review
          recommendations in Evolution.
        </p>
      )}
      {connected && schedule.experiments && schedule.experiments !== "off" && (
        <>
          <p>
            Empty scans can trigger two synthetic checks and up to two
            comparison attempts.
          </p>
          <label>
            <input
              type="checkbox"
              checked={!!schedule.recheck_empty}
              onChange={(e) =>
                change({ ...schedule, recheck_empty: e.target.checked })
              }
            />
            Recheck empty scans
          </label>
          <small>
            Allow up to three additional scheduled requests per investigation.
            Obo resends excerpts of previously scanned exchanges to the selected
            model without earlier finding titles. The original results and
            ratings stay unchanged.
          </small>
          <label>
            <input
              type="checkbox"
              checked={schedule.practice !== false}
              onChange={(e) =>
                change({ ...schedule, practice: e.target.checked })
              }
            />
            Write practice cases
          </label>
          <small>
            For an audit defect or repeated missed goals, Obo writes a synthetic
            case and a control from counts and earlier synthetic results, then
            checks them in up to four requests. A kept case adds up to six
            requests to each later comparison of that operation. It can only add
            a requirement. Fixed and held-out checks still apply.
          </small>
          {schedule.practice !== false && practiceCheck}
        </>
      )}
      {schedule.experiments === "adopt" && (
        <p>
          Saving also lets Obo adopt each supported setting, scan batch limit or
          discussion guidance edit without asking. A setting can rise to the top
          of Obo&apos;s allowed range, so requests can include more excerpts or
          earlier turns. Obo does not restore a change by itself. Live problems
          after an adoption become new objectives, and a later study can test
          the earlier value. Restore any change in Evolution → Experiments. File
          changes still require your approval.
        </p>
      )}
      {schedule.experiments === "compare" && (
        <p>
          Obo offers each supported change in Evolution → Experiments. Adopting
          one there runs the checks Obo runs when it adopts changes itself.
        </p>
      )}
      {(automatic || scheduledTests(schedule)) && (
        <>
          {number("daily", "Automatic requests per day")}
          <small>
            Scans, reviews, audits, evaluations and experiments share this
            limit. Resets at midnight UTC. Manual requests are separate. File
            changes always require your approval.
          </small>
        </>
      )}
    </section>
  );
}

export function useDiscoverySchedule(
  info: Info,
  update: Dispatch<SetStateAction<Info>>,
) {
  const scope = info.report && info.schedule_scope;
  const checking = useRef(false);
  const reloaded = useRef(!!document.body.dataset.resume);
  const [progress, setProgress] = useState<ScanProgress | null>(null);
  const [stopping, stop] = useState(false);
  async function check(resume = false) {
    if (!scope || checking.current || document.querySelector('[role="dialog"]'))
      return;
    checking.current = true;
    let finished = false;
    const timer = window.setInterval(async () => {
      const next = await call("scan_progress", "automatic");
      if (!finished && next) setProgress(next);
    }, 1000);
    try {
      const result = await call(
        resume ? "resume_discovery" : "check_discovery",
        scope,
      );
      update((current) =>
        current.schedule_scope === scope ? result : current,
      );
    } finally {
      finished = true;
      checking.current = false;
      window.clearInterval(timer);
      setProgress(null);
      stop(false);
    }
  }
  useEffect(() => {
    if (!scope) {
      if (info.report) reloaded.current = false;
      return;
    }
    // A live edit should not trigger another startup analysis.
    if (!reloaded.current) void check();
    reloaded.current = false;
    const timer = window.setInterval(() => void check(), 60000);
    return () => window.clearInterval(timer);
  }, [scope]);
  const status = info.schedule_status;
  const label = !status
    ? ""
    : status.paused
      ? "Discovery paused"
      : info.config.schedule?.mode === "manual"
        ? status.remaining
          ? "Discovery evaluations"
          : "Daily limit reached"
        : info.config.schedule?.mode === "notify"
          ? status.reason
            ? "Review pending exchanges"
            : "Notify on discovery"
          : status.remaining
            ? "Automatic discovery"
            : "Daily limit reached";
  const activity = progress ? (
    <button
      className="link"
      disabled={stopping}
      onClick={async () => {
        stop(true);
        await call("stop_scan", "automatic");
      }}
    >
      {progress.phase === "evaluating"
        ? "Evaluating Discovery"
        : progress.phase === "waiting"
          ? "Waiting for model"
          : progress.phase === "checking"
            ? "Checking exchanges"
            : "Saving results"}{" "}
      · {progress.completed}/{progress.total} saved ·{" "}
      {stopping ? "Stopping…" : "Stop after this request"}
    </button>
  ) : null;
  return { activity, label, resume: () => check(true) };
}

type ScheduleProps = {
  info: Info;
  resume: () => void;
  running: boolean;
};

export function ScheduleAlert({ info, resume, running }: ScheduleProps) {
  const status = info.schedule_status;
  if (running || !status) return null;
  if (status.paused)
    return (
      <div className="notice" role="alert">
        <strong>
          {scheduledTests(info.config.schedule)
            ? "Scheduled requests paused"
            : "Automatic discovery paused"}
        </strong>
        <div>{status.paused}</div>
        <button className="link" onClick={resume}>
          {scheduledTests(info.config.schedule)
            ? "Resume scheduled requests"
            : "Resume automatic discovery"}
        </button>
      </div>
    );
  if (info.config.schedule?.mode === "notify" && status.reason)
    return <strong>Ready for approval</strong>;
  return null;
}

export function ScheduleStatus({
  info,
  last,
  resume,
  running,
}: ScheduleProps & { last?: ScanRun | null }) {
  const settings = info.config.schedule;
  const status = info.schedule_status;
  if (!settings || !status) return null;
  const automatic = settings.mode === "automatic";
  const syntheticOnly = settings.mode === "manual";
  const progress = [
    settings.conversations &&
      status.conversations + "/" + settings.conversations + " conversations",
    settings.exchanges &&
      status.pending + "/" + settings.exchanges + " exchanges",
  ].filter(Boolean);
  const triggers = [
    settings.compaction && "on compaction",
    settings.idle &&
      (status.idle === null
        ? settings.idle + " min idle threshold"
        : status.idle + " min to idle"),
  ].filter(Boolean);
  return (
    <section className="scheduleStatus" aria-label="Discovery schedule">
      <h3>
        {syntheticOnly
          ? "Discovery evaluations"
          : automatic
            ? "Automatic discovery"
            : "Discovery notifications"}
      </h3>
      {(automatic || scheduledTests(settings)) && (
        <span>
          {status.remaining} of {settings.daily} automatic requests left today
        </span>
      )}
      {!syntheticOnly && (
        <div>
          {progress.join(" · ")}
          {progress.length > 0 && triggers.length > 0 && <br />}
          {triggers.join(" · ")}
        </div>
      )}
      {running ? (
        <small>
          {scheduledTests(settings)
            ? "Scheduled request in progress…"
            : "Analysing exchanges…"}
        </small>
      ) : status.paused ? (
        <ScheduleAlert info={info} running={running} resume={resume} />
      ) : (automatic || scheduledTests(settings)) && !status.remaining ? (
        <small>Daily limit reached. Resets at midnight UTC.</small>
      ) : (
        status.reason && <small>{status.reason}</small>
      )}
      {last && (
        <small>
          Last run · {new Date(last.started).toLocaleString()} ·{" "}
          {last.completed}/{last.size} saved
        </small>
      )}
    </section>
  );
}
