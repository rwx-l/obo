import { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  FolderGit2,
  GitBranch,
  Link2,
  Unlink,
  Search,
  TriangleAlert,
} from "lucide-react";
import {
  call,
  short,
  type Deployment,
  type Matrix,
  type Library,
  type Placement,
  type ProjectLink,
} from "./api";
import { Dialog, Fold } from "./common";
import { Libraries } from "./libraries";
import { SourceName, ProviderIcon } from "./source";

function conflict(row: Deployment) {
  return Object.values(row.cells).some((c) => c.conflict);
}

function scope(cell: Placement) {
  return cell.scopes.join(" + ");
}

function owner(row: Deployment) {
  return row.repository ? short(row.repository) : "Local directory";
}

type Props = {
  project: string;
  origin: string;
  locate: (path: string) => void;
  browse: (id: string, sha: string) => void;
  related: (name: string, id: string, sha: string, registered: boolean) => void;
  settings: () => void;
  reload: (path: string) => void;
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
  return (
    <Coverage
      {...props}
      {...data}
      refresh={async () => set(await call("deployments"))}
    />
  );
}

function Coverage({
  project,
  origin,
  locate,
  projects,
  libraries,
  refresh,
  rows,
  links,
  reload,
  browse,
  related,
  settings,
}: Props & Matrix & { refresh: () => Promise<void> }) {
  const [managing, manage] = useState(false);
  const [plan, preview] = useState<ProjectLink & { token: string }>();
  const [saving, lock] = useState(false);
  async function check(link: ProjectLink) {
    preview(
      await call("preview_link", link.key, link.action, link.sha256 || ""),
    );
  }
  async function cancel() {
    await call("cancel_link");
    preview(undefined);
  }
  async function confirm() {
    if (!plan || saving) return;
    lock(true);
    try {
      await call("apply_link", plan.token);
      reload(plan.source + "/SKILL.md");
    } finally {
      lock(false);
      preview(undefined);
    }
  }
  const [query, filter] = useState("");
  const [group, pick] = useState(
    libraries.some((lib) => lib.id === origin) ? origin : "All skills",
  );
  const groups: Record<string, (r: Deployment) => boolean> = {
    "All skills": () => true,
    Registered: (r) => !!r.library,
    "Multiple projects": (r) => r.coverage > 1,
    "Different versions": (r) => r.versions > 1,
    "Name conflicts": conflict,
    "Local changes": (r) =>
      r.change === "Modified" || r.change === "Outside HEAD",
    "No installation": (r) => !r.coverage,
  };
  const matches = groups[group] || ((r: Deployment) => r.library === group);
  const sources = new Map(libraries.map((lib) => [lib.id, lib]));
  const sourceFor = (r: Deployment) => sources.get(r.library || "");
  const visible = rows.filter(
    (r) =>
      matches(r) &&
      [
        r.name,
        r.absolute,
        r.repository,
        sourceFor(r)?.label,
        sourceFor(r)?.via,
        ...Object.values(r.cells).flatMap((c) => c.aliases),
      ]
        .join(" ")
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
  );
  const row = visible.find((r) => r.absolute === origin) || visible[0];
  const link = links.find((l) => l.key === row?.key);
  const missing = links.filter(
    (l) => l.action === "remove" && !rows.some((r) => r.key === l.key),
  );
  const unavailable =
    origin && !sources.has(origin) && !rows.some((r) => r.absolute === origin);
  const partial = projects.filter((p) => p.warnings.length);
  const label = (path: string) =>
    projects.filter((p) => short(p.path) === short(path)).length > 1
      ? path
      : short(path) || path;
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
            {libraries.map((lib) => (
              <option key={lib.id} value={lib.id}>
                {lib.label}
                {libraries.some(
                  (other) => other.id !== lib.id && other.label === lib.label,
                )
                  ? " · " + lib.root
                  : ""}{" "}
                ({lib.count})
              </option>
            ))}
          </select>
          <button
            onClick={() => manage(true)}
            aria-label="Skill sources"
            className={
              libraries.some((l) => l.unavailable || l.partial) ? "caution" : ""
            }
          >
            <FolderGit2 />
            Skill sources · {libraries.length}
          </button>
        </div>
      </header>
      {managing && (
        <Libraries
          libraries={libraries}
          settings={() => {
            manage(false);
            settings();
          }}
          close={() => manage(false)}
          refresh={async () => {
            await refresh();
            pick("All skills");
            filter("");
            locate("");
          }}
          show={(id) => {
            manage(false);
            pick(id);
            filter("");
            locate("");
          }}
        />
      )}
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
      {missing.length > 0 && (
        <div className="scanWarnings">
          <Fold
            title={"Managed links with unavailable sources · " + missing.length}
          >
            {missing.map((link) => (
              <div key={link.destination} className="row">
                <code>{link.destination}</code>
                <button onClick={() => check(link)}>
                  Remove project link…
                </button>
              </div>
            ))}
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
            <Grid
              sourceFor={sourceFor}
              visible={visible}
              row={row}
              project={project}
              columns={columns}
              label={label}
              locate={locate}
            />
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
                  Register skill sources
                </button>
              )}
            </div>
          )}
        </div>
        {row && (
          <Impact
            key={row.key}
            source={sourceFor(row)}
            row={row}
            columns={columns}
            project={project}
            label={label}
            browse={browse}
            related={related}
            manage={() => manage(true)}
            link={link}
            check={check}
          />
        )}
      </div>
      <footer>
        Only project and worktree installations are counted. A scan cannot
        confirm use in a conversation.
      </footer>
      {plan && (
        <Dialog
          title={
            plan.action === "install"
              ? "Link skill to " + short(project) + "?"
              : "Remove this project link?"
          }
          close={saving ? undefined : cancel}
        >
          <div className="scroll pad">
            <p>
              {plan.action === "install"
                ? "This creates a local directory link. The project will see changes to the entire skill folder, including scripts. Review the source before linking."
                : "This removes only the link Obo created. The source folder and any other installations stay in place."}
            </p>
            <b>Skill folder</b>
            <code>{plan.source}</code>
            {plan.sha256 && <code>SKILL.md SHA-256 · {plan.sha256}</code>}
            <h3>Project link</h3>
            <code>{plan.destination}</code>
            {plan.action === "install" && (
              <p className="notice">
                The link contains an absolute path. Keep it out of commits. Obo
                leaves Git settings and the index unchanged.
              </p>
            )}
          </div>
          <footer>
            <button disabled={saving} onClick={cancel}>
              Cancel
            </button>
            <button
              disabled={saving}
              className={plan.action === "install" ? "primary" : "danger"}
              onClick={confirm}
            >
              {plan.action === "install" ? "Create link" : "Remove link"}
            </button>
          </footer>
        </Dialog>
      )}
    </main>
  );
}

