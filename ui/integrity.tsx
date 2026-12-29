import { useEffect, useRef, useState } from "react";
import { ArrowUpRight, ChevronRight, RefreshCw } from "lucide-react";
import {
  call,
  type AgentAsset,
  type IntegrityFinding,
  type IntegrityReview,
  type LibraryScan,
  type Preview,
} from "./api";
import { CurrentAssets, type AssetChoice } from "./currentAssets";
import { ModelPreview } from "./review";
import "./integrity.css";

const statuses = ["Confirmed", "Suspected", "Unknown"] as const;

export function IntegrityReport({
  data,
  current,
  open,
  rescan,
  subscription,
}: {
  data: LibraryScan;
  current?: AgentAsset;
  open: (item: AgentAsset) => void;
  rescan: () => void;
  subscription: boolean;
}) {
  const [status, filter] = useState("All");
  const [focus, scope] = useState(false);
  const [selection, select] = useState<AssetChoice[]>([]);
  const [preview, show] = useState<Preview>();
  const [review, display] = useState<IntegrityReview>();
  const [cached, reuse] = useState(false);
  const [busy, wait] = useState(false);
  const [error, warn] = useState("");
  const panel = useRef<HTMLDetailsElement>(null);
  const byId = new Map(data.items.map((i) => [i.id, i]));
  const connected = new Set<string>();
  function collect(field: "includes" | "workflows") {
    const pending = current ? [current.id] : [];
    const seen = new Set<string>();
    while (pending.length) {
      const id = pending.pop()!;
      if (seen.has(id)) continue;
      seen.add(id);
      connected.add(id);
      pending.push(...(byId.get(id)?.[field] ?? []));
    }
  }
  if (focus) {
    collect("includes");
    collect("workflows");
  }
  const findings = data.integrity.findings.filter(
    (f) =>
      !focus ||
      connected.has(f.asset) ||
      (f.related && connected.has(f.related)),
  );
  const visible = findings
    .filter((f) => status === "All" || f.status === status)
    .sort((a, b) => statuses.indexOf(a.status) - statuses.indexOf(b.status));

  useEffect(() => {
    if (
      selection.length ||
      busy ||
      preview ||
      review ||
      focus ||
      status !== "All"
    )
      return;
    const timer = window.setInterval(() => {
      if (!document.hidden && !panel.current?.open) rescan();
    }, 300000);
    return () => window.clearInterval(timer);
  }, [selection, busy, preview, review, focus, status, rescan]);

  function change(next: AssetChoice[]) {
    warn("");
    display(undefined);
    select(next);
  }

  async function prepare() {
    wait(true);
    warn("");
    try {
      const plan = await call("preview_integrity", selection);
      if ("cached" in plan) {
        reuse(true);
        display(plan.cached);
      } else show(plan);
    } catch (e) {
      warn(e instanceof Error ? e.message : "Cannot preview this selection.");
    } finally {
      wait(false);
    }
  }

  function card(f: IntegrityFinding, index: number) {
    const sources = [f.asset, f.related].flatMap((id) =>
      id && byId.has(id) ? [byId.get(id)!] : [],
    );
    return (
      <article key={index} className="configCard integrityFinding">
        <div className="row">
          <strong>{f.check}</strong>
          <span data-status={f.status}>{f.status}</span>
        </div>
        {sources.map((item) => (
          <button
            key={item.id}
            className="link"
            title={item.absolute}
            onClick={() => open(item)}
          >
            {item.role?.title ?? item.name}
            <ArrowUpRight />
          </button>
        ))}
        <small>{sources.map((i) => i.absolute).join(" · ")}</small>
        <p>{f.reason ? <q>{f.evidence}</q> : f.evidence}</p>
        {f.reason && <p>{f.reason}</p>}
        {!!f.cases.length && <small>{f.cases.join(" · ")}</small>}
        <p>{f.action}</p>
        {!f.reason && f.check !== "Empty asset" && (
          <button
            disabled={busy}
            onClick={() => {
              change(sources.map(({ id, sha256 }) => ({ id, sha256 })));
              if (panel.current) {
                panel.current.open = true;
                panel.current.scrollIntoView({ block: "start" });
              }
            }}
          >
            Review these assets
          </button>
        )}
      </article>
    );
  }
  return (
    <main>
      <div className="scroll configBody integrityReport">
        <div className="eyebrow">Library · Local scan</div>
        <div className="row">
          <h2>Asset integrity</h2>
          <button onClick={rescan} disabled={busy}>
            <RefreshCw /> Rescan
          </button>
        </div>
        <p>
          {data.items.length} assets inspected · {data.integrity.variants}{" "}
          prompt variants exercised with synthetic inputs
        </p>
        <small>
          Local checks run on each Library scan and every five minutes while
          this report is idle. No files are changed. Unknown results need more
          evidence.
        </small>
        {!!data.warnings.length && (
          <details>
            <summary>
              <ChevronRight /> Scan limits and warnings ({data.warnings.length})
            </summary>
            {data.warnings.map((w) => (
              <p key={w}>{w}</p>
            ))}
          </details>
        )}
        <details ref={panel} className="configCard integrityModel">
          <summary>
            <ChevronRight /> Semantic review · Optional model request
          </summary>
          <p>
            Choose text to check responsibilities, overlap and unsupported
            claims. Only an approved preview goes to the model.
          </p>
          <CurrentAssets
            inventory={data}
            selected={selection}
            change={change}
            busy={busy}
          />
          {!!selection.length && (
            <small>
              {selection.map((s) => byId.get(s.id)?.name).join(" · ")}
            </small>
          )}
          <button
            disabled={busy || !selection.some((s) => !s.nameOnly)}
            onClick={prepare}
          >
            Preview integrity review
          </button>
          {error && (
            <p className="notice" role="alert">
              {error}
            </p>
          )}
          {review && (
            <>
              <h3>
                {cached ? "Reused review" : "Model review"} ·{" "}
                {review.findings.length} suspected
              </h3>
              <p>{review.limits}</p>
              {review.findings.map(card)}
            </>
          )}
        </details>
        <h3>Local findings</h3>
        {current && (
          <label className="row integrityScope">
            <input
              type="checkbox"
              checked={focus}
              onChange={(e) => scope(e.target.checked)}
            />
            Only {current.role?.title ?? current.name} and linked assets
          </label>
        )}
        <div className="configView">
          {["All", ...statuses].map((s) => (
            <button
              key={s}
              aria-pressed={s === status}
              onClick={() => filter(s)}
            >
              {s} ·{" "}
              {s === "All"
                ? findings.length
                : findings.filter((f) => f.status === s).length}
            </button>
          ))}
        </div>
        {visible.length ? (
          visible.map(card)
        ) : (
          <p>
            No findings in this view. Local checks cannot establish runtime
            behavior or prove that an asset is unused.
          </p>
        )}
      </div>
      {preview && (
        <ModelPreview
          preview={preview}
          subscription={subscription}
          close={() => show(undefined)}
          submit={async () => {
            try {
              display(await call("analyse_integrity", preview.token));
              reuse(false);
            } catch (e) {
              warn(
                e instanceof Error
                  ? e.message
                  : "Could not review these assets.",
              );
            }
          }}
        />
      )}
    </main>
  );
}
