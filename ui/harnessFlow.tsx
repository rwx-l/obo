import { useEffect, useLayoutEffect, useRef, useState } from "react";
import {
  ArrowUpRight,
  ChevronRight,
  Workflow,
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
import { StepTools, StepBehavior } from "./harnessStep";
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
  if (!parts.length) return <small>Section order unavailable.</small>;
  return (
    <details>
      <summary>
        <ChevronRight />
        Detected section order ({parts.length})
      </summary>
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
    </details>
  );
}

function NodeInfo({
  editable,
  done,
  node,
  items,
  open,
}: {
  editable: boolean;
  done: (undo: boolean) => void;
  node: HarnessNode;
  items: Map<string, AgentAsset>;
  open: (item: AgentAsset) => void;
}) {
  const asset = node.assetId ? items.get(node.assetId) : undefined;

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
        <small role="alert">Linked asset unavailable here</small>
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
      <StepTools node={node} editable={editable} done={done} />
      {!node.note &&
        !node.assetId &&
        !node.linked &&
        !node.context &&
        !node.missingAsset && <small>Authored step · No linked asset</small>}
    </div>
  );
}

export function HarnessFlow({
  diagramIndex,
  operations,
  editable,
  done,
  diagram,
  items,
  selected,
  choose,
  open,
}: {
  operations: React.ReactNode;
  diagramIndex: number;
  editable: boolean;
  done: (undo: boolean) => void;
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
  useLayoutEffect(() => toggle(false), [diagram]);
  return (
    <section className="harnessFlow" aria-label="Harness flow">
      <div className="flowTitle">
        {operations || (
          <span>
            <GitBranch aria-hidden="true" />
            {diagram.title || "Workflow"}
          </span>
        )}
        <div className="flowMode" role="group" aria-label="Flow view">
          <button aria-pressed={!detected} onClick={() => toggle(false)}>
            Overview
          </button>
          <button aria-pressed={detected} onClick={() => toggle(true)}>
            Behavior
          </button>
        </div>
      </div>
      {diagram.changed && (
        <p className="notice" role="alert">
          Review this diagram. The underlying behavior or linked assets have
          changed since this version was first opened.
        </p>
      )}
      <div className="flowLayout" key={diagramIndex}>
        {detected ? (
          <div className="behaviorPanel">
            <select
              aria-label="Operation"
              value={active.id}
              onChange={(e) => choose(e.target.value)}
            >
              {diagram.nodes.map((n) => (
                <option key={n.id} value={n.id}>
                  {n.label}
                </option>
              ))}
            </select>
            <StepBehavior key={active.step} node={active} />
          </div>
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
                          : Workflow;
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
                            ? "Linked asset unavailable"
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
          key={active.step}
          editable={editable}
          done={done}
          node={active}
          items={items}
          open={(asset) => open(asset, active.id)}
        />
      </div>
      <small className="flowScope">
        {detected
          ? "Local analysis only. A declared rule describes intent. Inferred behavior can vary when the harness runs."
          : "Select a step and open Behavior to inspect its decisions, constraints and side effects."}
      </small>
    </section>
  );
}
