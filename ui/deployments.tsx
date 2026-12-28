import { useEffect, useRef, useState } from "react";
import { TriangleAlert } from "lucide-react";
import {
  call,
  short,
  type Deployment,
  type Matrix,
  type Placement,
} from "./api";

function conflict(row: Deployment) {
  return Object.values(row.cells).some((c) => c.conflict);
}

function scope(cell: Placement) {
  return cell.scopes.join(" + ");
}

type Props = {
  project: string;
  origin: string;
  locate: (path: string) => void;
  related: (name: string, id: string) => void;
};
export function Deployments({ project, origin, locate, related }: Props) {
  const [data, set] = useState<Matrix>();
  const [error, warn] = useState("");
  const [query, filter] = useState("");
  useEffect(() => {
    call("deployments").then(set, (e) => warn(e.message));
  }, []);
  if (!data)
    return (
      <main className="empty">{error || "Checking local project skills…"}</main>
    );
  const { projects, rows } = data;
  const visible = rows.filter((r) =>
    (r.name + " " + r.absolute)
      .toLowerCase()
      .includes(query.trim().toLowerCase()),
  );
  const row = visible.find((r) => r.absolute === origin) ?? visible[0];
  const columns = [...projects].sort(
    (a, b) => Number(b.path === project) - Number(a.path === project),
  );
  const label = (path: string) =>
    projects.filter((p) => short(p.path) === short(path)).length > 1
      ? path
      : short(path) || path;
  return (
    <main className="deployments">
      <header>
        <div>
          <h2>Skill deployments</h2>
          <small>
            Read-only inventory of project skills across {projects.length} saved
            projects
          </small>
        </div>
        <input
          type="search"
          aria-label="Filter deployments"
          placeholder="Find a skill or path"
          value={query}
          onChange={(e) => filter(e.target.value)}
        />
      </header>
      {projects.some((p) => p.warnings.length > 0) && (
        <div className="scanWarnings">
          <details>
            <summary>Some folders could not be scanned</summary>
            {projects.flatMap((p) =>
              p.warnings.map((path) => <code key={p.path + path}>{path}</code>),
            )}
          </details>
        </div>
      )}
      <div className="coverage">
        {row ? (
          <>
            <div className="scroll">
              <Grid {...{ visible, row, project, columns, label, locate }} />
            </div>
            <aside className="deploymentDetail scroll">
              <h2>{row.name}</h2>
              <code>{row.absolute}</code>
              {row.versions > 1 && <p>Different copies share this name.</p>}
              {conflict(row) && <p>Multiple copies in one project.</p>}
              <p>{row.coverage} projects</p>
              {row.cells[project] && (
                <button
                  onClick={() => related(row.name, row.cells[project].id)}
                >
                  Find related turns
                </button>
              )}
            </aside>
          </>
        ) : (
          <div className="empty">
            {query ? "No matching skills" : "No project skills found"}
          </div>
        )}
      </div>
    </main>
  );
}
type GridProps = Pick<Props, "project" | "locate"> & {
  visible: Deployment[];
  row: Deployment;
  columns: Matrix["projects"];
  label: (path: string) => string;
};
function Grid({ visible, row, project, columns, label, locate }: GridProps) {
  const active = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    active.current?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [row?.key]);

  return (
    <table aria-label="Skill installations">
      <thead>
        <tr>
          <th scope="col">Skill / source</th>
          {columns.map((p) => (
            <th key={p.path} scope="col" title={p.path}>
              <span className={p.path === project ? "here" : ""}>
                {label(p.path)}
              </span>
              {!!p.warnings.length && <small>Partial scan</small>}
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
                  {r.absolute.split("/").slice(-3).join("/")} ·{" "}
                  {r.sha256.slice(0, 8)}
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
                              (c.scopes.includes("Project") ? "direct" : "")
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
  );
}
