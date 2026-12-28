import { useEffect, useRef, useState } from "react";
import {
  BookOpen,
  ClipboardList,
  ChevronRight,
  FileText,
  MessagesSquare,
  Workflow,
  ArrowUpRight,
  Plus,
  Pencil,
  Undo2,
} from "lucide-react";
import {
  call,
  type AgentAsset,
  type WorkflowReport,
  type ConfigurationDetail,
  type Discovery,
  type Pattern,
  type Info,
  type ProjectLink,
} from "./api";
import { Dialog } from "./common";
import {
  AssemblyDetails,
  useWorkflow,
  WorkflowRoutes,
  WorkflowScope,
} from "./review";
import { Diff } from "./diff";
import { HarnessLibrary } from "./harnesses";
import { DiscoveryReview } from "./discoveryReview";
import "./configuration.css";

const categories = [
  ["Spec improvement", "Specs", ClipboardList],
  ["Instruction improvement", "Instructions", FileText],
  ["Skill improvement", "Skills", BookOpen],
  ["Harness improvement", "Harnesses", Workflow],
  ["System prompt improvement", "System prompts", MessagesSquare],
] as const;

type Props = {
  initial?: Pattern;
  info: Info;
  revision: number;
  open: (ref: string) => void;
  selected: string[];
  skill: (id: string, sha: string) => void;
  settings: () => void;
};

