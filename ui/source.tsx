import {
  ChevronRight,
  ExternalLink,
  Folder,
  FolderOpen,
  GitBranch,
  GitCommitHorizontal,
  Github,
  Gitlab,
  GitFork,
} from "lucide-react";
import { call, type LibrarySource, type SourceIdentity } from "./api";

const providers = {
  github: [Github, "GitHub"],
  gitlab: [Gitlab, "GitLab"],
  git: [GitFork, "Git"],
  directory: [Folder, "Local directory"],
} as const;

export function ProviderIcon({ source }: { source: SourceIdentity }) {
  const [Icon, name] = providers[source.provider];
  return (
    <Icon
      role="img"
      aria-label={name}
      className={"provider " + source.provider}
    />
  );
}

export function SourceName({ source }: { source: SourceIdentity }) {
  return (
    <b className="sourceName">
      <ProviderIcon source={source} />
      <span>{source.label}</span>
      {source.via && <span className="badge">via {source.via}</span>}
      {!source.url && (
        <span className="badge">
          {source.provider === "directory" ? "Local" : "Local Git"}
        </span>
      )}
    </b>
  );
}

export function SourceDetails({
  source,
  count,
}: {
  source: LibrarySource;
  count?: number;
}) {
  const hosted = source.provider === "github" || source.provider === "gitlab";
  return (
    <details className="sourceDetails">
      <summary title={source.folder}>
        <ChevronRight />
        <SourceName source={source} />
        {source.unavailable ? (
          <span className="caution">Unavailable</span>
        ) : (
          count !== undefined && (
            <small>
              {count} {count === 1 ? "skill" : "skills"}
            </small>
          )
        )}
      </summary>
      <div className="sourcePaths">
        {source.url && (
          <>
            <small>Remote</small>
            <code>{source.url}</code>
          </>
        )}
        {source.root !== source.folder && (
          <>
            <small>Checkout</small>
            <code>{source.root}</code>
          </>
        )}
        <small>Skill folder</small>
        <code>{source.folder}</code>
        {source.kind === "git" && !source.unavailable && (
          <div className="gitState">
            <span>
              <GitBranch />
              {source.branch || "Detached HEAD"}
            </span>
            <span title={source.head}>
              <GitCommitHorizontal />
              {source.head?.slice(0, 12) || "No commit"}
            </span>
            <span>{source.upstream || "No upstream"}</span>
          </div>
        )}
        {!source.unavailable && (
          <div className="sourceButtons">
            {hosted && (
              <button
                className="link"
                onClick={() => call("open_library", source.id, "repository")}
              >
                <ExternalLink />
                Open on {providers[source.provider][1]}
              </button>
            )}
            <button
              className="link"
              onClick={() => call("open_library", source.id, "folder")}
            >
              <FolderOpen />
              Open folder
            </button>
          </div>
        )}
      </div>
    </details>
  );
}
