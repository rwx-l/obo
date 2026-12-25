import { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  FolderGit2,
  GitBranch,
  Search,
  TriangleAlert,
} from "lucide-react";
import {
  call,
  short,
  type Deployment,
  type Matrix,
  type Placement,
} from "./api";
import { Fold } from "./common";

function conflict(row: Deployment) {
  return Object.values(row.cells).some((c) => c.conflict);
}

function scope(cell: Placement) {
  const installs = cell.scopes.filter(
    (s) => !["Review folder", "Additional", "Plugin cache"].includes(s),
  );
  if (installs.length)
    return installs.map((s) => (s === "User" ? "Personal" : s)).join(" + ");
  return cell.scopes.includes("Plugin cache") ? "Cache" : "Library";
}

function owner(row: Deployment) {
  return row.repository ? short(row.repository) : "No Git source";
}

type Props = {
  project: string;
  origin: string;
  locate: (path: string) => void;
  browse: (id: string, sha: string) => void;
  related: (q: string, id: string, sha: string) => void;
  settings: () => void;
};

export function Deployments(props: Props) {
  const [data, set] = useState<Matrix>();
  const [error, warn] = useState("");
  useEffect(() => {
    let active = true;
    call("deployments").then(
      (result) => {
        if (active) set(result);
      },
      (e) => {
        if (active) warn(e.message);
      },
    );
    return () => {
      active = false;
    };
  }, []);
  if (!data)
    return <main className="empty">{error || "Checking saved projects…"}</main>;
  return <Coverage {...props} {...data} />;
}

