import type {
  Gate,
  Group,
  Item,
  ItemState,
  Priority,
  Queue,
  ToolInput,
  Wait,
} from '../types';

/** Groups in the order the pane and summaries list them */
export const OPEN_GROUPS: readonly Group[] = [
  'decision',
  'ready',
  'pr',
  'item',
  'event',
];

export const GROUP_TITLE: Record<Group, string> = {
  decision: 'Needs your call',
  ready: 'Ready',
  pr: 'Waiting on PRs',
  item: 'Waiting on other items',
  event: 'Waiting on events',
  running: 'Running',
  done: 'Done',
};

const STATES: readonly ItemState[] = ['queued', 'running', 'done', 'dropped'];
const PRIORITIES: readonly Priority[] = ['high', 'normal', 'low'];
const GATES: readonly Gate[] = ['waiting', 'passed'];
const NEED = /^(?:[a-z][a-z0-9-]*|file:(?!(?:.*\/)?\.{0,2}(?:\/|$))[^\\]+)$/;
const PR_REF = /^[\w.-]+\/[\w.-]+#\d+$/;
const DATE = /^\d{4}-\d{2}-\d{2}$/;

/** The local calendar day, YYYY-MM-DD, as people type dates */
export const isoDay = (date: Date) =>
  [date.getFullYear(), date.getMonth() + 1, date.getDate()]
    .map(part => String(part).padStart(2, '0'))
    .join('-');

/** The local day `days` before `day` (both YYYY-MM-DD) */
export function daysBefore(day: string, days: number): string {
  const [y = 0, m = 1, d = 1] = day.split('-').map(Number);
  return isoDay(new Date(y, m - 1, d - days));
}

/** A wait's identity: its kind and what it names, so edits never go by position */
const waitKey = (wait: Wait) => {
  switch (wait.kind) {
    case 'pr':
      return `pr:${wait.pr}`;
    case 'item':
      return `item:${wait.item}`;
    case 'event':
      return `event:${wait.what}`;
    case 'decision':
      return `decision:${wait.ask}`;
  }
};

const isClosed = (item: Item | undefined) =>
  item?.state === 'done' || item?.state === 'dropped';

/** The item's waits that still hold it back */
function openWaits(
  item: Item,
  byN: ReadonlyMap<number, Item>,
  today: string,
): Wait[] {
  return item.waits.filter(wait => {
    switch (wait.kind) {
      case 'pr':
        return !wait.isMerged;
      case 'item': {
        // an item no longer in the queue was archived, so it ended
        const target = byN.get(wait.item);
        return target !== undefined && !isClosed(target);
      }
      case 'event':
        return wait.after === undefined || wait.after > today;
      case 'decision':
        return true;
    }
  });
}

/** Which wait an item shows under: anything waiting on the person first */
const WAIT_PRECEDENCE: readonly Wait['kind'][] = ['decision', 'pr', 'item', 'event'];

/** Every group, in the order lists show them */
export const ALL_GROUPS: readonly Group[] = [...OPEN_GROUPS, 'running', 'done'];

export const byNumber = (queue: Queue): ReadonlyMap<number, Item> =>
  new Map(queue.items.map(item => [item.n, item]));

function groupOf(
  item: Item,
  byN: ReadonlyMap<number, Item>,
  today: string,
): Group {
  if (item.state === 'running') return 'running';
  if (isClosed(item)) return 'done';
  const kinds = new Set(openWaits(item, byN, today).map(wait => wait.kind));
  return WAIT_PRECEDENCE.find(kind => kinds.has(kind)) ?? 'ready';
}

const RANK: Record<Priority, number> = { high: 0, normal: 1, low: 2 };

/** `order` first, then priority, then oldest first */
function compare(order: readonly number[]) {
  const index = new Map(order.map((n, i) => [n, i]));
  const at = (n: number) => index.get(n) ?? Infinity;
  return (a: Item, b: Item) =>
    at(a.n) - at(b.n) ||
    RANK[a.priority ?? 'normal'] - RANK[b.priority ?? 'normal'] ||
    a.n - b.n;
}

/** Ended items, the most recent end first */
const newestEnded = (a: Item, b: Item) =>
  (b.ended ?? '').localeCompare(a.ended ?? '') || b.n - a.n;

export type Grouped = Record<Group, Item[]>;

export function groupItems(
  queue: Queue,
  today: string,
  byN = byNumber(queue),
): Grouped {
  const grouped: Grouped = {
    decision: [],
    ready: [],
    pr: [],
    item: [],
    event: [],
    running: [],
    done: [],
  };
  for (const item of queue.items)
    grouped[groupOf(item, byN, today)].push(item);
  const sort = compare(queue.order ?? []);
  for (const group of ALL_GROUPS) if (group !== 'done') grouped[group].sort(sort);
  grouped.done.sort(newestEnded);
  return grouped;
}