type ImpactProps = Pick<Props, "project" | "browse" | "related"> & {
  source?: Library;
  manage: () => void;
  row: Deployment;
  columns: Matrix["projects"];
  label: (path: string) => string;
  link?: ProjectLink;
  check: (link: ProjectLink) => void;
};

function Impact({
  source,
  row,
  columns,
  project,
  label,
  browse,
  related,
  manage,
  link,
  check,
}: ImpactProps) {
  const current = row.cells[project];
  const sourceId = row.review || current?.id;
  return (
    <section className="scroll deploymentDetail">
      <div className="eyebrow">
        {source ? "Registered skill" : "Project impact"}
      </div>
      <h2>{row.name}</h2>
      <p>
        {row.coverage
          ? "This file is installed in " +
            row.coverage +
            " of " +
            columns.length +
            (columns.length === 1 ? " saved project." : " saved projects.")
          : "No installation found in the scanned folders."}
      </p>
      {row.unstable && (
        <p className="notice">
          The source changed during this scan. Refresh to check it again.
        </p>
      )}
      {conflict(row) && (
        <p className="notice">
          Another file has this name in the same project. Check its location
          before editing.
        </p>
      )}
      {row.versions > 1 && (
        <p className="caution">
          {row.versions} different versions share this name. Separate copies
          change independently.
        </p>
      )}
      {source ? (
        <SourceName source={source} />
      ) : (
        <b>
          <FolderGit2 />
          {owner(row)}
        </b>
      )}
      {row.change && <small>{row.change}</small>}
      <Fold title="Source and version">
        <code>{row.absolute}</code>
        {source?.url && <code>Remote · {source.url}</code>}
        {source?.branch && (
          <small>
            <GitBranch /> {source.branch}
          </small>
        )}
        {row.repository && <code>Repository · {row.repository}</code>}
        {row.commit && <code>HEAD · {row.commit}</code>}
        <code>File SHA-256 · {row.sha256}</code>
      </Fold>
      {row.library && !row.unstable && <ReadSkill key={row.sha256} row={row} />}
      {link && (
        <button className="manageLink" onClick={() => check(link)}>
          {link.action === "install" ? (
            <>
              <Link2 />
              Link to project…
            </>
          ) : (
            <>
              <Unlink />
              Remove project link…
            </>
          )}
        </button>
      )}
      {sourceId && !row.unstable && (
        <div className="deploymentActions">
          {row.review && (
            <button
              className="primary"
              onClick={() => browse(sourceId, row.sha256)}
            >
              Open in Skills <ArrowRight />
            </button>
          )}
          <button
            onClick={() =>
              related(row.name, sourceId, row.sha256, !!row.review)
            }
          >
            <Search />
            Find related turns
          </button>
        </div>
      )}
      {!row.library && (
        <div className="deploymentActions">
          <small>
            Register the source in Settings to review or deploy this skill.
          </small>
          <button onClick={manage}>Manage skill sources</button>
        </div>
      )}
      {!current && !link && row.library && (
        <small>
          No link is available in this project. Check the skill name and
          existing installations.
        </small>
      )}
      {Object.keys(row.cells).length > 0 && <h3>Locations</h3>}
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
  );
}

function ReadSkill({ row }: { row: Deployment }) {
  const [text, set] = useState("");
  return (
    <div className="libraryPreview">
      <button
        className="link"
        onClick={async () =>
          set(text ? "" : await call("library_text", row.key, row.sha256))
        }
      >
        {text ? "Hide instructions" : "Read instructions"}
      </button>
      {text && <pre>{text}</pre>}
    </div>
  );
}

function GridSource({ row, source }: { row: Deployment; source?: Library }) {
  return source ? (
    <>
      <ProviderIcon source={source} /> {source.label}
    </>
  ) : (
    owner(row)
  );
}

type GridProps = Pick<ImpactProps, "row" | "project" | "columns" | "label"> & {
  locate: Props["locate"];
  visible: Deployment[];
  sourceFor: (row: Deployment) => Library | undefined;
};
function Grid({
  sourceFor,
  visible,
  row,
  project,
  columns,
  label,
  locate,
}: GridProps) {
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
                  <GridSource row={r} source={sourceFor(r)} /> ·{" "}
                  {r.sha256.slice(0, 8)}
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