function Coverage({
  project,
  origin,
  locate,
  projects,
  rows,
  browse,
  related,
  settings,
}: Props & Matrix) {
  const [query, filter] = useState("");
  const [group, pick] = useState("All skills");
  const active = useRef<HTMLButtonElement>(null);
  const groups: Record<string, (r: Deployment) => boolean> = {
    "All skills": () => true,
    "Multiple projects": (r) => r.coverage > 1,
    "Different versions": (r) => r.versions > 1,
    "Name conflicts": conflict,
    "Local changes": (r) =>
      r.change === "Modified" || r.change === "Outside HEAD",
    "No installation": (r) => !r.coverage,
  };
  const visible = rows.filter(
    (r) =>
      groups[group](r) &&
      [
        r.name,
        r.absolute,
        r.repository,
        ...Object.values(r.cells).flatMap((c) => c.aliases),
      ]
        .join(" ")
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
  );
  const row = visible.find((r) => r.absolute === origin) || visible[0];
  useEffect(() => {
    active.current?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [row?.key]);
  const current = row?.cells[project];
  const unavailable = origin && !rows.some((r) => r.absolute === origin);
  const partial = projects.filter((p) => p.warnings.length);
  const label = (path: string) =>
    projects.filter((p) => short(p.path) === short(path)).length > 1
      ? path
      : short(path);
  const columns = [...projects].sort(
    (a, b) => Number(b.path === project) - Number(a.path === project),
  );
  return (
    <main className="deployments">
      <header>
        <div>
          <h2>Skill deployments</h2>
          <small>
            {visible.length} of {rows.length} source files across{" "}
            {projects.length} saved{" "}
            {projects.length === 1 ? "project" : "projects"}
          </small>
        </div>
        <div className="actions">
          <input
            type="search"
            aria-label="Filter deployments"
            placeholder="Find a skill or path"
            value={query}
            onChange={(e) => filter(e.target.value)}
          />
          <select
            aria-label="Deployment group"
            value={group}
            onChange={(e) => pick(e.target.value)}
          >
            {Object.entries(groups).map(([name, test]) => (
              <option key={name} value={name}>
                {name} ({rows.filter(test).length})
              </option>
            ))}
          </select>
        </div>
      </header>
      {!!partial.length && (
        <div className="scanWarnings">
          <Fold
            title={
              "Incomplete scan · " +
              partial.length +
              (partial.length === 1 ? " project" : " projects")
            }
          >
            {partial.map((p) => (
              <div key={p.path}>
                <b>{p.path}</b>
                {p.warnings.map((path) => (
                  <code key={path}>{path}</code>
                ))}
              </div>
            ))}
            Unavailable or unapproved paths were skipped.
          </Fold>
        </div>
      )}
      {unavailable && (
        <div className="notice">
          The previously selected source is no longer in this scan.
        </div>
      )}
      <div className="coverage">
        <div className="scroll">
          {row ? (
            <table aria-label="Skill installations">
              <thead>
                <tr>
                  <th scope="col">Skill / source</th>
                  {columns.map((p) => (
                    <th key={p.path} scope="col" title={p.path}>
                      <span className={p.path === project ? "here" : ""}>
                        {label(p.path)}
                      </span>
                      <small>
                        {p.warnings.length
                          ? "Partial scan"
                          : p.personal
                            ? "Personal included"
                            : "Personal off"}
                      </small>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {visible.map((r) => (
                  <tr
                    key={r.key}
                    className={r === row ? "selected" : ""}
                    onClick={() => locate(r.absolute)}
                  >
                    <th scope="row">
                      <button
                        ref={r === row ? active : undefined}
                        aria-pressed={r === row}
                        onClick={(e) => {
                          e.stopPropagation();
                          locate(r.absolute);
                        }}
                        title={r.absolute}
                      >
                        <b>
                          {r.name}
                          {(r.versions > 1 || conflict(r) || r.unstable) && (
                            <TriangleAlert className="caution" />
                          )}
                        </b>
                        <small>
                          {owner(r)} · {r.sha256.slice(0, 8)}
                          {r.change === "Modified" && " · Modified"}
                        </small>
                      </button>
                    </th>
                    {columns.map((p) => {
                      const c = r.cells[p.path];
                      return (
                        <td
                          key={p.path}
                          title={
                            c
                              ? [...c.scopes, ...c.aliases].join("\n")
                              : p.warnings.length
                                ? "Incomplete scan"
                                : "Not found in scanned folders"
                          }
                        >
                          {c ? (
                            <>
                              <span
                                className={
                                  c.installed
                                    ? "placement " +
                                      (c.scopes.includes("Project")
                                        ? "direct"
                                        : "")
                                    : "muted"
                                }
                              >
                                {scope(c)}
                              </span>
                              {c.conflict && (
                                <small className="caution">Same name</small>
                              )}
                            </>
                          ) : p.warnings.length ? (
                            "?"
                          ) : (
                            "—"
                          )}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <div className="empty pad">
              <Search />
              <h2>
                {rows.length ? "No matching skills" : "No skill files found"}
              </h2>
              {rows.length ? (
                <button
                  className="link"
                  onClick={() => {
                    filter("");
                    pick("All skills");
                  }}
                >
                  Clear filters
                </button>
              ) : (
                <button className="link" onClick={settings}>
                  Choose skill folders
                </button>
              )}
            </div>
          )}
        </div>
        {row && (
          <section className="scroll deploymentDetail" key={row.key}>
            <div className="eyebrow">Project impact</div>
            <h2>{row.name}</h2>
            <p>
              {row.coverage
                ? "This file is installed in " +
                  row.coverage +
                  " of " +
                  projects.length +
                  " saved projects."
                : "No installation found in the scanned folders."}
            </p>
            {row.unstable && (
              <p className="notice">
                The source changed during this scan. Refresh to check it again.
              </p>
            )}
            {conflict(row) && (
              <p className="notice">
                Another file has this name in the same project. Check its
                location before editing.
              </p>
            )}
            {row.versions > 1 && (
              <p className="caution">
                {row.versions} different versions share this name. Separate
                copies change independently.
              </p>
            )}
            <b>
              <FolderGit2 />
              {owner(row)}
            </b>
            <code>{row.absolute}</code>
            {row.repository && (
              <small>
                <GitBranch /> {row.commit?.slice(0, 10) || "Unknown HEAD"} ·{" "}
                {row.change || "Change unknown"}
              </small>
            )}
            <Fold title="Source and version">
              {row.repository && <code>Repository · {row.repository}</code>}
              {row.commit && <code>HEAD · {row.commit}</code>}
              <code>File SHA-256 · {row.sha256}</code>
            </Fold>
            {current && !row.unstable && (
              <div className="deploymentActions">
                {current.review && (
                  <button
                    className="primary"
                    onClick={() => browse(current.id, row.sha256)}
                  >
                    Open in Skills <ArrowRight />
                  </button>
                )}
                <button
                  onClick={() =>
                    related(
                      row.name,
                      current.review ? current.id : "",
                      row.sha256,
                    )
                  }
                >
                  <Search />
                  Find related turns
                </button>
                <small>
                  {label(project)} ·{" "}
                  {current.review === "shared"
                    ? "Diagnosis only"
                    : current.review
                      ? "Project review"
                      : "Read only"}
                </small>
              </div>
            )}
            <h3>Locations</h3>
            {columns.map((p) => {
              const c = row.cells[p.path];
              return (
                c && (
                  <div key={p.path} className="where">
                    <b title={p.path}>{label(p.path)}</b>
                    <small>{c.scopes.join(" · ")}</small>
                    {c.aliases.map((a) => (
                      <code key={a}>{a}</code>
                    ))}
                  </div>
                )
              );
            })}
          </section>
        )}
      </div>
      <footer>
        Personal skills are inherited. Library and cache entries alone do not
        count as installations. A scan cannot confirm use in a conversation.
      </footer>
    </main>
  );
}
