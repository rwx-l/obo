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
  skills: string;
  source: string;
  scope: string;
  personal?: boolean;
  roots?: Record<string, string>;
  extra?: string[];
  connection: Partial<Connection>;
};
export type Draft = Partial<Config> & {
  defaults: Partial<Pick<Config, "skills" | "source" | "scope">>;
  history_hint: string;
  detected: Record<string, string>;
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
  guidance: { line: number; hash: string }[];
};
export type Catalog = {
  skills: Summary[];
  warnings: string[];
  context?: SessionContext | null;
};
export type Summary = Version & {
  tracked: boolean;
  missing?: boolean;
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
export type Skill = {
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
  target: Config;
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
  review: string;
};
export type Deployment = {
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
export type Library = {
  id: string;
  root: string;
  folder: string;
  count: number;
  unavailable?: boolean;
  partial?: boolean;
  head?: string;
  branch?: string;
  upstream?: string;
};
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
  projects: { path: string; personal: boolean; warnings: string[] }[];
  rows: Deployment[];
};
export type Pattern = {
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
export type Discovery = {
  id: string;
  version: string;
  diagnosis: Diagnosis | null;
  examples: {
    request: Turn;
    reply: Turn;
    correction: Turn;
    skills: (UsageEvent & { id: string; name: string; tracked: boolean })[];
  }[];
};
type Results = {
  discoveries: Pattern[];
  discovery: Discovery;
  dismiss_discovery: void;
  preview_discovery: Preview;
  analyse_discovery: Diagnosis;
  deployments: Matrix;
  library_folders: string[];
  register_library: string | null;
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
  remove_folder: Draft;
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
