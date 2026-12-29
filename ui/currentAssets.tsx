import { useState } from "react";
import { ChevronRight } from "lucide-react";
import { call, type AgentAsset } from "./api";

export type AssetChoice = Pick<AgentAsset, "id" | "sha256"> & {
  nameOnly?: boolean;
  lines?: [number, number];
};

function choice({ id, sha256 }: AgentAsset): AssetChoice {
  return { id, sha256 };
}

export function CurrentAssets({
  selected,
  change,
  busy,
  inventory,
}: {
  inventory?: { items: AgentAsset[]; warnings: string[] };
  selected: AssetChoice[];
  change: (choices: AssetChoice[]) => void;
  busy?: boolean;
}) {
  const [loaded, set] = useState<{
    items: AgentAsset[];
    warnings: string[];
  }>();
  const catalog = inventory ?? loaded;
  const [error, warn] = useState("");
  const [query, search] = useState("");
  const [loading, load] = useState(false);
  async function refresh() {
    load(true);
    warn("");
    try {
      set(await call("agent_configuration"));
    } catch (e) {
      warn(e instanceof Error ? e.message : "Could not load assets.");
    } finally {
      load(false);
    }
  }
  const chosen = new Map(selected.map((a) => [a.id, a]));
  const items = catalog?.items ?? [];
  const matches = items.filter((i) =>
    [i.name, i.classification, i.absolute, i.purpose]
      .join(" ")
      .toLowerCase()
      .includes(query.trim().toLowerCase()),
  );
  const count = selected.filter((a) => !a.nameOnly).length;
  return (
    <details
      className="privacyOptions currentAssets"
      onToggle={(e) => {
        if (e.currentTarget.open && !catalog && !loading) void refresh();
      }}
    >
      <summary>
        <ChevronRight /> Current assets
        {selected.length > 0 &&
          ` · ${count} with text · ${selected.length - count} names only`}
      </summary>
      <small>
        Share snapshots from the Library with this request. Local paths stay out
        of the asset list. Check the text for secrets and paths before sending.
        Harness diagrams are omitted. If the request exceeds 64 KiB, narrow the
        selection or choose lines.
      </small>
      {error && <small role="alert">{error}</small>}
      {loading && <small role="status">Reading local assets…</small>}
      {catalog?.warnings.map((w) => (
        <small key={w}>{w}</small>
      ))}
      <fieldset disabled={busy || loading}>
        <div className="row">
          <button
            disabled={!items.length}
            onClick={() =>
              change(items.map((i) => ({ ...choice(i), nameOnly: true })))
            }
          >
            Names only for all
          </button>
          <button
            disabled={!matches.length}
            onClick={() => {
              for (const item of matches) chosen.set(item.id, choice(item));
              change([...chosen.values()]);
            }}
          >
            {query.trim() ? "Include matching text" : "Include all text"}
          </button>
          <button disabled={!selected.length} onClick={() => change([])}>
            Clear assets
          </button>
          {!inventory && (
            <button
              onClick={() => {
                change([]);
                void refresh();
              }}
            >
              Reset and refresh
            </button>
          )}
        </div>
        {catalog && (
          <>
            <input
              type="search"
              aria-label="Filter current assets"
              placeholder="Find by name, type or purpose"
              value={query}
              onChange={(e) => search(e.target.value)}
            />
            <div className="currentAssetList">
              {!matches.length && <small>No matching assets.</small>}
              {matches.map((item) => {
                const active = chosen.get(item.id);
                function update(next?: AssetChoice) {
                  const rest = selected.filter((a) => a.id !== item.id);
                  change(next ? [...rest, next] : rest);
                }
                return (
                  <div key={item.id} className="currentAsset">
                    <div>
                      <strong>{item.name}</strong>
                      <small>
                        {item.classification.replace(/ improvement$/, "")} ·{" "}
                        {item.origin}
                      </small>
                      <small>{item.absolute}</small>
                    </div>
                    <select
                      aria-label={"Share " + item.name}
                      value={
                        !active
                          ? "off"
                          : active.nameOnly
                            ? "name"
                            : active.lines
                              ? "lines"
                              : "text"
                      }
                      onChange={(e) => {
                        const mode = e.target.value;
                        update(
                          mode === "off"
                            ? undefined
                            : mode === "name"
                              ? { ...choice(item), nameOnly: true }
                              : mode === "lines"
                                ? { ...choice(item), lines: [1, 1] }
                                : choice(item),
                        );
                      }}
                    >
                      <option value="off">Omit</option>
                      <option value="name">Name only</option>
                      <option value="text">Include text</option>
                      <option value="lines">Select lines</option>
                    </select>
                    {active?.lines && (
                      <div className="row assetLines">
                        {(["First", "Last"] as const).map((label, i) => (
                          <label key={label}>
                            {label} line
                            <input
                              type="number"
                              min={1}
                              value={active.lines?.[i] || ""}
                              onChange={(e) => {
                                const lines: [number, number] = [
                                  ...active.lines!,
                                ];
                                lines[i] = Number(e.target.value);
                                update({ ...active, lines });
                              }}
                            />
                          </label>
                        ))}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </>
        )}
      </fieldset>
    </details>
  );
}