export function AgentConfiguration(props: Props) {
  const [data, set] = useState<{ items: AgentAsset[]; warnings: string[] }>();
  const [category, filter] = useState<string>(
    props.initial?.classification ?? "System prompt improvement",
  );
  const [query, search] = useState("");
  const [target, setTarget] = useState(props.initial?.target);
  const [asset, choose] = useState("");
  const [change, saved] = useState<{ path: string; undo: boolean }>();
  const [backup, remember] = useState<{ id: string; path: string }>();
  const [failure, warn] = useState("");
  const [reload, refresh] = useState(0);
  const [managing, manage] = useState(false);
  const [busy, wait] = useState(false);
  const rescan = () => refresh((n) => n + 1);
  useEffect(() => {
    if (!change) return;
    const timer = window.setTimeout(() => saved(undefined), 5000);
    return () => window.clearTimeout(timer);
  }, [change]);
  useEffect(() => {
    let active = true;
    warn("");
    set(undefined);
    call("agent_configuration").then(
      (result) => {
        if (!active) return;
        set(result);
        if (change && !result.items.some((i) => i.id === asset)) {
          const sameFile = result.items.filter(
            (i) => i.absolute === change.path && i.classification === category,
          );
          const next =
            sameFile.find((i) => i.origin === "Manual edit") ?? sameFile[0];
          if (next) choose(next.id);
        }
      },
      (e) => {
        if (active) warn(e.message);
      },
    );
    return () => {
      active = false;
    };
  }, [props.revision, reload]);
  const items = data?.items ?? [];
  const term = query.trim().toLowerCase();
  const matches = items.filter((i) =>
    term
      ? [
          i.name,
          i.symbol,
          i.absolute,
          i.purpose,
          i.role?.title,
          i.role?.when,
          i.role?.effect,
        ]
          .join(" ")
          .toLowerCase()
          .includes(term)
      : i.classification === category &&
        (!target ||
          i.name === target ||
          i.symbol === target ||
          i.role?.title === target ||
          (category !== "Skill improvement" &&
            i.absolute.split("/").pop() === target)),
  );
  const current =
    matches.find((i) => i.id === asset || i.harness === asset) ??
    (!target || matches.length === 1 ? matches[0] : undefined);
  function go(item: AgentAsset) {
    setTarget(null);
    search("");
    filter(item.classification);
    choose(item.id);
  }
  async function register() {
    wait(true);
    try {
      const id = await call("register_harness");
      if (id) {
        setTarget(null);
        search("");
        choose(id);
        rescan();
      }
    } finally {
      wait(false);
    }
  }
  return (
    <div className="split configuration">
      <aside>
        <div className="configFilters">
          <h2>Agent Configuration</h2>
          <input
            type="search"
            placeholder="Search all categories"
            aria-label="Search agent configuration"
            value={query}
            onChange={(e) => {
              setTarget(null);
              search(e.target.value);
            }}
          />
          {categories.map(([id, label, Icon]) => (
            <button
              key={id}
              aria-label={label}
              aria-pressed={!term && id === category}
              onClick={() => {
                setTarget(null);
                filter(id);
                choose("");
                search("");
              }}
            >
              <Icon />
              {label}
              <span>
                {data
                  ? items.filter((i) => i.classification === id).length
                  : "…"}
              </span>
            </button>
          ))}
          {target && (
            <div className="configTarget">
              <small>Target · {target}</small>
              <button className="link" onClick={() => setTarget(null)}>
                Show all
              </button>
            </div>
          )}
          {category === "Harness improvement" && !term && (
            <div className="configTools">
              <button disabled={busy} onClick={register}>
                <Plus /> Register harness
              </button>
              <button className="link" onClick={() => manage(true)}>
                Manage registrations
              </button>
            </div>
          )}
          {data?.warnings.length ? (
            <details>
              <summary>Scan notes ({data.warnings.length})</summary>
              {data.warnings.map((note) => (
                <small key={note}>{note}</small>
              ))}
            </details>
          ) : null}
        </div>
        <div className="scroll">
          {matches.map((item) => (
            <button
              className={"result" + (item === current ? " active" : "")}
              key={item.id}
              aria-pressed={item === current}
              title={item.absolute}
              onClick={() => choose(item.id)}
            >
              <b>
                {item.role?.title ??
                  (item.symbol ? <code>{item.symbol}</code> : item.name)}
              </b>
              <small>
                {item.origin}
                {target && matches.length > 1 ? (
                  <span className="targetPath">{item.absolute}</span>
                ) : (
                  item.skill &&
                  " · " + item.absolute.split("/").slice(-2).join("/")
                )}
                {term &&
                  " · " +
                    categories.find((c) => c[0] === item.classification)?.[1]}
              </small>
              {item.duplicate && (
                <small className="controlLabel">Identical copies</small>
              )}
              {item.linked && (
                <small className="controlLabel">Linked to this project</small>
              )}
              {!!item.controls?.length && (
                <small className="controlLabel">{item.purpose}</small>
              )}
            </button>
          ))}
        </div>
      </aside>
      {failure ? (
        <main className="pad">
          <p className="notice" role="alert">
            {failure}
          </p>
        </main>
      ) : current && data ? (
        <Asset
          key={current.id}
          item={current}
          items={data.items}
          go={go}
          props={props}
          refresh={rescan}
          changed={change?.path === current.absolute ? change : undefined}
          done={(undo) => {
            go(current);
            saved({ path: current.absolute, undo });
            rescan();
          }}
          backup={backup?.id === current.id ? backup.path : undefined}
          remember={remember}
        />
      ) : (
        <main className="empty">
          {!data
            ? "Scanning local configuration…"
            : target
              ? matches.length
                ? "Several assets match this target. Choose one to inspect."
                : "No exact match in this category. Show all to choose an asset."
              : term
                ? "No matching assets"
                : "No files detected in this category."}
        </main>
      )}
      {managing && (
        <Dialog
          title="Registered harnesses"
          className="manageHarnesses"
          close={() => {
            manage(false);
            rescan();
          }}
        >
          <HarnessLibrary />
        </Dialog>
      )}
    </div>
  );
}

