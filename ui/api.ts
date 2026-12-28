export type Connection = {
  endpoint: string;
  model: string;
  secret: string;
  provider?: "codex";
};
export type CodexStatus = { ready: boolean; message: string };
export type LimitWindow = {
  bucket: string;
  remaining: number;
  minutes: number | null;
  reset: number | null;
};
export type CodexUsage = {
  reserve: number;
  project: Record<
    string,
    { requests: number; metered: number; tokens: number }
  >;
  account: {
    checked: number;
    windows: LimitWindow[];
    plan: string | null;
    credits: string | null;
    resets: number | null;
    lifetime: number | null;
    peak: number | null;
    days: Record<string, number>;
  } | null;
};
export type Schedule = {
  mode: "manual" | "notify" | "automatic";
  conversations: number;
  exchanges: number;
  compaction: boolean;
  idle: number;
  daily: number;
};
export type Config = {
  schedule: Schedule;
  project: string;
  worktrees: string[];
  source: string;
  previous_folder?: string;
  connection: Partial<Connection>;
};
export type Draft = Partial<Config> & {
  schedule: Schedule;
  defaults: Partial<Pick<Config, "source">>;
  history_hint: string;
  repository_parent: string;
  missing: string[];
};
export type Info = {
  schedule_scope?: string | null;
  schedule_status?: {
    pending: number;
    conversations: number;
    remaining: number;
    idle: number | null;
    paused: string | null;
    reason: string | null;
  } | null;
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
type ReviewTarget = { skills: string; scope: string; folder?: string };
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
  pattern?: string;
  classification: string;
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
  after?: string;
  lines?: [number, number];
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
export type WorkflowRole = {
  title: string;
  effect: string;
  when: string;
  boundary: string;
};
export type RouteEvidence = {
  routes:
    | {
        harness: string;
        conditions: string[];
        steps: {
          asset: string | null;
          name: string;
          confidence: "confirmed" | "inferred" | "unknown";
          line: number;
          target: boolean;
        }[];
      }[]
    | null;
  partialRoutes: boolean;
};
export type WorkflowReport = RouteEvidence & {
  signature: string;
  role: WorkflowRole | null;
  limited: boolean;
  warnings: string[];
  errors: string[];
  evaluations: {
    name: string;
    cases: {
      label: string;
      before: string | null;
      after: string;
      prompt: string | null;
      errors: string[];
    }[];
  }[];
  neighbors: number;
  subscription: boolean;
  enabled: boolean;
};
export type WorkflowResult = { risks: string[]; check: string };
export type Details = {
  workflow?: WorkflowReport | null;
  review: Review;
  errors: string[];
  evidence: Turn[];
  current?: Skill;
};
export type Assembly = {
  label: string;
  version: string;
  sections: {
    id: string;
    name: string;
    text: string;
    reason: string;
    version: string;
  }[];
  skipped: { name: string; reason: string }[];
};
export type Preview = {
  composition?: Assembly | null;
  assessment?: boolean;
  skillDraft?: boolean;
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
  action: "install" | "remove" | "consolidate";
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
  id: string;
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
  trigger_reason: string | null;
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
  items: (Pick<Turn, "ref" | "text" | "session" | "stamp"> & {
    reply: string;
  })[];
};
export type Fix = {
  id: string;
  action: string;
  created: string;
  path: string;
  hash: string;
  scope?: SkillScope;
  commit?: string;
  repository?: string;
  branch?: string;
  upstream?: string;
  pushed?: boolean;
  push_requested?: boolean;
  remote_id?: string | null;
  published?: boolean;
  commit_url?: string;
  auto_resolved?: string;
  reopened?: boolean;
  partial?: boolean;
  review?: string;
  external?: boolean;
  outcome: string;
  note: string;
  tested?: string;
  missing?: boolean;
  message?: string;
};
export type Pattern = {
  target: string | null;
  fix?: Fix;
  bucket:
    "inbox" | "verify" | "followup" | "resolved" | "dismissed" | "earlier";
  classification: string | null;
  reason: string;
  action: string | null;
  previous_action: string | null;
  registration_source: string | null;
  version: string;
  id: string;
  title: string;
  count: number;
  status: "new" | "dismissed" | "analysed" | "changed";
};
export type BenchmarkPreview = {
  token: string;
  endpoint: string;
  model: string;
  prompt: string;
  context: object;
  requests: number;
  cases: {
    id: string;
    request: string;
    reply: string;
    follow_up: string;
    expected: string | null;
  }[];
};
export type BenchmarkResult = {
  id: number;
  model: string;
  created: string;
  prompt: string;
  seconds: number;
  requests: number;
  inputs: number;
  outputs: number;
  metered: number;
  scores: {
    matched: number;
    predicted: number;
    expected: number;
    precision: number | null;
    recall: number;
    f1: number;
    classification: number;
    citations: number | null;
    duplicates: number | null;
    false_merges: number | null;
    matching: number;
    repeatability: number | null;
    stability: number;
    order: number | null;
    batch: number | null;
    split_recall: number;
    passed: string[];
  };
  details: { category: string; title: string; cases: string[] }[][];
};
export type ProjectMetrics = {
  benchmarks: BenchmarkResult[];
  quality: {
    ratings: Record<string, number>;
    manual_ratings: Record<string, number>;
    accepted: number;
    rejected: number;
    resolution_seconds: number | null;
    resolutions: number;
  };
  activity: { day: string; turns: number; requests: number }[];
  performance: {
    provider: string | null;
    completed: number;
    failures: number;
    limits: number;
    exchanges: number;
    median_seconds: number | null;
    p95_seconds: number | null;
    requests: number;
    counted: number;
    metered: number;
    inputs: number;
    outputs: number;
    peak_seconds: number;
    per_minute: number | null;
    pending_requests: number;
  };
  scanned: number;
  pending: number;
  candidates: number;
  discoveries: Partial<Record<Pattern["bucket"], number>>;
  standalone_pending: number;
  last_run: ScanRun | null;
  outcomes: Partial<
    Record<"worked" | "recurred" | "untested" | "inconclusive", number>
  >;
};
type Diagnosis = {
  classification?: string;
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
  target: string | null;
  new_asset: boolean;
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
export type Discussion = {
  token: string;
  prompt: string;
  messages: {
    question: string;
    reply: string;
    created: string;
    model: string;
  }[];
  context: {
    classification?: string;
    current_obo: {
      navigation: {
        home: string;
        terminal?: string;
        metrics?: string;
        more: string[];
      } | null;
    };
    verification_required?: boolean;
    inbox_step?: string;
    skill_draft?: string;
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
export type Harness = ReviewFile & {
  reason?: string;
  score?: number;
  uses: number;
};
export type HarnessLibraryData = { items: Harness[]; hints: string[] };
export type ReviewFile = {
  lines?: number;
  id: string;
  name: string;
  absolute: string;
  sha256?: string;
  missing?: boolean;
  line?: number;
  passage?: string;
  context?: string;
};
export type SkillScope = "project" | "shared" | "personal";
export type SkillDestinations = {
  recommended: SkillScope;
  reason: string;
  choices: {
    scope: SkillScope;
    library: string;
    folder: string;
    path: string;
    installed: boolean;
    tracked: boolean;
    merge: boolean;
    included: boolean;
    git: boolean;
  }[];
};
export type GitWorkspaceData = {
  repositories: (LibrarySource & {
    project?: boolean;
    ahead?: number;
    behind?: number;
    changes: {
      id: string;
      path: string;
      status: string;
      commit: string | null;
      draft?: string;
    }[];
  })[];
  drafts: { id: string; title: string; name: string; fix: Fix | null }[];
  skills: { id: string; name: string; draft: string | null }[];
  destinations: string[];
};
export type SkillCommit = {
  working?: boolean;
  commit: string | null;
  preferSsh?: boolean;
  original: string | null;
  sections: string[];
  diff: string;
  token: string;
  root: string;
  path: string;
  branch: string;
  url: string;
  sshUrl: string;
  branchToPush: string;
};
export type SkillInstall = { token: string; path: string };
export type Discovery = {
  can_draft: boolean;
  draft: {
    skill_draft: string;
    citations: string[];
    model: string;
    created: string;
  } | null;
  fixes: Fix[];
  installed_draft: string | null;
  destinations: SkillDestinations | null;
  files: ReviewFile[];
  instructions: Record<
    string,
    { line?: number; passage?: string; context?: string; description: string }
  >;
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
export type ScanProgress = {
  total?: number;
  phase: "checking" | "waiting" | "saving";
  completed: number;
};
export type AgentAsset = {
  role?: WorkflowRole;
  assessmentChoices?: Record<"classes" | "statuses", string[]>;
  duplicate?: string;
  consolidatable?: boolean;
  linked?: string;
  controls?: { role: string; reason: string; line: number; end: number }[];
  id: string;
  name: string;
  origin: string;
  absolute: string;
  purpose: string;
  classification: string;
  sha256: string;
  lines: [number, number] | null;
  symbol: string;
  includes: string[];
  workflows: string[];
  skill?: string;
  harness?: string;
};
export type ConfigurationDetail = RouteEvidence & {
  versions: {
    observed: string;
    source: string;
    version: string;
    workflows: string[];
  }[];
  available: { name: string; reference: string }[];
  variants: (Assembly & { rendered: string })[];
  sections: { id: string; text: string }[];
  source: string;
  writable: boolean;
  skillBody: string | null;
  undo: boolean;
  rendered: string | null;
};
export type SelectionResult = {
  training: number;
  tested: number;
  baseline: number;
  candidate: number;
  wins: number;
  losses: number;
  skipped: number;
  unseen: number;
  groups: string[];
};
type Results = {
  selection_experiment: SelectionResult;
  agent_configuration: { items: AgentAsset[]; warnings: string[] };
  configuration_detail: ConfigurationDetail;
  preview_configuration: {
    token: string;
    diff: string;
    workflow: WorkflowReport | null;
  };
  preview_workflow: Preview;
  analyse_workflow: WorkflowResult;
  save_configuration: void;
  attach_configuration: string;
  metrics: ProjectMetrics;
  preview_benchmark: BenchmarkPreview;
  run_benchmark: BenchmarkResult[];
  discoveries: Pattern[];
  verification_queue: {
    cards: Pattern[];
    reviews: (Entry & { matches: boolean })[];
    checked: string;
  };
  scan_batch: ScanBatch;
  preview_scan: Preview;
  analyse_scan: void;
  check_discovery: Info;
  resume_discovery: Info;
  scan_progress: ScanProgress | null;
  stop_scan: Results["scan_progress"];
  discovery: Discovery;
  copy_skill_draft: void;
  preview_skill_draft: Preview;
  generate_skill_draft: void;
  preview_skill_install: SkillInstall;
  install_skill_draft: void;
  git_workspace: GitWorkspaceData;
  preview_git_change: SkillCommit;
  preview_skill_commit: SkillCommit;
  revise_skill_merge: SkillCommit;
  commit_skill_draft: string;
  attach_file: string | null;
  detach_file: void;
  harness_library: HarnessLibraryData;
  harness_text: string;
  attach_harness: string;
  register_harness: string | null;
  save_harness: string;
  unregister_harness: void;
  discovery_citation: Omit<Discovery["examples"][number], "skills">;
  discussion: Discussion;
  preview_discussion: Record<string, unknown>;
  send_discussion: Discussion;
  clear_discussion: Discussion;
  dismiss_discovery: void;
  confirm_discovery: void;
  resolve_discovery: void;
  verify_discovery_fix: void;
  open_fix_commit: void;
  preview_discovery: Preview;
  analyse_discovery: Diagnosis | DiscoveryAssessment | null;
  deployments: Matrix;
  library_sources: LibrarySource[];
  register_library: string | null;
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
  apply_link: string | null;
  cancel_link: void;
  info: Info;
  settings: Draft;
  choose: Draft | null;
  codex_status: CodexStatus;
  codex_usage: CodexUsage;
  set_codex_reserve: number;
  codex_tab: void;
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
