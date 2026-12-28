import { useEffect, useRef, useState } from "react";
import {
  ArrowUpRight,
  ChevronRight,
  FileCode2,
  GitBranch,
  MessagesSquare,
  Braces,
  FileText,
} from "lucide-react";
import {
  call,
  type AgentAsset,
  type ConfigurationDetail,
  type HarnessDiagram,
  type HarnessNode,
} from "./api";
import "./harnessFlow.css";

function Connections({
  diagram,
  active,
  board,
}: {
  diagram: HarnessDiagram;
  active: string;
  board: React.RefObject<HTMLDivElement | null>;
}) {
  const [paths, set] = useState<string[]>([]);
  useEffect(() => {
    const canvas = board.current!;
    const boxes = new Map(
      Array.from(canvas.querySelectorAll("button"), (el) => [
        el.dataset.node,
        el,
      ]),
    );
    function measure() {
      const center = (box: HTMLElement) => box.offsetLeft + box.offsetWidth / 2;
      set(
        diagram.edges.map(([from, to]) => {
          const a = boxes.get(from)!,
            b = boxes.get(to)!;
          const x = center(a),
            y = a.offsetTop + a.offsetHeight;
          const u = center(b),
            v = b.offsetTop - 2;
          const mid = (y + v) / 2;
          // Longer edges run around the intermediate rows.
          const turn =
            v - y > 34
              ? `V${y + 9} H6 V${v - 9} H${u} V${v}`
              : `C${x} ${mid} ${u} ${mid} ${u} ${v}`;
          return `M${x} ${y} ${turn} m-4 -4 l4 4 4 -4`;
        }),
      );
    }
    const observer = new ResizeObserver(measure);
    observer.observe(canvas);
    boxes.forEach((el) => observer.observe(el));
    measure();
    return () => observer.disconnect();
  }, [board, diagram]);
  return (
    <svg aria-hidden="true" className="flowEdges">
      {paths.map((d, i) => (
        <path
          key={i}
          d={d}
          className={diagram.edges[i].includes(active) ? "near" : ""}
        />
      ))}
    </svg>
  );
}

function PromptSteps({
  asset,
  items,
  open,
}: {
  asset: AgentAsset;
  items: Map<string, AgentAsset>;
  open: (asset: AgentAsset) => void;
}) {
  const [detail, set] = useState<ConfigurationDetail>();
  const [failure, warn] = useState("");
  const [choice, select] = useState(0);
  useEffect(() => {
    let live = true;
    call("configuration_detail", asset.id).then(
      (d) => {
        if (live) set(d);
      },
      (e) => {
        if (live) warn(e.message);
      },
    );
    return () => {
      live = false;
    };
  }, [asset.id]);
  if (failure) return <small role="alert">{failure}</small>;
  if (!detail) return <small>Reading prompt…</small>;
  const variant = detail.variants[choice];
  const parts = variant?.sections ?? detail.sections;
  if (!parts.length)
    return <small>Section order unavailable. Inspect the prompt source.</small>;
  return (
    <>
      <div className="flowCaption">Detected section order</div>
      {detail.variants.length > 1 && (
        <select
          aria-label="Prompt variant"
          value={choice}
          onChange={(e) => select(Number(e.target.value))}
        >
          {detail.variants.map((v, i) => (
            <option key={i} value={i}>
              {v.label}
            </option>
          ))}
        </select>
      )}
      <ol className="flowSteps">
        {parts.map(({ id }, i) => {
          const part = items.get(id);
          return (
            <li key={i}>
              {part ? (
                <button className="link" onClick={() => open(part)}>
                  {part.symbol || part.name}
                  <ArrowUpRight />
                </button>
              ) : (
                "Unavailable"
              )}
            </li>
          );
        })}
      </ol>
    </>
  );
}

function NodeInfo({
  node,
  items,
  open,
}: {
  node: HarnessNode;
  items: Map<string, AgentAsset>;
  open: (item: AgentAsset) => void;
}) {
  const asset = node.assetId ? items.get(node.assetId) : undefined;
  const fn = node.definition;
  return (
    <div className="flowInfo" aria-live="polite">
      <strong>{node.label}</strong>
      {node.note && <p>{node.note}</p>}
      {asset && (
        <>
          <button className="openAsset" onClick={() => open(asset)}>
            Open {asset.role?.title ?? asset.name}
            <ArrowUpRight />
          </button>
          {asset.classification === "System prompt improvement" && (
            <PromptSteps asset={asset} items={items} open={open} />
          )}
        </>
      )}
      {node.missingAsset && (
        <small role="alert">Asset unavailable here · {node.missingAsset}</small>
      )}
      {node.context && (
        <>
          <div className="flowCaption">Example context</div>
          <small>Running Obo · Synthetic exchange and current menu</small>
          <details>
            <summary>
              <ChevronRight />
              Inspect request data
            </summary>
            <pre>{JSON.stringify(node.context, null, 2)}</pre>
          </details>
        </>
      )}
      {node.sampleError && <small role="alert">{node.sampleError}</small>}
      {node.code && (
        <details>
          <summary>
            <ChevronRight /> Implementation
          </summary>
          <code>{node.code.replace("#", " · ")}</code>
          {fn ? (
            <>
              <small>
                Lines {fn.line}–{fn.end}
              </small>
            </>
          ) : (
            <small role="alert">
              No unique definition found in the scanned code.
            </small>
          )}
        </details>
      )}
      {!node.note &&
        !node.assetId &&
        !node.code &&
        !node.context &&
        !node.missingAsset && <small>Authored step · No linked asset</small>}
    </div>
  );
}

