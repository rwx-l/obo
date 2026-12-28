import { useState } from "react";
import {
  ArrowRight,
  Clock3,
  Database,
  SlidersHorizontal,
  Workflow,
} from "lucide-react";
import type { Info } from "./api";
import "./about.css";

const topics = [
  { title: "History indexer", icon: Database, page: Indexer },
  { title: "Scheduler", icon: Clock3, page: Scheduler },
  { title: "Discovery harness", icon: Workflow, page: Harness },
  { title: "Agent engineering", icon: SlidersHorizontal, page: Engineering },
] as const;

function Flow({ steps }: { steps: string[] }) {
  return (
    <ol className="aboutFlow">
      {steps.map((step, i) => (
        <li key={step}>
          {i > 0 && <ArrowRight aria-hidden="true" />}
          {step}
        </li>
      ))}
    </ol>
  );
}

type Props = {
  info: Info;
  report: () => void;
  settings: () => void;
  discoveries: () => void;
  library: () => void;
};

function Indexer({ info, report }: Pick<Props, "info" | "report">) {
  return (
    <>
      <p>
        Obo makes your Codex conversations searchable on this computer. The
        indexer records who said what and where to find it. It runs locally
        without calling a model.
      </p>
      <Flow
        steps={[
          "Codex sessions",
          "Project filter",
          "SQLite index",
          "Search & discovery",
        ]}
      />
      <h3>Which conversations count?</h3>
      <p>
        Obo reads Codex session files in JSONL format, including compressed
        files. It checks the working directory recorded in each session against
        the active project and its configured worktrees. Sessions from the Codex
        tab and a separate terminal both qualify if Codex saves them in the
        selected history folder. Obo skips sessions that mix projects.
      </p>
      <div className="aboutProject">
        <div>
          <strong>History folder for this project</strong>
          <code>{info.config.source}</code>
        </div>
        <button disabled={!info.report} onClick={report}>
          View import report
        </button>
      </div>
      <h3>What happens on refresh?</h3>
      <p>
        Obo saves its place in each file and checks the part it already read for
        changes. If a session grew from 100 lines to 105 and the first 100
        stayed the same, it parses just the five new lines. If an earlier line
        changed, it rebuilds that file’s index.
      </p>
      <h3>How does a message become evidence?</h3>
      <p>
        The SQLite index stores searchable terms, timestamps, speakers and
        message locations. Obo tracks recorded skill reads separately. Discovery
        groups a request, the agent’s reply and your follow-up into an exchange.
        Before analysis, Obo reads the original messages and checks that they
        still match the index. The model can then interpret a follow-up such as
        “You forgot the tests.”
      </p>
    </>
  );
}

function Scheduler({ info, settings }: Pick<Props, "info" | "settings">) {
  const schedule = info.config.schedule;
  return (
    <>
      <p>
        The scheduler uses local rules to decide when a batch of conversations
        is ready for discovery. Your project’s mode determines whether Obo needs
        your approval to send it to a model.
      </p>
      {schedule && (
        <div className="aboutProject">
          <div>
            <strong>Discovery mode for this project</strong>
            <div>{schedule.mode[0].toUpperCase() + schedule.mode.slice(1)}</div>
          </div>
          <button onClick={settings}>Open settings</button>
        </div>
      )}
      <h3>Who starts the scan?</h3>
      <dl>
        <dt>Manual</dt>
        <dd>
          You select exchanges in Discoveries, preview the request and approve
          the scan. This is the default.
        </dd>
        <dt>Notify</dt>
        <dd>
          Obo flags a ready batch in the status bar. You review and approve what
          goes to the model.
        </dd>
        <dt>Automatic</dt>
        <dd>
          Obo sends existing and future pending exchanges, oldest first, without
          another preview. Provider charges or usage limits may apply.
        </dd>
      </dl>
      <h3>When is a batch ready?</h3>
      <p>
        In Notify and Automatic modes, Obo checks the active project at startup,
        on project switches and every minute. Checks wait while a dialog is open
        and stop when you close Obo.
      </p>
      {schedule && (
        <>
          <p>
            A pending exchange is a request, reply and follow-up awaiting
            analysis. Any one of these conditions can start a batch in Notify or
            Automatic mode.
          </p>
          <dl>
            <dt>Conversations</dt>
            <dd>
              {schedule.conversations
                ? `${schedule.conversations} with pending exchanges`
                : "Off"}
            </dd>
            <dt>Exchanges</dt>
            <dd>
              {schedule.exchanges
                ? `${schedule.exchanges} pending across the project`
                : "Off"}
            </dd>
            <dt>Inactivity</dt>
            <dd>
              {schedule.idle
                ? `${schedule.idle} min since the last message, with exchanges pending`
                : "Off"}
            </dd>
            <dt>Compaction</dt>
            <dd>
              {schedule.compaction
                ? "When Codex shortens its context and an earlier exchange in that session is pending"
                : "Off"}
            </dd>
          </dl>
          <p>
            Automatic mode allows up to {schedule.daily}{" "}
            {schedule.daily === 1 ? "request" : "requests"} per UTC day for this
            project. Failed attempts count toward the limit. You can resume a
            paused run in Discoveries.
          </p>
        </>
      )}
    </>
  );
}