const short = (pr: string) => pr.slice(pr.indexOf('#'));

/** A wait as a short chip */
function waitLabel(wait: Wait): string {
  switch (wait.kind) {
    case 'pr':
      return short(wait.pr);
    case 'item':
      return `after #${wait.item}`;
    case 'event':
      return wait.after ? `${wait.what} (${wait.after})` : wait.what;
    case 'decision':
      return wait.ask;
  }
}

/** The chip a row in `group` shows: the waits that put it there, its PRs, or its end */
export function rowLabel(
  item: Item,
  group: Group,
  byN: ReadonlyMap<number, Item>,
  today: string,
): string {
  switch (group) {
    case 'running':
      return item.prs?.map(short).join(' ') ?? '';
    case 'done':
      return item.ended ?? item.state;
    case 'ready':
      return item.priority === 'low' ? 'low' : '';
    default:
      return openWaits(item, byN, today)
        .filter(wait => wait.kind === group)
        .map(waitLabel)
        .join(' · ');
  }
}

/** `queue 3 ready · 6 need you · 4 wait on PRs · 5 running`, zeros left out */
export function statusText(grouped: Grouped): string {
  const { ready, decision, pr, running } = grouped;
  const parts = [
    ready.length && `${ready.length} ready`,
    decision.length && `${decision.length} need you`,
    pr.length && `${pr.length} wait on PRs`,
    running.length && `${running.length} running`,
  ].filter(Boolean);
  return `queue ${parts.length ? parts.join(' · ') : 'empty'}`;
}

/** Every open item by group, one line each: what /queue and the tool list */
export function summaryText(
  queue: Queue,
  today: string,
  { withDone = false, needs = [] as readonly string[] } = {},
): string {
  const byN = byNumber(queue);
  const grouped = groupItems(queue, today, byN);
  if (needs.length)
    for (const group of ALL_GROUPS)
      grouped[group] = grouped[group].filter(item => needs.every(need => hasNeed(item, need)));
  const lines = [statusText(grouped)];
  for (const group of ALL_GROUPS) {
    const items = grouped[group];
    if (items.length === 0 || (group === 'done' && !withDone)) continue;
    lines.push('', `${GROUP_TITLE[group]} (${items.length})`);
    for (const item of items) {
      const label = [rowLabel(item, group, byN, today), needsLabel(item)].filter(Boolean).join(' · ');
      lines.push(`  #${item.n} ${item.title}${label ? ` [${label}]` : ''}`);
    }
  }
  return lines.join('\n');
}

/** One item in full */
export function itemText(queue: Queue, n: number, today: string): string {
  const byN = byNumber(queue);
  const item = byN.get(n);
  return item ? itemLines(item, byN, today).join('\n') : `No item #${n}.`;
}

/** One key for every way to write a need: the computers that hold the files ignore case and how an accent is encoded. Both cases in turn, as some letters have two forms of one, on letters split from their accents, which a change of case can move */
const needKey = (need: string) =>
  need.replace(/^file:\s+/, 'file:').trim().normalize('NFD').toLowerCase().toUpperCase().normalize('NFC');

const isFile = (need: string) => need.startsWith('file:');

/** Whether the needs behind two keys can meet in one file: the same need, or a folder and something in it */
const overlaps = (one: string, other: string) =>
  one === other || one.startsWith(`${other}/`) || other.startsWith(`${one}/`);