function Asset({
  item,
  items,
  go,
  props,
  refresh,
  changed,
  done,
  backup,
  remember,
}: {
  item: AgentAsset;
  items: AgentAsset[];
  go: (item: AgentAsset) => void;
  props: Props;
  refresh: () => void;
  changed?: { undo: boolean };
  done: (undo: boolean) => void;
  backup?: string;
  remember: (backup: { id: string; path: string }) => void;
}) {
  const [detail, show] = useState<ConfigurationDetail>();
  const [failure, warn] = useState("");
  const [raw, setRaw] = useState(false);
  const [index, selectVariant] = useState(0);
  const variant = detail?.variants[index] ?? detail?.variants[0];
  const sections = variant?.sections ?? detail?.sections ?? [];
  const spec = item.classification === "Spec improvement" && !!item.role;
  const sourceButton = useRef<HTMLButtonElement>(null);
  const [controlIndex, selectControl] = useState(0);
  const control = item.controls?.[controlIndex];
  const lines =
    control && detail
      ? detail.source.split(/\r\n|[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]/)
      : [];
  if (lines.at(-1) === "") lines.pop();
  const excerpt: [number, number] | undefined =
    control && lines.length
      ? [Math.max(1, control.line - 2), Math.min(lines.length, control.end + 2)]
      : undefined;
  const [review, launch] = useState<{ detail: Discovery; id: string }>();
  const [busy, wait] = useState(false);
  useEffect(() => {
    document
      .querySelector(".configuration .result.active")
      ?.scrollIntoView({ block: "nearest" });
    let active = true;
    call("configuration_detail", item.id).then(
      (result) => {
        if (active) show(result);
      },
      (e) => {
        if (active) warn(e.message);
      },
    );
    return () => {
      active = false;
    };
  }, [item]);
  const byId = new Map(items.map((i) => [i.id, i]));
  const parts = new Set(item.includes);
  for (const id of parts)
    for (const child of byId.get(id)!.includes) parts.add(child);
  function links(title: string, ids: Iterable<string>) {
    const entries = Array.from(ids, (id) => byId.get(id)!);
    if (!entries.length) return null;
    return (
      <section className="configCard" aria-label={title}>
        <strong>{title}</strong>
        {categories.map(([category, label, Icon]) => {
          const group = entries.filter(
            (entry) => entry.classification === category,
          );
          if (!group.length) return null;
          return (
            <div
              key={category}
              className="configLinks"
              role="group"
              aria-label={label}
            >
              <small>
                <Icon aria-hidden="true" />
                {label}
              </small>
              {group.map((entry) => (
                <button
                  key={entry.id}
                  role="link"
                  title={entry.absolute}
                  onClick={() => go(entry)}
                >
                  {entry.name}
                </button>
              ))}
            </div>
          );
        })}
      </section>
    );
  }
  const match = props.initial;
  const canReview =
    match?.classification === item.classification &&
    (match.bucket === "inbox" || match.bucket === "verify") &&
    item.origin !== "Obo built-in" &&
    (item.classification !== "Skill improvement" || item.skill);
  async function start() {
    if (!canReview || !match) return;
    warn("");
    wait(true);
    try {
      const id =
        item.skill ??
        (await call("attach_configuration", match.id, match.version, item.id));
      const discovery = await call("discovery", match.id);
      const file = discovery.files.find((f) => f.id === id);
      if (
        discovery.version !== match.version ||
        (!item.skill && file?.sha256 !== item.sha256)
      )
        throw Error(
          "The discovery or file changed. Refresh Agent Configuration.",
        );
      launch({ detail: discovery, id });
    } catch (e) {
      warn(e instanceof Error ? e.message : "Unable to open this review.");
    } finally {
      wait(false);
    }
  }
  const turns =
    review?.detail.examples.flatMap((e) => [
      e.request,
      e.reply,
      e.correction,
    ]) ?? [];
  return (
    <main>
      <div className="scroll configBody">
        <div className="eyebrow">
          {categories.find((c) => c[0] === item.classification)?.[1]} ·{" "}
          {item.origin}
        </div>
        <div className="row configTitle">
          <h2>
            {item.role?.title ??
              (item.symbol ? <code>{item.symbol}</code> : item.name)}
          </h2>
          {detail?.writable &&
            (item.classification !== "Skill improvement" ||
              detail.skillBody !== null) && (
              <ConfigurationEditor item={item} detail={detail} done={done} />
            )}
        </div>
        {changed && (
          <small role="status">
            {changed.undo ? "Edit undone." : "Changes saved."}
          </small>
        )}
        {item.role ? (
          <WorkflowScope role={item.role} />
        ) : (
          !control && (
            <>
              <p>{item.purpose}</p>
              {detail && !detail.routes && (
                <small>
                  Obo cannot confirm when an agent uses this item or how it
                  affects the result.
                </small>
              )}
            </>
          )
        )}
        {detail && (
          <WorkflowRoutes
            data={detail}
            jump={(id) => {
              const entry = byId.get(id);
              if (entry) go(entry);
              else warn("Refresh Agent Configuration to open this prompt.");
            }}
          />
        )}
        {control ? (
          <>
            <div
              className="configView"
              role="group"
              aria-label="Agent controls"
            >
              {item.controls?.map((c, i) => (
                <button
                  key={c.role}
                  aria-pressed={i === controlIndex}
                  onClick={() => {
                    selectControl(i);
                    setRaw(false);
                  }}
                >
                  {c.role}
                </button>
              ))}
            </div>
            <p>{control.reason}</p>
            {detail && (
              <section className="controlEvidence">
                <div className="row">
                  <strong>
                    {raw ? "Full file" : "Relevant code"} · L{control.line}
                    {control.end !== control.line && "–" + control.end}
                  </strong>
                  <button className="link" onClick={() => setRaw(!raw)}>
                    {raw ? "Show relevant code" : "View full file"}
                  </button>
                </div>
                <pre
                  className="configCode"
                  tabIndex={0}
                  aria-label="Harness source"
                >
                  {excerpt && !raw
                    ? lines.slice(excerpt[0] - 1, excerpt[1]).map((line, i) => {
                        const number = excerpt[0] + i;
                        return (
                          <span
                            key={number}
                            className={
                              number >= control.line && number <= control.end
                                ? "matched"
                                : ""
                            }
                            data-line={number}
                          >
                            {line}
                            {"\n"}
                          </span>
                        );
                      })
                    : detail.source}
                </pre>
              </section>
            )}
          </>
        ) : null}
        {item.linked && (
          <section className="configCard">
            <strong>Linked to this project</strong>
            <code>{item.linked}</code>
            {backup && (
              <small>
                Original folder saved at <code>{backup}</code>
              </small>
            )}
          </section>
        )}
        {item.duplicate && (
          <DuplicateSkills
            copies={items.filter((i) => i.duplicate === item.duplicate)}
            current={item}
            done={(target, path) => {
              remember({ id: target.id, path });
              go(target);
              refresh();
            }}
          />
        )}
        {item.skill ? (
          <button onClick={() => props.skill(item.skill!, item.sha256)}>
            Open in Skills <ArrowUpRight />
          </button>
        ) : (
          item.origin !== "Obo built-in" &&
          item.classification === "Skill improvement" && (
            <button onClick={props.settings}>
              Register skill source in Settings
            </button>
          )
        )}
        {item.origin === "Obo built-in" && (
          <small>
            Installed Obo file · Read only. Open the Obo source project to
            review changes.
          </small>
        )}
        {detail && !detail.writable && item.origin !== "Obo built-in" && (
          <small>This file is read-only.</small>
        )}
        {item.skill && detail?.skillBody === null && (
          <small>
            Fix the skill’s YAML name and description before editing its body.
          </small>
        )}
        {links("Depends on", parts)}
        {!spec && links("Used by", item.workflows)}
        {failure && (
          <div className="notice" role="alert">
            {failure}
          </div>
        )}
        {detail && (
          <>
            {canReview && (
              <div className="row configReview">
                <div>
                  <strong>{match.title}</strong>
                  {!item.skill && (
                    <small>
                      Review attaches this file to the discovery.
                      {excerpt &&
                        " The request starts with lines " +
                          excerpt[0] +
                          "–" +
                          excerpt[1] +
                          "."}
                      {item.lines &&
                        " The request starts with just the selected definition."}
                    </small>
                  )}
                </div>
                <button className="primary" disabled={busy} onClick={start}>
                  Review changes
                </button>
              </div>
            )}
            {detail.rendered !== null ? (
              <div className="configView">
                <button aria-pressed={!raw} onClick={() => setRaw(false)}>
                  {spec
                    ? "Response format"
                    : item.classification === "System prompt improvement"
                      ? "Prompt text"
                      : "Expanded text"}
                </button>
                <button
                  ref={sourceButton}
                  aria-pressed={raw}
                  onClick={() => setRaw(true)}
                >
                  Source
                </button>
              </div>
            ) : item.symbol ? (
              <small>Dynamic prompt · Showing source only</small>
            ) : null}
            {variant && !raw && (
              <>
                {detail.variants.length > 1 && (
                  <label className="variantSelect">
                    Preview request context
                    <select
                      value={index}
                      onChange={(e) => selectVariant(Number(e.target.value))}
                    >
                      {detail.variants.map((v, i) => (
                        <option value={i} key={i}>
                          {v.label}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                <AssemblyDetails value={variant} />
              </>
            )}
            {item.assessmentChoices && !raw ? (
              <AssessmentFormat choices={item.assessmentChoices} />
            ) : !raw && sections.length > 0 ? (
              <div
                className="guidanceSource"
                tabIndex={0}
                aria-label="Asset contents"
              >
                {sections.map(({ id, text }, i) => {
                  const owner = byId.get(id)!;
                  const name = owner.symbol || owner.name;
                  const kind = owner.classification.replace(
                    / improvement$/,
                    "",
                  );
                  return (
                    <section className="promptSection" key={i}>
                      <button
                        role="link"
                        aria-label={kind + " · " + name}
                        data-name={name}
                        title={
                          kind +
                          " · " +
                          name +
                          (id === item.id ? " — Show source" : "")
                        }
                        onClick={() => {
                          if (id !== item.id) return go(owner);
                          setRaw(true);
                          sourceButton.current?.focus();
                          sourceButton.current?.scrollIntoView({
                            block: "nearest",
                          });
                        }}
                      >
                        <ArrowUpRight aria-hidden="true" />
                      </button>
                      <div className="promptText">
                        {item.role ? (
                          <GuidanceText text={text} />
                        ) : (
                          <div className="plain">{text}</div>
                        )}
                      </div>
                    </section>
                  );
                })}
              </div>
            ) : item.role && detail.rendered !== null ? (
              <div
                className="guidanceSource"
                tabIndex={0}
                aria-label="Asset contents"
              >
                <GuidanceText text={raw ? detail.source : detail.rendered} />
              </div>
            ) : (
              !control && (
                <pre
                  className="configCode"
                  tabIndex={0}
                  aria-label={
                    item.classification === "Harness improvement"
                      ? "Harness source"
                      : "Asset contents"
                  }
                >
                  {raw ? detail.source : (detail.rendered ?? detail.source)}
                </pre>
              )
            )}
            {spec && links("Used by", item.workflows)}
            {!!detail.versions.length && (
              <details className="promptAssembly">
                <summary>
                  <ChevronRight /> Version history · {detail.versions.length}
                </summary>
                <small>
                  Last 20 changes observed during configuration scans. The
                  revision covers the source and its dependencies.
                </small>
                <ol>
                  {detail.versions.map((v, i) => (
                    <li key={i}>
                      {new Date(v.observed).toLocaleString()} · Revision{" "}
                      <code title={v.version}>{v.version.slice(0, 10)}</code>
                      <small>
                        Source{" "}
                        <code title={v.source}>{v.source.slice(0, 10)}</code>
                        {!!v.workflows.length &&
                          " · Used by " + v.workflows.join(", ")}
                      </small>
                    </li>
                  ))}
                </ol>
              </details>
            )}
          </>
        )}
      </div>
      {review && (
        <DiscoveryReview
          start={{ target: review.id, lines: item.lines ?? excerpt }}
          detail={review.detail}
          step={match?.action ?? undefined}
          turns={Array.from(new Map(turns.map((t) => [t.ref, t])).values())}
          connection={props.info.config.connection}
          open={props.open}
          selected={props.selected}
          close={() => {
            launch(undefined);
            refresh();
          }}
        />
      )}
    </main>
  );
}

// Only format standalone JSON examples in Obo's Markdown. Keep the original
// tokens if parsing would change a literal, reorder keys or drop a duplicate.
function formatObject(text: string) {
  try {
    const formatted = JSON.stringify(JSON.parse(text), null, 2);
    const tokens = (s: string) =>
      s.match(/"(?:\\.|[^"\\])*"|[^\s"]/g)?.join("");
    if (tokens(formatted) === tokens(text)) return formatted;
  } catch {
    // A project template may contain incomplete JSON.
  }
  return text;
}

function JsonExample({ block }: { block: string }) {
  const suffix = block.endsWith(".") ? "." : "";
  const json = formatObject(suffix ? block.slice(0, -1) : block) + suffix;
  return (
    <pre>
      {json.split("\n").map((line, i) => (
        <span className="jsonLine" key={i}>
          {line.split(/("(?:\\.|[^"\\])*")/g).map((part, j, parts) =>
            j % 2 ? (
              <span
                key={j}
                className={
                  parts[j + 1].trimStart().startsWith(":")
                    ? "jsonKey"
                    : "jsonValue"
                }
              >
                {part}
              </span>
            ) : (
              part
            ),
          )}
        </span>
      ))}
    </pre>
  );
}

function GuidanceText({ text }: { text: string }) {
  const blocks = text.split(/(^\{(?=")[\s\S]*?\}\.?$)/gm);
  return (
    <>
      {blocks.map((block, i) => {
        if (i % 2) return <JsonExample key={i} block={block} />;
        return block
          .trim()
          .split(/\n\s*\n|\n(?=- |\{\{)|(?<=\}\}|[.!?])\r?\n(?=\S)/)
          .map(
            (line, j) =>
              line &&
              (/^\*\*[^*\n]+\*\*$/.test(line) ? (
                <p key={j}>
                  <strong>{line.slice(2, -2)}</strong>
                </p>
              ) : (
                <p
                  key={j}
                  className={line.startsWith("- ") ? "sourceBullet" : undefined}
                >
                  {line
                    .split(/(\{\{[^{}\n]+\}\}|\bcurrent_obo\b)/g)
                    .map((part, k) =>
                      k % 2 ? <code key={k}>{part}</code> : part,
                    )}
                </p>
              )),
          );
      })}
    </>
  );
}

function AssessmentFormat({
  choices,
}: {
  choices: NonNullable<AgentAsset["assessmentChoices"]>;
}) {
  const rows: [string, string, string[]?][] = [
    ["classification", "What needs improving?", choices.classes],
    [
      "target",
      "The exact name, filename or symbol of the existing asset. Return null for a new asset or when the evidence doesn’t identify one asset.",
    ],
    ["status", "Does the issue still need attention?", choices.statuses],
    [
      "new_asset",
      "Return a boolean.",
      ["true to create a new asset", "false to change an existing asset"],
    ],
    ["observation", "The specific problem shown in the cited conversations."],
    [
      "recommendation",
      "What to change, where to change it and when it applies.",
    ],
    ["reasoning", "Why the evidence supports the recommendation."],
    [
      "exceptions",
      "When the advice might not apply or what remains uncertain.",
    ],
    [
      "next_step",
      "One check you can perform now and the result that would confirm the issue.",
    ],
  ];

  return (
    <div className="assessmentFormat" tabIndex={0} aria-label="Asset contents">
      <table>
        <caption>
          <strong>Required fields</strong>
          <p>
            Return all nine fields in one JSON object. Use nonempty strings
            except where a boolean or null is specified.
          </p>
        </caption>
        <thead>
          <tr>
            <th scope="col">Field</th>
            <th scope="col">What to return</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([key, meaning, values]) => (
            <tr key={key}>
              <th scope="row">{key}</th>
              <td>
                {meaning}
                {values && (
                  <ul>
                    {values.map((value) => (
                      <li key={value}>{value}</li>
                    ))}
                  </ul>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function SectionOrder({
  available,
  draft,
  write,
}: {
  available: ConfigurationDetail["available"];
  draft: string;
  write: (text: string) => void;
}) {
  // Keep references intact. Text between references moves as one section.
  const runs = draft.split(/^(\{\{[^{}\n]+\}\})$/m);
  const parts = runs.map((s) => s.trim()).filter(Boolean);
  const options = available.filter((o) => !draft.includes(o.reference));
  function move(from: number, to: number) {
    const reordered = [...parts];
    reordered.splice(to, 0, ...reordered.splice(from, 1));
    // Keep blank lines and indentation in place, including the final newline.
    let index = 0;
    write(
      runs
        .map((s) =>
          s.trim() ? s.replace(s.trim(), () => reordered[index++]) : s,
        )
        .join(""),
    );
  }
  return (
    <details className="promptAssembly">
      <summary>
        <ChevronRight /> Change section order
      </summary>
      {!!options.length && (
        <select
          aria-label="Add shared section"
          value=""
          onChange={(e) =>
            write(draft.trimEnd() + "\n" + e.target.value + "\n")
          }
        >
          <option value="" disabled>
            Add shared section…
          </option>
          {options.map((o) => (
            <option key={o.reference} value={o.reference}>
              {o.name}
            </option>
          ))}
        </select>
      )}
      <ol>
        {parts.map((s, i) => (
          <li key={i}>
            <div className="row">
              <span>{s.length > 90 ? s.slice(0, 88) + "…" : s}</span>
              <div className="actions">
                <button
                  aria-label={`Move section ${i + 1} up`}
                  disabled={!i}
                  onClick={() => move(i, i - 1)}
                >
                  ↑
                </button>
                <button
                  aria-label={`Move section ${i + 1} down`}
                  disabled={i === parts.length - 1}
                  onClick={() => move(i, i + 1)}
                >
                  ↓
                </button>
              </div>
            </div>
          </li>
        ))}
      </ol>
    </details>
  );
}

function ConfigurationEditor({
  item,
  detail,
  done,
}: {
  item: AgentAsset;
  detail: ConfigurationDetail;
  done: (undo: boolean) => void;
}) {
  const original = (detail.skillBody ?? detail.source).replaceAll("\r\n", "\n");
  const [draft, write] = useState(original);
  const [open, show] = useState(false);
  const [preview, display] = useState<{
    token: string;
    diff: string;
    workflow: WorkflowReport | null;
  }>();
  const workflow = useWorkflow(
    "manual",
    preview?.token || "",
    preview?.workflow,
  );
  const [undo, reversing] = useState(false);
  const [busy, wait] = useState(false);
  const [error, warn] = useState("");
  const [discard, confirm] = useState(false);
  const dirty = draft !== original;

  function close() {
    show(false);
    display(undefined);
    warn("");
    write(original);
    reversing(false);
    confirm(false);
  }
  async function compare(reverse: boolean) {
    wait(true);
    warn("");
    reversing(reverse);
    show(true);
    try {
      display(
        await call(
          "preview_configuration",
          item.id,
          item.sha256,
          reverse ? null : draft,
        ),
      );
    } catch (e) {
      warn(e instanceof Error ? e.message : "Could not preview the changes.");
    } finally {
      wait(false);
    }
  }
  async function save() {
    if (!preview || busy) return;
    wait(true);
    try {
      await call("save_configuration", preview.token, workflow.acknowledgment);
      done(undo);
    } catch (e) {
      display(undefined);
      warn(e instanceof Error ? e.message : "Could not save the file.");
    } finally {
      wait(false);
    }
  }
  return (
    <div className="actions">
      {detail.undo && (
        <button onClick={() => compare(true)}>
          <Undo2 /> Undo
        </button>
      )}
      <button onClick={() => show(true)}>
        <Pencil /> Edit
      </button>
      {open && (
        <Dialog
          title={
            undo
              ? "Undo last edit"
              : preview
                ? "Preview changes"
                : "Edit configuration"
          }
          className="configEditor"
          close={busy ? undefined : () => (dirty ? confirm(true) : close())}
        >
          <div className="pad scroll">
            {item.role && (
              <>
                <strong>{item.role.title}</strong>
                <WorkflowScope role={item.role} />
              </>
            )}
            {!preview && <WorkflowRoutes data={detail} />}
            <small>
              {item.skill ? (
                "Editing the skill body preserves its metadata. Changes affect all linked projects."
              ) : item.lines ? (
                <>
                  Editing <code className="inline">{item.symbol}</code> ·{" "}
                  {item.lines[0] === item.lines[1]
                    ? "Line " + item.lines[0]
                    : "Lines " + item.lines.join("–")}
                </>
              ) : (
                "Full file"
              )}
              {!!item.workflows.length &&
                " Changes affect all workflows using this definition."}
            </small>
            {!preview && !undo && !!detail.variants.length && (
              <SectionOrder
                available={detail.available}
                draft={draft}
                write={write}
              />
            )}
            {workflow.panel}
            {preview ? (
              <Diff
                text={preview.diff}
                before={item.lines ? undefined : detail.source}
                left="Current"
                right={undo ? "Restored" : "Edited"}
              />
            ) : !undo ? (
              <textarea
                aria-label="Configuration source"
                autoFocus
                spellCheck={false}
                autoCapitalize="off"
                value={draft}
                readOnly={busy}
                onChange={(e) => {
                  write(e.target.value);
                  warn("");
                  confirm(false);
                }}
              />
            ) : busy ? (
              <p>Preparing diff…</p>
            ) : null}
            {error && (
              <p className="notice" role="alert">
                {error}
              </p>
            )}
          </div>
          {discard ? (
            <footer>
              <b>Discard unsaved changes?</b>
              <div className="actions">
                <button onClick={() => confirm(false)}>Keep editing</button>
                <button className="danger" onClick={close}>
                  Discard changes
                </button>
              </div>
            </footer>
          ) : (
            <footer>
              <span>
                {preview ? "Saves locally" : "Local edit · No model request"}
              </span>
              <div className="actions">
                {preview && !undo ? (
                  <button disabled={busy} onClick={() => display(undefined)}>
                    Back to edit
                  </button>
                ) : (
                  <button
                    disabled={busy}
                    onClick={() => (dirty ? confirm(true) : close())}
                  >
                    Cancel
                  </button>
                )}
                {preview ? (
                  <button
                    className="primary"
                    disabled={busy || workflow.blocked}
                    onClick={save}
                  >
                    {undo ? "Confirm undo" : "Save"}
                  </button>
                ) : (
                  !undo && (
                    <button
                      className="primary"
                      disabled={!dirty || busy}
                      onClick={() => compare(false)}
                    >
                      Preview diff
                    </button>
                  )
                )}
              </div>
            </footer>
          )}
        </Dialog>
      )}
    </div>
  );
}

function DuplicateSkills({
  copies,
  current,
  done,
}: {
  copies: AgentAsset[];
  current: AgentAsset;
  done: (target: AgentAsset, path: string) => void;
}) {
  const [plan, preview] = useState<ProjectLink & { token: string }>();
  const [busy, wait] = useState(false);
  const [error, warn] = useState("");
  const sources = copies.filter((item) => item.consolidatable);
  async function check(item: AgentAsset) {
    wait(true);
    warn("");
    try {
      preview(
        await call("preview_link", item.skill, "consolidate", item.sha256),
      );
    } catch (e) {
      warn(
        e instanceof Error ? e.message : "Unable to compare the skill folders.",
      );
    } finally {
      wait(false);
    }
  }
  async function confirm() {
    if (!plan || busy) return;
    wait(true);
    try {
      const path = await call("apply_link", plan.token);
      if (path)
        done(
          sources.find((s) => s.skill === plan.key)!,
          path,
        );
    } catch (e) {
      warn(e instanceof Error ? e.message : "Unable to link the skill.");
    } finally {
      preview(undefined);
      wait(false);
    }
  }
  function cancel() {
    preview(undefined);
    void call("cancel_link");
  }
  return (
    <section className="configCard skillCopies">
      <strong>Identical copies</strong>
      {copies
        .filter((i) => i !== current)
        .map((i) => (
          <small key={i.id}>
            {i.origin} copy <code>{i.absolute}</code>
          </small>
        ))}
      {sources.length ? (
        <>
          <p>Keep one registered copy and link this project to it.</p>
          {sources.map((item) => (
            <div key={item.id}>
              {sources.length > 1 && <code>{item.absolute}</code>}
              <button disabled={busy} onClick={() => check(item)}>
                Consolidate…
              </button>
            </div>
          ))}
        </>
      ) : (
        <small>
          Only an untracked project copy in .agents/skills can be linked to an
          eligible registered source.
        </small>
      )}
      {error && <p role="alert">{error}</p>}
      {plan && (
        <Dialog title="Consolidate skill?" close={busy ? undefined : cancel}>
          <div className="pad">
            <strong>Keep the registered folder</strong>
            <code>{plan.source}</code>
            <strong>Replace the project copy with a symbolic link</strong>
            <code>{plan.destination}</code>
            <p>
              Obo will back up the original folder privately. Future changes to
              the shared folder, including scripts, will apply here. Edits
              through the link change the shared files.
            </p>
            <p>Keep this machine-specific link out of Git commits.</p>
            <div className="actions">
              <button disabled={busy} onClick={cancel}>
                Cancel
              </button>
              <button className="primary" disabled={busy} onClick={confirm}>
                Replace copy with link
              </button>
            </div>
          </div>
        </Dialog>
      )}
    </section>
  );
}
