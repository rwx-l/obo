import { useLayoutEffect, useRef, useState } from "react";
import { ArrowLeft, GraduationCap, X } from "lucide-react";
import { PriorityList } from "./evolution";
import { Manual } from "./manual";
import "./tutorial.css";

const sampleGoals = {
  quality: "Improve accuracy and reliability",
  effort: "Reduce human intervention",
  capability: "Expand agent capabilities",
  cost: "Reduce unnecessary computation",
  speed: "Improve execution speed",
};

const exchanges = [
  { day: "Monday", text: "We use pnpm here." },
  { day: "Tuesday", text: "Use my private meeting notes instead." },
  { day: "Thursday", text: "Please use pnpm for this repo." },
];

const results = {
  worked: ["Resolved", "The new session chose pnpm without a reminder."],
  recurred: [
    "Investigate",
    "Use this for a repeat mistake. Here Codex chose pnpm.",
  ],
  inconclusive: [
    "Awaiting verification",
    "Use this if the result is unclear. Here the rule worked.",
  ],
};

const modes = {
  manual: "You choose the exchanges and approve each scan.",
  notify:
    "Obo tells you when a batch is ready. You still review and approve it.",
  automatic:
    "Obo can send existing and future pending exchanges to your model without another preview. Usage limits or charges apply.",
};

type Chapter = {
  title: string;
  reference: string;
  content: React.ReactNode;
  action?: string;
  disabled?: boolean;
  next?: () => void;
  back?: () => void;
};