/** An address on GitHub, or of a page of the repository there. Another host may put something else before the owner */
const REPO_ADDRESS = /^(?:[a-z+]+:\/\/)?(?:[^@/]+@)?(?:www\.)?github\.com(?::\d+(?=\/))?[:/]([\w-]+\/[\w.-]+?)(?:\.git)?(?:[/?#].*)?$/;
const REPO_NAME = /^([\w-]+\/[\w.-]+?)(?:\.git)?\/?$/;

/** `owner/repo` in lower case, however it was written; undefined when that can't be told */
function repoKey(repo: string | undefined) {
  const text = repo?.toLowerCase().trim() ?? '';
  return (REPO_NAME.exec(text) ?? REPO_ADDRESS.exec(text))?.[1];
}

/** Only two repositories that are both known and differ rule out a shared file */
const sameRepo = (a: Item, b: Item) => {
  const [one, other] = [repoKey(a.repo), repoKey(b.repo)];
  return !one || !other || one === other;
};

const hasNeed = (item: Item, need: string) =>
  item.needs?.some(own => needKey(own) === needKey(need)) ?? false;

/** `needs gpu, waiting at the gate`; empty for an item that needs nothing limited */
const needsLabel = (item: Item) =>
  [
    item.needs?.length && `needs ${item.needs.join(', ')}`,
    item.gate === 'waiting' && 'waiting at the gate',
    item.approval === 'needed' && 'needs approval',
  ]
    .filter(Boolean)
    .join(', ');

const threadText = (thread: NonNullable<Item['thread']>) =>
  `${thread.title}${thread.url ? ` (${thread.url})` : ''}`;

/** Whether two threads are the same one: by url when either has one, else by title */
const sameThread = (a: NonNullable<Item['thread']>, b: NonNullable<Item['thread']>) =>
  a.url || b.url ? a.url === b.url : a.title === b.title;

function itemLines(
  item: Item,
  byN: ReadonlyMap<number, Item>,
  today: string,
): string[] {
  const open = openWaits(item, byN, today);
  const lines = [
    `#${item.n} ${item.title}`,
    `State: ${item.state} (${GROUP_TITLE[groupOf(item, byN, today)]})`,
  ];
  if (item.priority && item.priority !== 'normal')
    lines.push(`Priority: ${item.priority}`);
  if (item.repo) lines.push(`Repo: ${item.repo}`);
  if (item.source) lines.push(`Source: ${item.source}`);
  if (item.thread)
    lines.push(`Thread: ${threadText(item.thread)}`);
  if (item.prs?.length) lines.push(`PRs: ${item.prs.join(', ')}`);
  if (item.needs?.length) lines.push(`Needs: ${item.needs.join(', ')}`);
  if (item.gate) lines.push(`Gate: ${item.gate}`);
  if (item.approval) lines.push(`Approval: ${item.approval}`);
  if (item.started) lines.push(`Started: ${item.started}`);
  if (item.ended)
    lines.push(`Ended: ${item.ended}${item.outcome ? `: ${item.outcome}` : ''}`);
  lines.push('', item.brief);
  if (item.waits.length) {
    lines.push('', 'Waits on:');
    item.waits.forEach(wait =>
      lines.push(
        `  - ${wait.kind}: ${waitLabel(wait)}${open.includes(wait) ? '' : ' (cleared)'}`,
      ),
    );
  }
  if (item.notes?.length) {
    lines.push('', 'Notes:');
    for (const note of item.notes) lines.push(`  ${note.date}: ${note.text}`);
  }
  return lines;
}

/** A readable copy of the whole queue, for anyone without the plugin */
export function toMarkdown(queue: Queue, today: string): string {
  const byN = byNumber(queue);
  const grouped = groupItems(queue, today, byN);
  const lines = [
    '# Work queue',
    '',
    '<!-- Generated from the queue JSON by the factory plugin. Edit the JSON (or use the queue tool), not this file. -->',
    '',
    statusText(grouped),
  ];
  if (queue.rules) lines.push('', queue.rules);
  for (const group of ALL_GROUPS) {
    const items = grouped[group];
    if (items.length === 0) continue;
    lines.push('', `## ${GROUP_TITLE[group]}`);
    for (const item of items) {
      const [, ...body] = itemLines(item, byN, today);
      lines.push('', `### ${item.n}. ${item.title}`, '', ...body);
    }
  }
  return `${lines.join('\n')}\n`;
}

export class QueueError extends Error {}

function assert(condition: unknown, message: string): asserts condition {
  if (!condition) throw new QueueError(message);
}

function checkWait(wait: unknown, where: string): asserts wait is Wait {
  const w = wait as Record<string, unknown>;
  assert(w && typeof w === 'object', `${where}: a wait must be an object`);
  switch (w.kind) {
    case 'pr':
      assert(
        typeof w.pr === 'string' && PR_REF.test(w.pr),
        `${where}: pr must look like owner/repo#123`,
      );
      return;
    case 'item':
      assert(Number.isInteger(w.item) && (w.item as number) > 0, `${where}: item must be an item number`);
      return;
    case 'event':
      assert(typeof w.what === 'string' && w.what, `${where}: event needs what`);
      assert(
        w.after === undefined || (typeof w.after === 'string' && DATE.test(w.after)),
        `${where}: after must be YYYY-MM-DD`,
      );
      return;
    case 'decision':
      assert(typeof w.ask === 'string' && w.ask, `${where}: decision needs ask`);
      return;
    default:
      throw new QueueError(
        `${where}: kind must be pr, item, event or decision`,
      );
  }
}

/**
 * Checks a thread is { title, url? }. `named` also refuses a blank title or url, which names no
 * one, for threads a call gives; stored ones are not held to it, so older files stay readable.
 */
function checkThread(thread: unknown, where: string, { named = false } = {}) {
  const t = thread as { title?: unknown; url?: unknown } | null;
  const isText = (text: unknown) => typeof text === 'string' && (!named || text.trim() !== '');
  assert(
    typeof t === 'object' && t !== null && isText(t.title) && (t.url === undefined || isText(t.url)),
    named ? `${where} needs a title, and a url if any, that are not blank` : `${where}: thread must be { title, url? }`,
  );
}

function checkItem(item: unknown, where: string): asserts item is Item {
  const it = item as Record<string, unknown>;
  assert(it && typeof it === 'object', `${where}: must be an object`);
  assert(Number.isInteger(it.n) && (it.n as number) > 0, `${where}: n must be a positive integer`);
  assert(typeof it.title === 'string' && it.title, `${where}: title is required`);
  assert(typeof it.brief === 'string', `${where}: brief is required`);
  assert(STATES.includes(it.state as ItemState), `${where}: state must be ${STATES.join(', ')}`);
  assert(
    it.priority === undefined || PRIORITIES.includes(it.priority as Priority),
    `${where}: priority must be ${PRIORITIES.join(', ')}`,
  );
  assert(Array.isArray(it.waits), `${where}: waits must be an array`);
  it.waits.forEach((wait, i) => checkWait(wait, `${where} wait ${i}`));
  for (const key of ['repo', 'source', 'outcome'] as const)
    assert(it[key] === undefined || typeof it[key] === 'string', `${where}: ${key} must be text`);
  for (const key of ['started', 'ended'] as const)
    assert(
      it[key] === undefined || (typeof it[key] === 'string' && DATE.test(it[key])),
      `${where}: ${key} must be YYYY-MM-DD`,
    );
  if (it.thread !== undefined) checkThread(it.thread, where);
  assert(
    it.prs === undefined ||
      (Array.isArray(it.prs) && it.prs.every(pr => typeof pr === 'string' && PR_REF.test(pr))),
    `${where}: prs must look like owner/repo#123`,
  );
  assert(
    it.needs === undefined ||
      (Array.isArray(it.needs) && it.needs.every(need => typeof need === 'string' && NEED.test(need))),
    `${where}: needs must be type names such as computer or gpu, or file:<path from the repository's root, with />`,
  );
  assert(
    it.gate === undefined || GATES.includes(it.gate as Gate),
    `${where}: gate must be ${GATES.join(' or ')}`,
  );
  assert(
    it.approval === undefined ||
      it.approval === 'needed' ||
      (typeof it.approval === 'string' && /^(?:https:\/\/|#)\S+$/.test(it.approval)),
    `${where}: approval must be needed, or a link to the person's message`,
  );
  assert(
    it.notes === undefined ||
      (Array.isArray(it.notes) &&
        it.notes.every(note => DATE.test(note?.date) && typeof note?.text === 'string')),
    `${where}: notes must be { date: YYYY-MM-DD, text }`,
  );
}

/** The highest item number ever used, archived items included */
export const highestN = (queue: Queue) =>
  Math.max(queue.lastN ?? 0, ...queue.items.map(item => item.n));

/** Checks the whole queue: each item, unique numbers, waits on numbers in use */
function checkQueue(queue: Queue) {
  assert(queue && queue.version === 1, 'version must be 1');
  assert(Array.isArray(queue.items), 'items must be an array');
  assert(
    queue.order === undefined ||
      (Array.isArray(queue.order) && queue.order.every(n => Number.isInteger(n))),
    'order must be a list of item numbers',
  );
  assert(queue.rules === undefined || typeof queue.rules === 'string', 'rules must be text');
  assert(
    queue.lastN === undefined || (Number.isInteger(queue.lastN) && queue.lastN >= 0),
    'lastN must be a whole number',
  );
  const seen = new Set<number>();
  queue.items.forEach((item, i) => {
    checkItem(item, `item ${i}`);
    assert(!seen.has(item.n), `item #${item.n} appears twice`);
    seen.add(item.n);
  });
  const last = highestN(queue);
  // a number in use but not in the file was archived (or removed by hand): that wait has cleared
  for (const item of queue.items)
    for (const wait of item.waits)
      if (wait.kind === 'item') {
        assert(wait.item !== item.n, `item #${item.n} waits on itself`);
        assert(wait.item <= last, `item #${item.n} waits on #${wait.item}, which does not exist`);
      }
}

/** Refuses waits that would leave `n` waiting on itself through other items. One that runs waits for nothing */
function checkNoCycle(queue: Queue, n: number) {
  const byN = byNumber(queue);
  const seen = new Set<number>();
  const visit = (at: number): void => {
    const item = byN.get(at);
    if (!item || isClosed(item) || item.state === 'running' || seen.has(at)) return;
    seen.add(at);
    for (const wait of item.waits)
      if (wait.kind === 'item') {
        assert(wait.item !== n, `#${n} would wait on itself through #${at}`);
        visit(wait.item);
      }
  };
  for (const wait of byN.get(n)?.waits ?? []) if (wait.kind === 'item') visit(wait.item);
}

/**
 * Whether `from` starts only after `to` ended, through open waits on items or on `to`'s PRs. An item
 * that runs has started, whatever it still lists as a wait.
 */
function waitsFor(byN: ReadonlyMap<number, Item>, from: Item, to: Item): boolean {
  const seen = new Set<number>();
  const visit = (item: Item): boolean => {
    if (item.state === 'running' || seen.has(item.n)) return false;
    seen.add(item.n);
    return item.waits.some(wait => {
      if (wait.kind === 'pr') return !wait.isMerged && (to.prs?.includes(wait.pr) ?? false);
      if (wait.kind !== 'item') return false;
      const target = byN.get(wait.item);
      return target !== undefined && !isClosed(target) && (target === to || visit(target));
    });
  };
  return visit(from);
}

/** Two open items that would both change the file `need` names */
type Clash = { items: [Item, Item]; need: string };

/**
 * Pairs of open items that need one file and could run at once, by a key for the pair. Edits to such
 * a file can't be merged, so one item must wait for the other. Items that name different repositories
 * never share a file.
 */
function fileClashes(queue: Queue): Map<string, Clash> {
  const byN = byNumber(queue);
  const open = queue.items.flatMap(item => {
    const files = (item.needs ?? []).filter(isFile).map(need => ({ need, key: needKey(need) }));
    return files.length && !isClosed(item) ? [{ item, files }] : [];
  });
  const clashes = new Map<string, Clash>();
  open.forEach(({ item, files }, i) => {
    for (const { item: other, files: theirs } of open.slice(i + 1)) {
      const shared = files.flatMap(({ need, key }) =>
        theirs.filter(their => overlaps(key, their.key)).map(their => ({ need, pair: `${item.n} ${other.n} ${key} ${their.key}` })),
      );
      if (!shared.length || !sameRepo(item, other) || waitsFor(byN, item, other) || waitsFor(byN, other, item)) continue;
      for (const { need, pair } of shared) clashes.set(pair, { items: [item, other], need });
    }
  });
  return clashes;
}

/**
 * Refuses a change that makes a clash, or that starts work on an item in one. A clash written into the
 * file some other way stops nothing else.
 */
function checkFiles(before: Queue, after: Queue) {
  const known = fileClashes(before);
  const was = byNumber(before);
  const starts = (item: Item) => item.state === 'running' && was.get(item.n)?.state !== 'running';
  for (const [pair, { items, need }] of fileClashes(after)) {
    const [a, b] = items;
    // a running item's waits don't count, so the one that doesn't run waits
    const later = items.find(item => item.state !== 'running') ?? items.find(starts);
    const [wasA, wasB] = [was.get(a.n), was.get(b.n)];
    const first = wasA && wasB && (waitsFor(was, wasA, wasB) ? b : waitsFor(was, wasB, wasA) ? a : undefined);
    assert(
      known.has(pair) && !items.some(starts),
      `#${a.n} (${a.title}) and #${b.n} (${b.title}) would both change ${need} at once, which can't be merged: ${
        first ? `finish #${first.n} first, which the other waits for`
        : later ?
          `put the work in one item, or first add a wait to #${later.n} on #${(later === a ? b : a).n}`
        : 'both run, so end one or take the file out of its needs'
      }`,
    );
  }
}

/**
 * Refuses an update that closes a loop of waits. Waits hold a queued item only, so one that goes back to
 * the queue brings its old ones with it. Nothing waits on a new item yet, so adding can't close one.
 */
function checkLoops(before: Queue, after: Queue, n: number, gainsWaits: boolean) {
  const [was, now] = [before, after].map(queue => byNumber(queue).get(n));
  const isBack = now?.state === 'queued' && was?.state !== 'queued';
  if (now && !isClosed(now) && (gainsWaits || isBack)) checkNoCycle(after, n);
}

/** Parses and checks the queue file; throws QueueError saying what is wrong */
export function parseQueue(text: string): Queue {
  let raw: unknown;
  try {
    raw = JSON.parse(text);
  } catch (error) {
    throw new QueueError(`not JSON: ${(error as Error).message}`);
  }
  checkQueue(raw as Queue);
  return raw as Queue;
}

export const serialize = (queue: Queue) => `${JSON.stringify(queue, null, 2)}\n`;

/** Open PR waits across queued items */
export function openPrs(queue: Queue): string[] {
  const prs = new Set<string>();
  for (const item of queue.items)
    if (item.state === 'queued')
      for (const wait of item.waits)
        if (wait.kind === 'pr' && !wait.isMerged) prs.add(wait.pr);
  return [...prs];
}

/**
 * Marks waits on merged PRs merged, and turns a wait on a PR closed without
 * merging into a question for the person; unchanged when none match
 */
export function settlePrs(
  queue: Queue,
  merged: ReadonlySet<string>,
  closed: ReadonlySet<string>,
): Queue {
  const settle = (w: Wait): Wait =>
    w.kind !== 'pr' || w.isMerged ? w
    : merged.has(w.pr) ? { ...w, isMerged: true }
    : closed.has(w.pr) ?
      { kind: 'decision', ask: `${w.pr} closed without merging: drop this item, or wait on another PR?` }
    : w;
  let changed = false;
  const items = queue.items.map(item => {
    // only queued items: an ended item keeps its waits as they were
    if (item.state !== 'queued') return item;
    const waits = item.waits.map(settle);
    if (waits.every((w, i) => w === item.waits[i])) return item;
    changed = true;
    return { ...item, waits };
  });
  return changed ? keepApart(queue, { ...queue, items }) : queue;
}

/**
 * Where a settled PR wait was all that kept two items off one file, the later one waits for the other
 * item instead. One pair at a time: a pair that already waits either way is no clash, so no new wait
 * can close a circle.
 */
function keepApart(before: Queue, after: Queue): Queue {
  const known = fileClashes(before);
  const [was, now] = [new Map(byNumber(before)), new Map(byNumber(after))];
  for (const [pair, { items }] of fileClashes(after)) {
    const [a, b] = [now.get(items[0].n)!, now.get(items[1].n)!];
    if (known.has(pair) || waitsFor(now, a, b) || waitsFor(now, b, a)) continue;
    const [first, later] = waitsFor(was, was.get(b.n)!, was.get(a.n)!) ? [a, b] : [b, a];
    now.set(later.n, { ...later, waits: [...later.waits, { kind: 'item', item: first.n }] });
  }
  return { ...after, items: after.items.map(item => now.get(item.n)!) };
}

/** Items of `ready` (the new queue's) that were not ready in `before`, as of `beforeDay` */
export function newlyReady(before: Queue, beforeDay: string, ready: readonly Item[]): Item[] {
  const byN = byNumber(before);
  return ready.filter(item => {
    const was = byN.get(item.n);
    return !was || groupOf(was, byN, beforeDay) !== 'ready';
  });
}

export const TOOL_SCHEMA = {
  type: 'object',
  required: ['action'],
  properties: {
    action: {
      enum: ['list', 'get', 'add', 'update', 'history'],
      description:
        'list: open items by group. get: one item in full, archived ones too. add: a new item (title, brief, and waits if it cannot start yet). update: change item n. history: search archived items (ended long ago) by query.',
    },
    query: {
      type: 'string',
      description: 'history: words to find in the title, brief, outcome or notes; empty for the latest',
    },
    n: { type: 'integer', description: 'The item, for get and update' },
    withDone: { type: 'boolean', description: 'list: include done items' },
    title: { type: 'string' },
    brief: {
      type: 'string',
      description: 'Self-contained: enough for someone with no context to start the work',
    },
    state: {
      enum: STATES,
      description:
        'running when work starts (with thread; refused while another thread runs it), done or dropped when it ends (set outcome)',
    },
    priority: { enum: PRIORITIES },
    repo: { type: 'string' },
    source: { type: 'string', description: 'Where the item came from' },
    addWaits: {
      type: 'array',
      items: { $ref: '#/$defs/wait' },
      description: 'What the item waits on before it can start',
    },
    clearWaits: {
      type: 'array',
      items: { $ref: '#/$defs/wait' },
      description:
        'Waits to remove, matched by kind and the pr, item, what or ask they name (after is ignored); one already gone is skipped',
    },
    thread: {
      type: 'object',
      required: ['title'],
      properties: { title: { type: 'string' }, url: { type: 'string' } },
    },
    prs: {
      type: 'array',
      items: { type: 'string' },
      description: 'PRs to add, owner/repo#123',
    },
    needs: {
      type: 'array',
      items: { type: 'string' },
      description:
        'list: only items that need all of these. add, update: everything limited the work holds, replacing the old list: computer (it runs on the project\'s resource computer), a type that computer lists such as gpu, file:<path> for a file that can\'t be merged (refused while another open item needs it, unless one waits on the other)',
    },
    gate: {
      enum: GATES,
      description: 'For a running item that needs a place: waiting until it has it, then passed',
    },
    approval: {
      type: 'string',
      description: "For work the person didn't ask for: needed, then a link to their message that approves it",
    },
    note: { type: 'string', description: 'A dated note to append' },
    outcome: { type: 'string', description: 'How a done or dropped item ended' },
  },
  $defs: {
    wait: {
      type: 'object',
      required: ['kind'],
      description:
        'pr {pr: "owner/repo#123"} clears when it merges; decision {ask} waits on the person; item {item: n} clears when that item ends; event {what, after?: "YYYY-MM-DD"} clears on that date, or when removed',
      properties: {
        kind: { enum: ['pr', 'decision', 'item', 'event'] },
        pr: { type: 'string' },
        ask: { type: 'string' },
        item: { type: 'integer' },
        what: { type: 'string' },
        after: { type: 'string' },
      },
    },
  },
} as const;

/**
 * Runs one tool call against the queue: the text to answer, and the new queue
 * when it changed. Throws QueueError for a bad call.
 */
export function runTool(
  queue: Queue,
  input: ToolInput,
  today: string,
  archived: readonly Item[],
): { text: string; queue?: Queue } {
  const unknown = Object.keys(input).filter(key => !(key in TOOL_SCHEMA.properties));
  assert(unknown.length === 0, `unknown field ${unknown.join(', ')}; waits go in addWaits`);
  input.clearWaits?.forEach((wait, i) => checkWait(wait, `clearWaits ${i}`));
  if (input.thread !== undefined) checkThread(input.thread, 'thread', { named: true });
  if (input.action !== 'list')
    for (const need of input.needs ?? [])
      assert(!/^\s|^file:\s|\s$/.test(need), `needs: ${JSON.stringify(need)} has a space at its start or end`);
  const ran = runAction(queue, input, today, archived);
  if (ran.queue) {
    checkQueue(ran.queue);
    checkFiles(queue, ran.queue);
    for (const n of newItemWaits(queue, input))
      assert(archived.some(item => item.n === n), `no item #${n} in the queue or its archive`);
    if (input.action === 'update') checkLoops(queue, ran.queue, input.n!, Boolean(input.addWaits?.length));
  }
  return ran;
}

/** Item numbers `input` adds waits on that are not in the queue: they must be archived */
const newItemWaits = (queue: Queue, input: ToolInput) =>
  (input.addWaits ?? []).flatMap(wait =>
    wait.kind === 'item' && !queue.items.some(item => item.n === wait.item) ? [wait.item] : [],
  );

/** Whether `input` reads the archive: a history search, getting or updating an item no longer in the queue, or waiting on one */
export const needsArchive = (queue: Queue, input: ToolInput) =>
  input.action === 'history' ||
  ((input.action === 'get' || input.action === 'update') &&
    !queue.items.some(item => item.n === input.n)) ||
  newItemWaits(queue, input).length > 0;

function runAction(
  queue: Queue,
  input: ToolInput,
  today: string,
  archived: readonly Item[],
): { text: string; queue?: Queue } {
  switch (input.action) {
    case 'list':
      return { text: summaryText(queue, today, { withDone: input.withDone, needs: input.needs }) };
    case 'get': {
      assert(input.n !== undefined, 'get needs n');
      const old = queue.items.some(item => item.n === input.n) ? undefined : archived.find(item => item.n === input.n);
      // its item waits are looked up in the queue: one on an item no longer there reads as cleared
      return { text: old ? [...itemLines(old, byNumber(queue), today), '(archived)'].join('\n') : itemText(queue, input.n, today) };
    }
    case 'history':
      return { text: historyText(archived, input.query ?? '') };
    case 'add': {
      assert(input.title && input.brief !== undefined, 'add needs title and brief');
      const n = highestN(queue) + 1;
      const item = patch(
        { n, title: input.title, brief: input.brief, state: 'queued', waits: [] },
        input,
        today,
      );
      const next = { ...queue, items: [...queue.items, item] };
      return { text: `Added:\n${itemText(next, n, today)}`, queue: next };
    }
    case 'update': {
      assert(input.n !== undefined, 'update needs n');
      const found = queue.items.find(item => item.n === input.n);
      const target = found ?? archived.find(item => item.n === input.n);
      assert(target, `no item #${input.n}`);
      const updated = patch(target, input, today);
      const items =
        found ? queue.items.map(item => (item === found ? updated : item)) : [...queue.items, updated];
      const next = { ...queue, items };
      // an archived item comes back to the queue; still closed, it is archived again under the usual rule, and its later line wins
      const verb =
        found ? 'Updated'
        : isClosed(updated) ? 'Updated an archived item'
        : 'Restored from the archive';
      return { text: `${verb}:\n${itemText(next, input.n, today)}`, queue: next };
    }
    default:
      throw new QueueError('action must be list, get, add, update or history');
  }
}

/**
 * Marking an item running claims it for a named thread, and only that thread may mark it running
 * again: a session that lost the race to take it reruns its change on the winner's file (apply,
 * in register.tsx) and is refused here. An item running with no thread recorded (written before
 * claims named one) can be taken by any thread.
 */
function assertClaim(item: Item, input: ToolInput) {
  if (input.state !== 'running') return;
  const { thread } = input;
  assert(thread, `marking #${item.n} running needs thread: where the work runs`);
  if (item.state === 'running' && item.thread)
    assert(sameThread(item.thread, thread), `#${item.n} is already running in ${threadText(item.thread)}`);
}

function patch(item: Item, input: ToolInput, today: string): Item {
  assertClaim(item, input);
  const next: Item = { ...item };
  for (const key of ['title', 'brief', 'priority', 'repo', 'source', 'thread', 'outcome', 'needs', 'gate', 'approval'] as const)
    if (input[key] !== undefined) (next as Record<string, unknown>)[key] = input[key];
  if (input.state !== undefined && input.state !== item.state) {
    next.state = input.state;
    if (input.state === 'running') next.started ??= today;
    // it left the work, and with it any place at the gate
    else if (input.gate === undefined) delete next.gate;
    // from one ended state to the other, it keeps the day it ended, or none (which the archive reads as old)
    if (isClosed(next)) {
      if (!isClosed(item)) next.ended = today;
    } else {
      // reopened: its old end no longer applies
      delete next.ended;
      if (input.outcome === undefined) delete next.outcome;
    }
  }
  if (input.clearWaits?.length) {
    const drop = new Set(input.clearWaits.map(waitKey));
    next.waits = next.waits.filter(wait => !drop.has(waitKey(wait)));
  }
  if (input.addWaits) next.waits = [...next.waits, ...input.addWaits];
  if (input.prs?.length)
    next.prs = [...new Set([...(item.prs ?? []), ...input.prs])];
  if (input.note) next.notes = [...(item.notes ?? []), { date: today, text: input.note }];
  checkItem(next, `item #${next.n}`);
  return next;
}


/** How many archived items history lists */
const HISTORY_LIMIT = 30;

/** Archived items matching every word of `query`, newest end first */
export function historyText(archived: readonly Item[], query: string): string {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const haystack = (item: Item) =>
    [item.title, item.brief, item.outcome ?? '', ...(item.notes ?? []).map(note => note.text)]
      .join('\n')
      .toLowerCase();
  const found = archived
    .filter(item => {
      const text = haystack(item);
      return words.every(word => text.includes(word));
    })
    .sort(newestEnded);
  if (found.length === 0) return query ? `No archived item matches "${query}".` : 'The archive is empty.';
  const lines = found
    .slice(0, HISTORY_LIMIT)
    .map(item => `  #${item.n} ${item.title} [${[item.state, item.ended].filter(Boolean).join(' ')}${item.outcome ? `: ${item.outcome}` : ''}]`);
  const more = found.length - HISTORY_LIMIT;
  return [`Archived (${found.length})`, ...lines, ...(more > 0 ? [`  …and ${more} more; narrow the query`] : [])].join('\n');
}

/**
 * Moves done and dropped items that ended before `cutoff` (YYYY-MM-DD) out of
 * the queue; ones with no end date count as old. Records the highest number
 * so it is never reused.
 */
export function prune(queue: Queue, cutoff: string): { queue: Queue; archived: Item[] } {
  const isOld = (item: Item) => isClosed(item) && (item.ended ?? '') < cutoff;
  const archived = queue.items.filter(isOld);
  if (archived.length === 0) return { queue, archived };
  const keep = queue.items.filter(item => !isOld(item));
  const kept = new Set(keep.map(item => item.n));
  const order = queue.order?.filter(n => kept.has(n));
  return {
    queue: { ...queue, lastN: highestN(queue), ...(order && { order }), items: keep },
    archived,
  };
}

/**
 * The archive file: one item per line, added as items leave the queue; a
 * later line for the same number wins. Unreadable lines (one cut short by an
 * interrupted write) are skipped and listed, so one bad line never hides the rest.
 */
export function parseArchive(text: string): { items: Item[]; skipped: number[] } {
  const byN = new Map<number, Item>();
  const skipped: number[] = [];
  text.split('\n').forEach((line, i) => {
    if (!line.trim()) return;
    try {
      const item: unknown = JSON.parse(line);
      checkItem(item, `archive line ${i + 1}`);
      byN.set(item.n, item);
    } catch {
      skipped.push(i + 1);
    }
  });
  return { items: [...byN.values()], skipped };
}

export const archiveLines = (items: readonly Item[]) =>
  items.map(item => `${JSON.stringify(item)}\n`).join('');