function Harness({ discoveries }: Pick<Props, "discoveries">) {
  return (
    <>
      <p>
        The harness is the code that runs Discovery. It selects evidence,
        assembles the prompt and checks the model’s reply. The model judges what
        the evidence means, so the same examples can yield different findings.
      </p>
      <Flow
        steps={[
          "Select evidence",
          "Build request",
          "Ask model",
          "Check citations",
        ]}
      />
      <h3>Discover → Fix</h3>
      <dl>
        <dt>Discover</dt>
        <dd>
          The model analyses conversation excerpts and returns a list of
          findings. Each finding describes a potential improvement or a gap
          requiring further investigation, supported by evidence from the
          conversations.
          <p>
            The <strong>Discovery finding format</strong> records a title, an
            observation, the expected behavior and the supporting exchanges. The
            scan matches new occurrences to earlier findings. A fresh correction
            can reopen a finding.
          </p>
          <p>
            For a match or a finding with at least two citations, the scan
            includes an <strong>assessment</strong> when the evidence supports a
            category. The assessment identifies the category, explains whether
            the gap still needs attention and recommends a change or a way to
            confirm the gap.
          </p>
          <p>
            <strong>Diagnosis</strong> investigates possible causes using
            examples and recorded skill activity. A skill read alone cannot show
            that the agent followed its instructions.
          </p>
        </dd>
        <dt>Fix</dt>
        <dd>
          A separate review request pairs the relevant examples with the current
          file or selected lines. The model can then check whether the file
          already covers the requirement before proposing an edit.{" "}
          <strong>Accept</strong> approves the diff. <strong>Apply</strong>{" "}
          writes the file.
        </dd>
      </dl>
      <h3>What does the model receive?</h3>
      <p>
        A scan sends shortened exchanges and the Obo menu layout to the selected
        model. It can also include earlier pattern titles and categories. In
        manual requests you can add current Library names, text or selected
        lines. Scheduled scans omit those selections.
      </p>
      <p>
        Obo checks the response format and citation references before saving
        findings locally. Open Supporting evidence to check whether the cited
        messages justify the conclusion. A scan leaves project files unchanged.
      </p>
      <button onClick={discoveries}>
        Open Discoveries <ArrowRight />
      </button>
    </>
  );
}

function Engineering({ library }: Pick<Props, "library">) {
  return (
    <>
      <p>
        Agent engineering means changing how an agent receives instructions,
        uses tools and checks its work. In Obo, start with a repeated problem
        and define what a successful future run would look like.
      </p>
      <Flow
        steps={["Observe", "Identify the gap", "Change one thing", "Verify"]}
      />
      <h3>“You forgot the tests.” What should change?</h3>
      <p>
        Open the cited conversations and compare them with the current Library.
        If a testing skill already covers the task, check whether the agent
        received it and whether the test command ran. Different gaps call for
        different changes.
      </p>
      <dl>
        <dt>Spec</dt>
        <dd>
          Define the expected result. A login change must cover both valid and
          invalid credentials.
        </dd>
        <dt>Instruction</dt>
        <dd>
          Set a standing rule. Run the relevant tests before reporting a change
          as complete.
        </dd>
        <dt>Skill</dt>
        <dd>
          Document a repeatable procedure for setting up the login fixture and
          running the test suite.
        </dd>
        <dt>Harness</dt>
        <dd>
          Change the runner to supply the testing skill or require a test result
          before it accepts completion.
        </dd>
        <dt>System prompt</dt>
        <dd>
          Define the agent’s role. A reviewer should flag missing test evidence
          and explain what remains unverified.
        </dd>
      </dl>
      <h3>How will you know it worked?</h3>
      <p>
        Try a comparable login change in a fresh session. Look for both test
        cases and the recorded command result. If the record only says “tests
        passed,” keep the outcome open until you can verify it.
      </p>
      <button onClick={library}>
        Open Library <ArrowRight />
      </button>
    </>
  );
}

export function About(props: Props) {
  const [topic, select] = useState<(typeof topics)[number]>(topics[0]);
  const Page = topic.page;
  return (
    <div className="split about">
      <aside className="scroll" aria-label="About topics">
        <h2>About Obo</h2>
        {topics.map((item) => (
          <button
            key={item.title}
            aria-current={topic === item ? "page" : undefined}
            onClick={() => select(item)}
          >
            <item.icon aria-hidden="true" /> {item.title}
          </button>
        ))}
      </aside>
      <main className="scroll" key={topic.title} aria-labelledby="about-title">
        <article>
          <h2 id="about-title">{topic.title}</h2>
          <Page {...props} />
        </article>
      </main>
    </div>
  );
}