function CallMap({
  diagram,
  active,
  choose,
}: {
  diagram: HarnessDiagram;
  active: HarnessNode;
  choose: (id: string) => void;
}) {
  const options = diagram.nodes.filter((n) => n.definition);
  const fn = active.definition!;
  const module = active.code!.split("#")[0];
  const calls = new Map<string, number[]>();
  for (const { name, line } of fn.calls) {
    const lines = calls.get(name) ?? [];
    lines.push(line);
    calls.set(name, lines);
  }
  return (
    <div className="callMap">
      <select
        aria-label="Function to trace"
        value={active.id}
        onChange={(e) => choose(e.target.value)}
      >
        {options.map((n) => (
          <option key={n.id} value={n.id}>
            {n.label}
          </option>
        ))}
      </select>
      <small>
        Direct calls in the scanned source. Branches may run separately.
      </small>
      <code className="callRoot">{active.code!.replace("#", " · ")}</code>
      <ul className="flowCalls">
        {[...calls].map(([name, lines]) => {
          const ref = name.includes(".")
            ? name.replace(".", ".py#")
            : module + "#" + name;
          const target = options.find((n) => n.code === ref && n !== active);
          return (
            <li key={name}>
              {target ? (
                <button
                  className="link"
                  title={"Inspect " + target.label}
                  onClick={() => choose(target.id)}
                >
                  <code>{name}</code>
                  <ArrowUpRight />
                </button>
              ) : (
                <code>{name}</code>
              )}
              <small>
                L{lines[0]}
                {lines.length > 1 ? " × " + lines.length : ""}
              </small>
            </li>
          );
        })}
      </ul>
      {!calls.size && <small>No direct calls found.</small>}
      {fn.limited && <small>Showing the first 40 calls.</small>}
    </div>
  );
}

export function HarnessFlow({
  diagram,
  items,
  selected,
  choose,
  open,
}: {
  diagram: HarnessDiagram;
  items: Map<string, AgentAsset>;
  selected?: string;
  choose: (key: string) => void;
  open: (asset: AgentAsset, key: string) => void;
}) {
  const nodes = new Map(diagram.nodes.map((n) => [n.id, n]));
  const active =
    nodes.get(selected ?? "") ??
    diagram.nodes.find(
      (n) =>
        n.assetId &&
        items.get(n.assetId)?.classification === "System prompt improvement",
    ) ??
    diagram.nodes[0];
  const board = useRef<HTMLDivElement>(null);
  const [detected, toggle] = useState(false);
  const firstCode = diagram.nodes.find((n) => n.definition);
  const showCalls = detected && !!active.definition;
  return (
    <section className="harnessFlow" aria-label="Harness flow">
      <div className="flowTitle">
        <GitBranch aria-hidden="true" />
        {firstCode ? (
          <>
            <button aria-pressed={!showCalls} onClick={() => toggle(false)}>
              Authored flow
            </button>
            <button
              aria-pressed={showCalls}
              onClick={() => {
                if (!active.definition) choose(firstCode.id);
                toggle(true);
              }}
            >
              Detected calls
            </button>
          </>
        ) : (
          "Authored flow"
        )}
        <small>{diagram.title ?? (showCalls ? "Python" : "Mermaid")}</small>
      </div>
      <small className="flowScope">
        {showCalls
          ? "Generated locally from source. This map stays in the reviewer."
          : "This diagram documents the intended flow. Obo only sends it when you include it in a review."}
      </small>
      {diagram.changed && (
        <p className="notice" role="alert">
          Review this diagram. Code or linked assets have changed since this
          version was first opened.
        </p>
      )}
      <div className="flowLayout">
        {showCalls ? (
          <CallMap diagram={diagram} active={active} choose={choose} />
        ) : (
          <div className="flowScroll">
            <div className="flowBoard" ref={board}>
              <Connections diagram={diagram} board={board} active={active.id} />
              {diagram.rows.map((row, i) => (
                <div key={i} className="flowRow">
                  {row.map((id) => {
                    const node = nodes.get(id)!;
                    const asset = node.assetId ? items.get(node.assetId) : null;
                    const Icon = node.context
                      ? Braces
                      : asset?.classification === "System prompt improvement"
                        ? MessagesSquare
                        : asset
                          ? FileText
                          : FileCode2;
                    const next = diagram.edges
                      .filter(([from]) => from === id)
                      .map(([, to]) => nodes.get(to)!.label);
                    return (
                      <button
                        key={id}
                        data-node={id}
                        aria-pressed={id === active.id}
                        aria-description={
                          next.length
                            ? "Next steps — " + next.join(", ")
                            : "Final step"
                        }
                        onClick={() => choose(id)}
                        title={
                          node.missingAsset
                            ? "Missing asset · " + node.missingAsset
                            : node.code && !node.definition
                              ? "Definition unavailable · " + node.code
                              : undefined
                        }
                      >
                        <Icon aria-hidden="true" />
                        {node.label}
                      </button>
                    );
                  })}
                </div>
              ))}
            </div>
          </div>
        )}
        <NodeInfo
          key={active.id}
          node={active}
          items={items}
          open={(asset) => open(asset, active.id)}
        />
      </div>
    </section>
  );
}
