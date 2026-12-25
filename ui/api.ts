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
  connection: Partial<Connection>;
};
export type Info = {
  config: Partial<Config>;
  profiles: string[];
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
  related?: boolean;
};
export type Turn = {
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
export type Summary = {
  id: string;
  name: string;
  path: string;
  description: string;
  matched: string[];
  passage: string;
};
export type Skill = Summary & {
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
type Results = {
  info: Info;
  settings: Partial<Config>;
  codex_status: CodexStatus;
  choose: Partial<Config> | null;
  configure: Info;
  switch: Info;
  refresh: Info;
  search: Matches;
  context: Turn[];
  evidence: Turn[];
  catalog: { skills: Summary[]; warnings: string[] };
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
