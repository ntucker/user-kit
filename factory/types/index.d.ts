/** What an item waits on before it can start; it is open until cleared */
export type Wait =
  /** A pull request, `owner/repo#123`; cleared once it merges */
  | { kind: 'pr'; pr: string; isMerged?: boolean }
  /** A question only the person can answer */
  | { kind: 'decision'; ask: string }
  /** Another queue item; cleared once that item is done or dropped, or archived */
  | { kind: 'item'; item: number }
  /** Anything else; with `after` (YYYY-MM-DD) it clears on that day */
  | { kind: 'event'; what: string; after?: string };

export type ItemState = 'queued' | 'running' | 'done' | 'dropped';

export type Gate = 'waiting' | 'passed';

export type Priority = 'high' | 'normal' | 'low';

export type Note = { date: string; text: string };

export type Item = {
  n: number;
  title: string;
  /** A self-contained description: enough to start the work cold */
  brief: string;
  state: ItemState;
  waits: Wait[];
  priority?: Priority;
  repo?: string;
  /** Where the item came from: a thread, a PR comment, a request */
  source?: string;
  /** The thread or session working on it */
  thread?: { title: string; url?: string };
  /** PRs the work opened, `owner/repo#123` */
  prs?: string[];
  /**
   * What the work holds that only one or a few items can have at once: `computer` (it runs there),
   * a type that computer lists (`gpu`), or `file:<path>` for a file that can't be merged. Absent, the
   * item needs nothing limited.
   */
  needs?: string[];
  /** Whether a running item that needs a limited place is still waiting for it */
  gate?: Gate;
  /** For work nobody asked for: `needed`, or a link to the person's message that approves it */
  approval?: string;
  notes?: Note[];
  /** YYYY-MM-DD dates the item started and ended */
  started?: string;
  ended?: string;
  /** How a done or dropped item ended */
  outcome?: string;
};

export type Queue = {
  version: 1;
  /** Standing rules for whoever starts items (capacity, what to ask first) */
  rules?: string;
  /** Item numbers to start first, in order; the rest follow by priority */
  order?: number[];
  /** The highest item number ever used, set once items are archived, so their numbers are not reused */
  lastN?: number;
  items: Item[];
};

/** Where an item sits, derived from its state and its open waits */
export type Group =
  | 'decision'
  | 'ready'
  | 'pr'
  | 'item'
  | 'event'
  | 'running'
  | 'done';

export type Tab = 'open' | 'running' | 'done';

/** The queue file as last read */
export type QueueSnapshot =
  | { kind: 'ok'; queue: Queue; mtimeMs: number }
  | { kind: 'missing' }
  /** unreadable: the file could not be read; invalid: it was read but is not a valid queue */
  | { kind: 'error'; reason: 'unreadable' | 'invalid'; message: string };

/** What the `queue` tool takes */
export type ToolInput = {
  action: 'list' | 'get' | 'add' | 'update' | 'history';
  n?: number;
  /** history: words to find */
  query?: string;
  withDone?: boolean;
  title?: string;
  brief?: string;
  state?: ItemState;
  priority?: Priority;
  repo?: string;
  source?: string;
  /** Adds waits */
  addWaits?: Wait[];
  /** Removes waits, matched by kind and what they name */
  clearWaits?: Wait[];
  thread?: { title: string; url?: string };
  /** Adds PRs */
  prs?: string[];
  /** list: only items that need all of these. add, update: replaces what the item needs */
  needs?: string[];
  gate?: Gate;
  approval?: string;
  note?: string;
  outcome?: string;
};

declare module 'claude-code' {
  interface McpToolInputs {
    'mcp__factory__queue': ToolInput;
  }

  interface PluginState {
    factory: {
      snapshot: QueueSnapshot | null;
      tab: Tab;
      /** The item the pane shows in full */
      selected: number | null;
    };
  }
}
