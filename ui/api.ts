export type Connection = {
  endpoint: string;
  model: string;
  secret: string;
  provider?: "codex";
};
export type CodexStatus = { ready: boolean; message: string };
export type Config = {
  project: string;
  worktrees: string[];
  source: string;
  previous_folder?: string;
  connection: Partial<Connection>;
};
export type Draft = Partial<Config> & {
  defaults: Partial<Pick<Config, "source">>;
  history_hint: string;
  repository_parent: string;
  missing: string[];
};
export type Info = {
  config: Partial<Config>;
  profiles: string[];
  needs_setup?: boolean;
  report?: {
    available: boolean;
    count: number;
    sessions: number;
    notes: Record<string, number>;
    samples: string[];
  };
};
export type Filters = {
  q: string;
  literal: boolean;
  role: string;
  session: string;
  after: string;
  before: string;
  offset: number;
  related?: { id: string; name: string; focus?: string };
};
export type Turn = {
  excerpt?: string;
  signal?: UsageEvent;
  ref: string;
  text: string;
  role: string;
  stamp: string;
  path: string;
  line: number;
  session: string;
  native: string;
};
export type Matches = {
  items: Turn[];
  more: boolean;
  cancelled: boolean;
  skipped: number;
};
export type SourceEvent = {
  event: string;
  line: number;
  path: string;
  hash?: string;
};
type Version = {
  sha256?: string;
  repository?: string;
  commit?: string;
  aliases: string[];
  scopes: string[];
};
export type SessionContext = {
  commit: string;
  excerpt: string;
  ref: string;
  stamp: string;
  session: string;
  line: number;
  path: string;
  cli: string;
  model: string;
  cwd: string;
  observed: string;
  partial: boolean;
  external: boolean;
  guidance: { line: number; hash: string }[];
};
export type Catalog = {
  skills: Summary[];
  warnings: string[];
  context?: SessionContext | null;
};
export type Summary = Version & {
  registered: boolean;
  missing?: boolean;
  external?: boolean;
  kind: string;
  absolute: string;
  duplicate: boolean;
  previous?: Version;
  new?: boolean;
  events?: SourceEvent[];
  assessment: string;
  id: string;
  name: string;
  path: string;
  description: string;
  matched: string[];
  passage: string;
};
type UsageEvent = { event: string; line: number; via_alias?: boolean };
export type Usage = "Unknown" | UsageEvent[];
type ReviewTarget = { skills: string; scope: string };
export type Skill = {
  target: ReviewTarget;
  usage?: Record<string, Usage>;
  sha256: string;
  id: string;
  name: string;
  path: string;
  description: string;
  text: string;
  dirty: boolean;
  staged: boolean;
  revision: string;
  local: string;
};
export type Entry = {
  id: string;
  name: string;
  skill: string;
  created: string;
  status: string;
  intent: string;
  outcome: string;
};
type Proposal = {
  decision: string;
  reason: string;
  instruction: string;
  uncertainty: string;
  task: string;
  expected: string;
  preserve: string;
  replacement?: string;
};
export type Review = Entry & {
  target: ReviewTarget;
  before: string;
  path: string;
  diff?: string;
  reverse?: string;
  external?: string;
  proposal?: Proposal;
  contrary: string[];
  model?: string;
  prompt?: string;
  reason?: string;
  note?: string;
  follow_ref?: string;
  usage?: Record<string, Usage>;
};
export type Details = {
  review: Review;
  errors: string[];
  evidence: Turn[];
  current?: Skill;
};
export type Preview = {
  assessment?: boolean;
  additional?: string[];
  selection?: ScanBatch;
  endpoint: string;
  token: string;
  allowed: boolean;
  data: {
    model: string;
    messages: { content: string }[];
    max_completion_tokens?: number;
  };
};
export type Placement = {
  id: string;
  scopes: string[];
  aliases: string[];
  installed: boolean;
  conflict: boolean;
};
export type Deployment = {
  review: string | null;
  library: string | null;
  key: string;
  name: string;
  absolute: string;
  sha256: string;
  repository: string | null;
  commit: string | null;
  change?: string;
  coverage: number;
  versions: number;
  unstable?: boolean;
  cells: Record<string, Placement>;
};
export type ProjectLink = {
  key: string;
  action: "install" | "remove";
  source: string;
  destination: string;
  sha256?: string;
};
export type SourceIdentity = {
  label: string;
  provider: "github" | "gitlab" | "git" | "directory";
  via?: string | null;
  url?: string;
};
export type LibrarySource = SourceIdentity & {
  kind: "directory" | "git";
  id: string;
  root: string;
  folder: string;
  unavailable?: boolean;
  partial?: boolean;
  head?: string;
  branch?: string;
  upstream?: string;
};
export type Library = LibrarySource & { count: number };
export type Update = {
  head: string;
  target: string;
  branch: string;
  upstream: string;
  ahead: number;
  behind: number;
  partial?: boolean;
  token?: string;
  reason?: string;
  files?: { path: string; status: string }[];
  affected?: { name: string; path: string; projects: string[] }[];
};
export type Matrix = {
  libraries: Library[];
  links: ProjectLink[];
  projects: { path: string; warnings: string[] }[];
  rows: Deployment[];
};
export type ScanRun = {
  started: string;
  provider: string;
  size: number;
  completed: number;
  state: "complete" | "failed" | "interrupted" | "running" | "stopped";
  duration: number | null;
  patterns: number | null;
  error: string | null;
};
export type ScanBatch = {
  refs: string[];
  runs: ScanRun[];
  candidates: number;
  scanned: number;
  pending: number;
  size: number;
  items: Pick<Turn, "ref" | "text" | "session" | "stamp">[];
};
export type Pattern = {
  bucket: "inbox" | "verify" | "resolved" | "dismissed";
  reason: string;
  version: string;
  id: string;
  title: string;
  count: number;
  status: "new" | "dismissed" | "analysed" | "changed";
};
type Diagnosis = {
  model: string;
  created: string;
  version: string;
  finding: string;
  explanation: string;
  uncertainty: string;
  next_step: string;
  citations: string[];
};
export type DiscoveryAssessment = {
  classification: string;
  status: string;
  observation: string;
  recommendation: string;
  reasoning: string;
  exceptions: string;
  next_step: string;
  model: string;
  version: string;
  created: string;
  citations: string[];
  matched: boolean;
};
type Registration = { name: string; available: boolean };
export type Discussion = {
  sources: Registration[];
  token: string;
  prompt: string;
  messages: {
    question: string;
    reply: string;
    created: string;
    model: string;
  }[];
  context: {
    current_obo: { registration: string };
    assessment?: {
      recommendation: string;
      reasoning: string;
      exceptions: string;
      next_step: string;
    };
    diagnosis?: { finding: string; explanation: string; next_step: string };
    examples: {
      id: string;
      request: string;
      reply: string;
      feedback: string;
    }[];
    previous: { question: string; reply: string }[];
  };
};
export type Discovery = {
  instructions: Record<
    string,
    { line?: number; passage?: string; context?: string; description: string }
  >;
  sources: Registration[];
  registration: string;
  assessment: DiscoveryAssessment | null;
  id: string;
  version: string;
  diagnosis: Diagnosis | null;
  examples: {
    request: Turn;
    reply: Turn;
    correction: Turn;
    skills: (UsageEvent & {
      id: string;
      name: string;
      registered: boolean;
      absolute?: string;
    })[];
  }[];
};
export type ClonePreview = SourceIdentity & {
  token: string;
  destination: string;
};
type Results = {
  discoveries: Pattern[];
  scan_batch: ScanBatch;
  preview_scan: Preview;
  analyse_scan: void;
  scan_progress: {
    phase: "checking" | "waiting" | "saving";
    completed: number;
  } | null;
  stop_scan: Results["scan_progress"];
  discovery: Discovery;
  discovery_citation: Omit<Discovery["examples"][number], "skills">;
  discussion: Discussion;
  preview_discussion: Record<string, unknown>;
  send_discussion: Discussion;
  clear_discussion: Discussion;
  dismiss_discovery: void;
  resolve_discovery: void;
  preview_discovery: Preview;
  analyse_discovery: Diagnosis | DiscoveryAssessment;
  deployments: Matrix;
  library_sources: LibrarySource[];
  open_library: void;
  register_directories: string[] | null;
  preview_clone: ClonePreview;
  preview_clone_at: ClonePreview | null;
  cancel_clone: void;
  apply_clone: string;
  unregister_library: void;
  check_update: Update;
  cancel_update: void;
  apply_update: void;
  library_text: string;
  preview_link: ProjectLink & { token: string };
  apply_link: void;
  cancel_link: void;
  info: Info;
  settings: Draft;
  choose: Draft | null;
  codex_status: CodexStatus;
  configure: Info;
  switch: Info | { draft: Draft };
  refresh: Info;
  search: Matches;
  context: Turn[];
  evidence: Turn[];
  catalog: Catalog;
  read_source: { text: string; sha256: string };
  assess: void;
  register_observed: string | null;
  restore_folder: Draft;
  skill: Skill;
  preview: Preview | { saved: string };
  discard: void;
  analyse: string;
  reviews: Entry[];
  inspect: Details;
  decide: void;
  change: void;
  follow: void;
  delete: void;
  cancel: void;
  progress: { scanned: number };
};
declare global {
  interface Window {
    pywebview: {
      api: {
        invoke: (
          action: string,
          args: unknown[],
        ) => Promise<{ value: unknown; error?: string }>;
      };
    };
  }
}
export async function call<A extends keyof Results>(
  action: A,
  ...args: unknown[]
): Promise<Results[A]> {
  const result = await window.pywebview.api.invoke(action, args);
  if (result.error) throw Error(result.error);
  return result.value as Results[A];
}
export const defaults: Filters = {
  q: "",
  role: "",
  session: "",
  before: "",
  after: "",
  literal: false,
  offset: 0,
};
export function label(value: string) {
  return value.replaceAll("_", " ");
}
export const short = (path: string) => path.split("/").pop();
