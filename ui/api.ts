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
  evaluate?: boolean;
  audit?: boolean;
  recheck_empty?: boolean;
  practice?: boolean;
  experiments?: "off" | "compare" | "adopt";
  review?: "off" | "propose" | "resolve";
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
  connection: Partial<Connection>;
  // An optional second model for the practice case blind check.
  check?: Partial<Connection>;
};
export type Draft = Partial<Config> & {
  schedule: Schedule;
  defaults: Partial<Pick<Config, "source">>;
  history_hint: string;
  skill_folder: string;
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
  managed: boolean;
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
  diagram?: boolean;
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
  hasDiagram?: boolean;
  diagramOnly?: boolean;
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
  harnessDraft?: boolean;
  diagram?: boolean;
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
  key: string;
  name: string;
  absolute: string;
  sha256: string;
  coverage: number;
  versions: number;
  unstable?: boolean;
  cells: Record<string, Placement>;
};
export type Matrix = {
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
  previous_limit: number;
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
  auto_resolved?: string;
  judgment?: string;
  quote?: string;
  model?: string;
  reopened?: boolean;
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
  harness?: HarnessSnapshot;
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
  details: { category: string | null; title: string; cases: string[] }[][];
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
        evolution?: string;
        terminal?: string;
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
  hasDiagram?: boolean;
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
export type SkillInstall = { token: string; path: string };
export type Discovery = {
  finding: { observation: string; expected_behavior: string | null } | null;
  assessment_limits: [number, number];
  diagnosis_limits: [number, number];
  can_draft: boolean;
  draft: {
    skill_draft: string;
    citations: string[];
    model: string;
    created: string;
  } | null;
  fixes: Fix[];
  installed_draft: string | null;
  skill_path: string | null;
  files: ReviewFile[];
  instructions: Record<
    string,
    { line?: number; passage?: string; context?: string; description: string }
  >;
  assessment: DiscoveryAssessment | null;
  automatic_review: {
    review?: string;
    path?: string;
    lines?: [number, number];
    reason: string;
    status?: string;
  } | null;
  assessment_attempt: { created: string; error: string | null } | null;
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
      managed: boolean;
      absolute?: string;
    })[];
  }[];
};
export type ScanProgress = {
  total?: number;
  phase: "checking" | "waiting" | "saving" | "evaluating";
  completed: number;
};
export type IntegrityFinding = {
  asset: string;
  related: string | null;
  check: string;
  evidence: string;
  reason?: string;
  action: string;
  cases: string[];
  status: "Confirmed" | "Suspected" | "Unknown";
};
export type IntegrityReview = { findings: IntegrityFinding[]; limits: string };
export type LibraryScan = {
  items: AgentAsset[];
  warnings: string[];
  integrity: { findings: IntegrityFinding[]; variants: number };
};
export type AgentAsset = {
  discoveryHarness?: boolean;
  role?: WorkflowRole;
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
export type Behavior = {
  gap: string;
  rows: {
    depth: number;
    title: string;
    detail: string;
    view: string;
    evidence: string;
    expand?: boolean;
  }[];
};
export type StepChanges = {
  declarations?: Record<string, string>;
  note?: string;
  settings?: Record<string, number>;
  undo?: boolean;
};
export type StepDetail = {
  limits: Record<string, [string, number, number]>;
  version: string;
  writable: boolean;
  settings: Record<string, number>;
  behavior: Behavior;
  undo: boolean;
};
export type StepDiff = {
  token: string;
  warnings: string[];
  changes: { label: string; before: string; after: string }[];
};
export type HarnessNode = {
  step: string;
  id: string;
  label: string;
  note?: string;
  declarations: Record<string, string>;
  linked?: boolean;
  assetId?: string;
  missingAsset?: boolean;
  context?: Record<string, unknown>;
  sampleError?: string;
};
export type HarnessDiagram = {
  title?: string;
  nodes: HarnessNode[];
  rows: string[][];
  edges: [string, string][];
  changed?: boolean;
};
export type ConfigurationDetail = RouteEvidence & {
  responseFormat: {
    title: string;
    summary: string;
    rows: { label: string; description: string; choices: string[] }[];
  } | null;
  otherDiagrams: (HarnessDiagram | { error: string })[];
  diagram: HarnessDiagram | { error: string } | null;
  promptPaths: { steps: { name: string; confidence: string }[] }[] | null;
  behavior: Behavior[];
  harnessBlocks: (
    | { kind: "text" | "heading"; text: string }
    | { kind: "table"; header: string[]; rows: string[][] }
  )[];
  versions: {
    observed: string;
    source: string;
    version: string;
    workflows: string[];
  }[];
  available: { name: string; reference: string }[];
  guidance: string | null;
  variants: (Assembly & {
    rendered: string;
    guidance?: { id: string; text: string }[];
  })[];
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
export type HarnessSettings = Record<string, number>;
export type HarnessSnapshot = {
  version: string;
  settings: HarnessSettings;
  dependencies: string;
  prompts: Record<string, string>;
};
export type HarnessPreview = {
  limitations: string[];
  token: string;
  adoption: string;
  requests: number;
  endpoint: string | null;
  model: string | null;
  current: HarnessSnapshot;
  proposed: HarnessSnapshot;
  cases: BenchmarkPreview["cases"];
  examples: Record<string, [string[][], string | null]>;
  question: string;
  history: Record<string, unknown[]>;
  prompts: Record<string, string>;
  setup: unknown;
};
export type HarnessUsage = {
  requests: number;
  metered: number;
  seconds: number;
  inputs: number;
  outputs: number;
};
type ComparisonSide = HarnessSnapshot &
  HarnessUsage & {
    operations: Record<
      string,
      HarnessUsage & {
        scores: Record<string, number | null>;
        false_positives: number;
        details: unknown[];
      }
    >;
  };
export type HarnessComparison = {
  limitations: string[];
  provider: string;
  created: string;
  suite: string;
  model: string;
  current: ComparisonSide;
  proposed: ComparisonSide;
  regressions: [string, string][];
};
export type HarnessPanel = {
  current: HarnessSnapshot;
  limits: Record<string, [string, number, number]>;
  defaults: HarnessSettings;
  versions: (HarnessSnapshot & { created: string })[];
  history: HarnessComparison[];
};
type Results = {
  discovery_harness: HarnessPanel;
  preview_harness: HarnessPreview;
  compare_harness: HarnessComparison;
  adopt_harness: Info;
  selection_experiment: SelectionResult;
  check_improvements: import("./evaluations").LocalReport;
  agent_configuration: LibraryScan;
  preview_integrity: Preview | { cached: IntegrityReview };
  analyse_integrity: IntegrityReview;
  configuration_detail: ConfigurationDetail;
  harness_step: StepDetail;
  preview_step_request: Preview;
  propose_step: { reason: string; changes: StepChanges; preview?: StepDiff };
  preview_step: StepDiff;
  save_step: void;
  preview_configuration: {
    token: string;
    diff: string;
    workflow: WorkflowReport | null;
  };
  preview_workflow: Preview;
  analyse_workflow: WorkflowResult;
  save_configuration: void;
  preview_study_guidance: {
    token: string;
    diff: string;
    workflow: WorkflowReport | null;
    file: string;
  };
  attach_configuration: string;
  evolution: import("./evolution").EvolutionReport;
  adopt_study: import("./evolution").EvolutionReport;
  retire_practice: import("./evolution").EvolutionReport;
  restore_adoption: import("./evolution").EvolutionReport;
  save_mandate: import("./evolution").EvolutionReport;
  overview: import("./overview").Dashboard;
  rate_execution: import("./overview").Dashboard;
  metrics: ProjectMetrics;
  preview_benchmark: BenchmarkPreview;
  run_benchmark: BenchmarkResult[];
  discoveries: Pattern[];
  verification_queue: {
    entries: Entry[];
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
  attach_file: string | null;
  detach_file: void;
  harness_library: HarnessLibraryData;
  harness_behavior: Behavior;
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
  preview_discovery: Preview;
  analyse_discovery: Diagnosis | DiscoveryAssessment | null;
  deployments: Matrix;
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