// All exercises use local examples so each chapter can also stand alone.
export function Tutorial({
  start,
  close,
}: {
  start: "manual" | "tutorial";
  close: () => void;
}) {
  const [manual, read] = useState(start === "manual" ? "Start here" : "");
  const [started, practice] = useState(!manual);
  const modal = useRef<HTMLDialogElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const [index, move] = useState(0);
  const [goals, edit] = useState(() =>
    Object.keys(sampleGoals).map((id) => ({ id, enabled: true })),
  );
  const [selected, select] = useState(exchanges);
  const [preview, showPreview] = useState(false);
  const [accepted, accept] = useState(false);
  const [outcome, record] = useState<keyof typeof results | "">("");
  const [rating, rate] = useState("unknown");
  const [mode, choose] = useState<keyof typeof modes>("manual");
  const ready = goals[0].enabled && goals[0].id === "effort";
  const privateNotes = selected.includes(exchanges[1]);

  useLayoutEffect(() => {
    const dialog = modal.current!;
    dialog.showModal();
    return () => dialog.close();
  }, []);

  useLayoutEffect(() => {
    heading.current?.focus({ preventScroll: true });
  }, [index, preview, manual]);

  const chapters: Chapter[] = [
    {
      title: "Understand Evolution",
      reference: "Weekly briefing",
      content: (
        <>
          <p>
            Choose a project and Codex history in <strong>Settings</strong>,
            then select <strong>Save and index</strong>. Obo opens{" "}
            <strong>Evolution → Direction</strong> with a weekly briefing.
          </p>
          <div className="lesson">
            <strong>1 decision needed</strong> · Look in Needs attention. A
            possible problem or file edit needs a decision.
            <br />
            <strong>1 awaiting verification</strong> · A change is in place. Try
            the task again and record what happened.
            <br />
            <strong>2 / 3 tested fixes worked</strong> · Two tests passed and
            one problem returned in the last seven days.
          </div>
          <p>
            The first two counts show what’s waiting now. You can test a fix
            today. There’s no weekly deadline.
          </p>
        </>
      ),
    },
    {
      title: "Set your priorities",
      reference: "Current objectives",
      action: "Save priorities",
      disabled: !ready,
      content: (
        <>
          <p>
            Suppose you’ve rewritten three suggested fixes this month. Open{" "}
            <strong>Edit priorities</strong> and move{" "}
            <strong>Reduce human intervention</strong> to the top with the up
            arrow.
          </p>
          <PriorityList goals={goals} labels={sampleGoals} edit={edit} />
          <p role="status">
            {ready
              ? "Save this practice order. Priorities guide objectives and scheduled benchmarks. They leave budgets and permissions unchanged."
              : !goals.find((g) => g.id === "effort")?.enabled
                ? "Turn Reduce human intervention back on to continue."
                : "Uncheck a goal to pause its objectives. Keep at least one active."}
          </p>
        </>
      ),
    },
    {
      title: "Discover opportunities",
      reference: "Run your first scan",
      action: preview ? "Analyse" : "Preview discovery",
      disabled: privateNotes || selected.length !== 2,
      next: preview ? undefined : () => showPreview(true),
      back: preview ? () => showPreview(false) : undefined,
      content: preview ? (
        <>
          <p>
            Check the preview for sensitive text, earlier pattern titles, files
            and the number of requests.
          </p>
          <div className="lesson">
            <strong>Sample preview · 1 request</strong>
            <br />
            How do I install dependencies? → npm install → We use pnpm here.
            <br />
            How do I add a library? → npm install → Please use pnpm for this
            repo.
          </div>
          <p>
            In a real scan, <strong>Analyse</strong> sends these exchanges to
            your model and may use quota or incur charges. Here you’ll see a
            prepared result.
          </p>
        </>
      ) : (
        <>
          <p>
            Use <strong>Direction → Find evidence</strong> to search locally.
            For a scan, connect a model in Settings, keep discovery on{" "}
            <strong>Manual</strong> and open the pending exchanges under{" "}
            <strong>Needs attention</strong>.
          </p>
          <p>
            All pages start selected. Keep both pnpm corrections and uncheck the
            unrelated conversation.
          </p>
          <div className="lesson">
            {exchanges.map((item) => (
              <label key={item.day}>
                <input
                  type="checkbox"
                  checked={selected.includes(item)}
                  onChange={(event) =>
                    select(
                      event.target.checked
                        ? [...selected, item]
                        : selected.filter((x) => x !== item),
                    )
                  }
                />
                <strong>{item.day}</strong> {item.text}
              </label>
            ))}
          </div>
          <p role="status">
            {privateNotes
              ? "Leave Tuesday’s private notes out of this scan."
              : selected.length === 2
                ? "Preview both conversations together to see what the model will receive."
                : "Select both corrections so Discovery can compare them."}
          </p>
        </>
      ),
    },
    {
      title: "Review improvements",
      reference: "Needs attention",
      action: accepted ? "Apply" : "Accept",
      next: accepted ? undefined : () => accept(true),
      back: accepted ? () => accept(false) : undefined,
      content: (
        <>
          <p>
            Open <strong>Investigate</strong>. Codex suggested npm twice, but
            this project uses pnpm. Check the current rules in{" "}
            <strong>Settings → Agent files</strong>. Dismiss the pattern if the
            issue is already covered.
          </p>
          <p>
            Here the rule is missing. Choose{" "}
            <strong>Still an issue → Confirm improvement</strong>, then{" "}
            <strong>Review instructions</strong>. Check the path and preview the
            request before asking for an edit.
          </p>
          <div className="lesson">
            <strong>sample-project/AGENTS.md</strong>
            <code>+ Use pnpm to install dependencies in this project.</code>
          </div>
          {accepted ? (
            <p role="status">
              <strong>Accepted</strong> · The file is unchanged. In a real
              review, <strong>Apply</strong> writes the edit to disk.
            </p>
          ) : (
            <p>
              Reject an edit if it changes unrelated rules. This one affects
              only the project. Choose <strong>Accept</strong> to record your
              decision.
            </p>
          )}
        </>
      ),
    },
    {
      title: "Verify results",
      reference: "Awaiting verification",
      action: "Save outcome",
      disabled: !outcome,
      content: (
        <>
          <p>
            Obo checks whether the applied rule is still in the file. Test its
            effect in a fresh session without giving away the answer.
          </p>
          <div className="lesson">
            <strong>You</strong> How do I install this project’s dependencies?
            <br />
            <strong>Codex</strong> Run pnpm install, as specified in AGENTS.md.
          </div>
          <p>
            Choose{" "}
            <strong>Direction → Awaiting verification → Verify fix</strong> and
            record your observation. Which outcome fits?
          </p>
          <label>
            Outcome{" "}
            <select
              value={outcome}
              onChange={(e) => record(e.target.value as typeof outcome)}
            >
              <option value="">Choose test result…</option>
              <option value="worked">Worked</option>
              <option value="recurred">Problem recurred</option>
              <option value="inconclusive">Inconclusive</option>
            </select>
          </label>
          <p>
            You can undo an applied review from <strong>History</strong> while
            the file contents and permissions remain unchanged.
          </p>
        </>
      ),
    },
    {
      title: "Measure progress",
      reference: "Read Progress",
      content: (
        <>
          {outcome && (
            <p>
              <strong>{results[outcome][0]}</strong> · {results[outcome][1]}
            </p>
          )}
          <p>
            Rate another request in{" "}
            <strong>History → Evidence → Live requests</strong>. You asked for a
            project rule. Discovery suggested a global rule.
          </p>
          <label>
            Did this request meet its goal?{" "}
            <select value={rating} onChange={(e) => rate(e.target.value)}>
              <option value="unknown">Unknown</option>
              <option value="met">Goal met</option>
              <option value="missed">Missed goal</option>
            </select>
          </label>
          <p role="status">
            {rating === "met"
              ? "Check the scope. The suggestion would affect other projects."
              : rating === "missed"
                ? "Correct. The suggestion went beyond the project."
                : "Consider which projects the rule would affect."}
          </p>
          <div className="lesson">
            <strong>Progress → Live outcomes</strong>
            <br />
            Goals met / rated ·{" "}
            {rating === "unknown"
              ? "3 / 3"
              : rating === "met"
                ? "4 / 4"
                : "3 / 4"}
            <br />
            Fixes worked / checked ·{" "}
            {outcome === "worked"
              ? "3 / 3"
              : outcome === "recurred"
                ? "2 / 3"
                : "2 / 2"}
          </div>
          <p>
            Ratings measure request quality. Only conclusive tests count toward
            fix success. Compare similar weeks and check sample sizes.
          </p>
        </>
      ),
    },
    {
      title: "Manage autonomy",
      reference: "Automation and experiments",
      content: (
        <>
          <p>
            In <strong>Settings</strong>, choose when Discovery can send
            conversation excerpts to your model. Try the options here before
            deciding.
          </p>
          <label>
            Automatic discovery{" "}
            <select
              value={mode}
              onChange={(e) => choose(e.target.value as typeof mode)}
            >
              <option value="manual">Manual</option>
              <option value="notify">Notify</option>
              <option value="automatic">Automatic</option>
            </select>
          </label>
          <div className="lesson" role="status">
            {modes[mode]}
          </div>
          <p>
            With a model connected, <strong>Discovery experiments</strong>{" "}
            defaults to <strong>Compare and adopt supported changes</strong>,
            even with Manual scans. Obo tests one change to its own settings or
            prompts at a time within the daily request limit and saves each
            change that passes. If live requests get worse after a change, Obo
            tests a fix, which can be the earlier value. Choose{" "}
            <strong>Compare with model</strong> to adopt each change yourself.
            Audits and automatic source reviews have separate permissions.
          </p>
          <p>
            Open <strong>Experiments</strong> from Direction or Progress to
            inspect a study and its results. Project file edits still require
            approval.
          </p>
        </>
      ),
    },
    {
      title: "Use Codex",
      reference: "Use Codex",
      action: "Finish",
      next: close,
      content: (
        <>
          <p>
            The optional <strong>Codex</strong> tab opens the interactive CLI in
            the active project. Check the folder before entering a task.
            Switching back to Evolution keeps the session open.
          </p>
          <div className="lesson">
            <strong>Try a fresh test</strong>
            <br />
            Exit the CLI, choose <strong>Start Codex again</strong>, then ask
            how to install the project’s dependencies. Leave the tool name out
            of your question.
          </div>
          <p>
            Direct terminal edits have their own approval prompts. Obo’s review
            history can only undo edits applied through Obo.
          </p>
          <p>
            You can also keep using your usual terminal. Return to{" "}
            <strong>Evolution → Direction</strong> when you want to review the
            results.
          </p>
        </>
      ),
    },
  ];
  const chapter = chapters[index];
  return (
    <dialog
      className="dialog tutorial"
      role="dialog"
      aria-label={manual ? "User manual" : "Using Obo"}
      ref={modal}
      onCancel={close}
    >
      {manual ? (
        <Manual
          initial={manual}
          close={close}
          resume={started}
          practice={() => {
            practice(true);
            read("");
          }}
        />
      ) : (
        <>
          <header>
            <GraduationCap />
            <h2>Using Obo</h2>
            <span className="spacer" />
            <button className="link" onClick={() => read(chapter.reference)}>
              User manual
            </button>
            <small>
              Chapter {index + 1} of {chapters.length}
            </small>
            <button
              className="icon"
              aria-label="Close tutorial"
              onClick={close}
            >
              <X />
            </button>
          </header>
          <div className="tutorialBody">
            <div className="chapters" role="group" aria-label="Chapters">
              {chapters.map((item, i) => (
                <button
                  key={item.title}
                  aria-label={item.title}
                  aria-current={i === index ? "step" : undefined}
                  onClick={() => move(i)}
                >
                  <span>{i + 1}</span>
                  {item.title}
                </button>
              ))}
            </div>
            <div className="scroll" key={index + "-" + preview}>
              <h3 ref={heading} tabIndex={-1}>
                {chapter.title}
              </h3>
              {chapter.content}
            </div>
          </div>
          <footer>
            {index > 0 && (
              <button
                className="link"
                onClick={chapter.back ?? (() => move(index - 1))}
              >
                <ArrowLeft /> Back
              </button>
            )}
            <span className="spacer">
              Practice only · No requests or file changes
            </span>
            <button
              className="primary"
              disabled={chapter.disabled}
              onClick={chapter.next ?? (() => move(index + 1))}
            >
              {chapter.action ?? "Next"}
            </button>
          </footer>
        </>
      )}
    </dialog>
  );
}
