import { useEffect, useState } from "react";
import { ChevronRight } from "lucide-react";
import { type Discovery, type Preview, type Turn } from "./api";
import { ModelPreview } from "./review";
import { CurrentAssets, type AssetChoice } from "./currentAssets";

type Item = {
  id: string;
  label: string;
  turn: Turn;
  refs: string[];
};

export function exampleItems(examples: Discovery["examples"]): Item[] {
  return examples.map(({ request, reply, correction }, i) => ({
    id: correction.ref,
    label: "Example " + (i + 1),
    turn: correction,
    refs: [request.ref, reply.ref, correction.ref],
  }));
}

export function turnItems(turns: Turn[]): Item[] {
  return turns.map((turn, i) => ({
    id: turn.ref,
    label: "Turn " + (i + 1),
    turn,
    refs: [turn.ref],
  }));
}

// Adjacent exchanges can share a message. Excluding one must also keep
// that message out of the request when it occurs in another example.
export function remaining(items: Item[], excluded: string[]) {
  const hidden = new Set(
    items
      .filter((item) => excluded.includes(item.id))
      .flatMap((item) => item.refs),
  );
  return items
    .filter((item) => !item.refs.some((ref) => hidden.has(ref)))
    .map((item) => item.id);
}

export function PrivacyOptions({
  items,
  excluded,
  change,
  busy,
  minimum = 1,
}: {
  items: Item[];
  excluded: string[];
  change: (ids: string[]) => void;
  busy: boolean;
  minimum?: number;
}) {
  const included = remaining(items, excluded);
  const examples = items.some((item) => item.refs.length > 1);
  return (
    <details className="privacyOptions">
      <summary>
        <ChevronRight /> Privacy exclusions
        {excluded.length > 0 &&
          " · " + (items.length - included.length) + " excluded"}
      </summary>
      <small>
        Check items to omit them from this request. The original discovery stays
        intact.
      </small>
      {items.map(({ id, label, turn }) => {
        const checked = excluded.includes(id);
        const shared = !checked && !included.includes(id);
        const next = checked
          ? excluded.filter((ref) => ref !== id)
          : [...excluded, id];
        return (
          <label key={id}>
            <input
              type="checkbox"
              aria-label={"Exclude " + label.toLowerCase()}
              checked={checked || shared}
              disabled={
                busy ||
                shared ||
                (!checked && remaining(items, next).length < minimum)
              }
              onChange={() => change(next)}
            />
            <span>
              {label} · {turn.role === "user" ? "You" : "Codex"} ·{" "}
              {turn.stamp.slice(0, 10)} · {turn.session.slice(0, 12)} · L
              {turn.line}
              {shared && " · Shares an excluded message"}
              <small>{(turn.excerpt ?? turn.text).slice(0, 140)}</small>
            </span>
          </label>
        );
      })}
      <small>
        {examples
          ? (minimum > 2
              ? `At least ${minimum} examples are required.`
              : minimum === 2
                ? "At least two examples are required."
                : "At least one example is required.") +
            " Examples that share an excluded message are also omitted."
          : "At least one supporting turn is required."}
      </small>
    </details>
  );
}

export function EvidencePreview({
  items,
  minimum,
  build,
  submit,
  close,
  subscription,
  file,
  allowAssets,
}: {
  items: Item[];
  minimum?: number;
  build: (refs: string[], assets: AssetChoice[]) => Promise<Preview>;
  allowAssets?: boolean;
  submit: (token: string) => Promise<void>;
  close: () => void;
  subscription: boolean;
  file?: { name: string; lines?: [number, number] };
}) {
  const [excluded, exclude] = useState<string[]>([]);
  const [assets, selectAssets] = useState<AssetChoice[]>([]);
  const [preview, show] = useState<Preview>();
  const [error, warn] = useState("");
  const refs = remaining(items, excluded);
  // Authorise only the exact payload returned by the bridge for this selection.
  useEffect(() => {
    let active = true;
    build(refs, assets).then(
      (result) => {
        if (active) show(result);
      },
      (err) => {
        if (active) warn(err.message);
      },
    );
    return () => {
      active = false;
    };
  }, [excluded, assets]);
  return (
    <ModelPreview
      preview={preview}
      error={error}
      privacy={
        <>
          {allowAssets && (
            <CurrentAssets
              selected={assets}
              change={(choices) => {
                show(undefined);
                warn("");
                selectAssets(choices);
              }}
            />
          )}
          <PrivacyOptions
            items={items}
            minimum={minimum}
            busy={!preview && !error}
            excluded={excluded}
            change={(next) => {
              show(undefined);
              warn("");
              exclude(next);
            }}
          />
        </>
      }
      fileReview={file && { ...file, count: refs.length }}
      subscription={subscription}
      close={close}
      submit={async () => {
        if (preview) await submit(preview.token);
      }}
    />
  );
}
