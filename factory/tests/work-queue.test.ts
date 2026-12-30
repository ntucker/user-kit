import type { On } from 'claude-code';
import { describe, expect, mock, test } from 'claude-code/testing';

import type { Item, Queue } from '../types';
import {
  QueueError,
  daysBefore,
  groupItems,
  historyText,
  parseArchive,
  parseQueue,
  prune,
  runTool,
  settlePrs,
  statusText,
  summaryText,
  toMarkdown,
} from '../hooks/queue';

const TODAY = '2026-11-02';
const FILE = 'work-queue.json';
const TOOL = 'mcp__factory__queue';

const item = (n: number, rest: Partial<Item> = {}): Item => ({
  n,
  title: `Item ${n}`,
  brief: `Do thing ${n}`,
  state: 'queued',
  waits: [],
  ...rest,
});

const QUEUE: Queue = {
  version: 1,
  order: [3],
  items: [
    item(1, { title: 'Ready low', priority: 'low' }),
    item(2, { waits: [{ kind: 'decision', ask: 'Pick a or b?' }] }),
    item(3, { title: 'Ready ordered' }),
    item(4, { waits: [{ kind: 'pr', pr: 'reactive/data-client#4349' }] }),
    item(5, { waits: [{ kind: 'item', item: 6 }] }),
    item(6, { state: 'running', thread: { title: 'Six' } }),
    item(7, { waits: [{ kind: 'event', what: 'Sunday run', after: '2026-11-08' }] }),
    item(8, { waits: [{ kind: 'event', what: 'Past date', after: '2026-11-01' }] }),
    item(9, { state: 'done', ended: '2026-11-01', outcome: 'PR merged' }),
    item(10, {
      waits: [
        { kind: 'pr', pr: 'reactive/data-client#4359', isMerged: true },
        { kind: 'item', item: 9 },
      ],
    }),
    item(11, {
      waits: [
        { kind: 'pr', pr: 'reactive/data-client#4359' },
        { kind: 'decision', ask: 'Is it final?' },
      ],
    }),
  ],
};

const ns = (items: Item[]) => items.map(one => one.n);

describe('needs, gate and approval', () => {
  const MAP = 'file:Content/Maps/Main.umap';
  const add = (queue: Queue, rest: Record<string, unknown>) =>
    runTool(queue, { action: 'add', title: 'New', brief: 'b', ...rest }, TODAY, []);
  const holding: Queue = {
    version: 1,
    items: [item(1, { title: 'Flame', needs: ['gpu', MAP], repo: 'acme/game', prs: ['acme/game#7'] }), item(2)],
  };

  test('lists only the items that need all of what is asked', () => {
    const { text } = runTool(holding, { action: 'list', needs: ['gpu'] }, TODAY, []);
    expect(text).toContain(`#1 Flame [needs gpu, ${MAP}]`);
    expect(text).not.toContain('#2');
    expect(runTool(holding, { action: 'list', needs: ['gpu', 'phone'] }, TODAY, []).text).toBe('queue empty');
    expect(runTool(holding, { action: 'list' }, TODAY, []).text).toContain('#2');
  });

  test('refuses a second open item for a file that cannot be merged, and names the first', () => {
    expect(() => add(holding, { needs: ['file:content/maps/main.umap'] })).toThrow('#1 (Flame) and #3 (New) would both change');
    expect(() => runTool(holding, { action: 'update', n: 2, needs: [MAP] }, TODAY, [])).toThrow('#1 (Flame)');
  });

  test('takes it when one waits on the other, by item or by PR, or in another repository', () => {
    const waiting = add(holding, { needs: [MAP], addWaits: [{ kind: 'item', item: 1 }] }).queue!;
    expect(waiting.items).toHaveLength(3);
    expect(add(holding, { needs: [MAP], addWaits: [{ kind: 'pr', pr: 'acme/game#7' }] }).queue).toBeDefined();
    expect(add(holding, { needs: [MAP], repo: 'acme/other' }).queue).toBeDefined();
    expect(() => add(holding, { needs: [MAP], repo: 'Acme/Game' })).toThrow('#1 (Flame)');
    // the wait is what allows it, until the work starts anyway
    expect(() =>
      runTool(waiting, { action: 'update', n: 3, state: 'running', thread: { title: 'T' } }, TODAY, []),
    ).toThrow('finish #1 first');
    const running = { ...waiting, items: waiting.items.map(each => (each.n === 1 ? { ...each, state: 'running' as const } : each)) };
    expect(() =>
      runTool(running, { action: 'update', n: 3, state: 'running', thread: { title: 'T' } }, TODAY, []),
    ).toThrow('finish #1 first');
    expect(() =>
      runTool(waiting, { action: 'update', n: 3, clearWaits: [{ kind: 'item', item: 1 }] }, TODAY, []),
    ).toThrow('#1 (Flame)');
  });

  test('takes it once the first item ended, and refuses to reopen the first', () => {
    const ended = runTool(holding, { action: 'update', n: 1, state: 'done' }, TODAY, []).queue!;
    const next = add(ended, { needs: [MAP] }).queue!;
    expect(() => runTool(next, { action: 'update', n: 1, state: 'queued' }, TODAY, [])).toThrow('#3 (New)');
  });

  test('refuses to end or free the item that kept two others apart', () => {
    const chained: Queue = {
      ...holding,
      items: [
        ...holding.items.slice(0, 1),
        item(2, { waits: [{ kind: 'item', item: 1 }] }),
        item(3, { needs: [MAP], waits: [{ kind: 'item', item: 2 }] }),
      ],
    };
    const change = (rest: Record<string, unknown>) =>
      runTool(chained, { action: 'update', n: 2, ...rest }, TODAY, []);
    expect(() => change({ state: 'dropped' })).toThrow('#1 (Flame) and #3');
    expect(() => change({ clearWaits: [{ kind: 'item', item: 1 }] })).toThrow('#1 (Flame) and #3');
    expect(() => change({ state: 'running', thread: { title: 'T' } })).toThrow('#1 (Flame) and #3');
    expect(change({ note: 'still going' }).queue).toBeDefined();
  });

  test('a PR that merges or closes before its item ends still keeps the next item off the file', () => {
    const pr = 'acme/game#7';
    const waiting = add(holding, { needs: [MAP], addWaits: [{ kind: 'pr', pr }] }).queue!;
    for (const [merged, closed] of [[[pr], []], [[], [pr]]]) {
      const settled = settlePrs(waiting, new Set(merged), new Set(closed));
      expect(settled.items[2]!.waits).toContainEqual({ kind: 'item', item: 1 });
      const start = { action: 'update', n: 3, state: 'running', thread: { title: 'T' } } as const;
      expect(() => runTool(settled, start, TODAY, [])).toThrow('#1 (Flame)');
      const ended = runTool(settled, { action: 'update', n: 1, state: 'done' }, TODAY, []).queue!;
      expect(ns(groupItems(ended, TODAY)[merged.length ? 'ready' : 'decision'])).toContain(3);
      expect(runTool(ended, start, TODAY, []).queue).toBeDefined();
    }
  });

  test('PRs that merge together never leave items waiting in a circle', () => {
    const pr = (n: number) => `acme/game#${n}`;
    const circle: Queue = {
      ...holding,
      items: [1, 2, 3].map(n =>
        item(n, { needs: [MAP], prs: [pr(n)], waits: [{ kind: 'pr', pr: pr((n % 3) + 1) }] }),
      ),
    };
    let queue = settlePrs(circle, new Set([1, 2, 3].map(pr)), new Set());
    for (let left = 3; left > 0; left--) {
      const ready = groupItems(queue, TODAY).ready;
      expect(ready.length).toBe(1);
      queue = runTool(queue, { action: 'update', n: ready[0]!.n, state: 'done' }, TODAY, []).queue!;
    }
  });

  test('one file has one name, however its case and accents are written', () => {
    for (const [one, other] of [['J\u030C', 'j\u030C'], ['caf\u00E9', 'CAFE\u0301'], ['\u039F\u03B4\u03CC\u03C2', '\u039F\u0394\u038C\u03A3'], ['\u00DF', '\u1E9E'], ['\u1FB3\u0301', '\u1FB4']]) {
      const queue = add(holding, { needs: [`file:${one}.umap`] }).queue!;
      expect(() => add(queue, { needs: [`file:${other}.umap`] })).toThrow('#3 (New)');
    }
  });

  test('a folder and a file in it clash, and only two known repositories differ', () => {
    expect(() => add(holding, { needs: ['file:Content'], addWaits: [] })).toThrow('#1 (Flame)');
    expect(add(holding, { needs: [`${MAP}x`] }).queue).toBeDefined();
    const queue: Queue = { ...holding, items: [item(1, { needs: [MAP], repo: 'acme/game' })] };
    for (const repo of [
      'game',
      'a/b/c',
      'https://github.com/Acme/Game.git',
      'git@github.com:acme/game.git',
      'ssh://git@git.acme.com:22/acme/game',
      'github.com/acme/game/tree/main',
      'https://github.com/acme/game/pull/7?w=1',
      'https://api.github.com/repos/acme/game',
    ])
      expect(() => add(queue, { needs: [MAP], repo })).toThrow('#1');
    for (const repo of ['https://github.com/acme/other', 'https://github.com/acme/other/tree/main'])
      expect(add(queue, { needs: [MAP], repo }).queue).toBeDefined();
  });

  test('a need stored with a stray space stays readable and is still the same file', () => {
    const queue = parseQueue(JSON.stringify({ ...holding, items: [item(1, { needs: [`${MAP} `] }), item(2)] }));
    expect(runTool(queue, { action: 'update', n: 2, note: 'n' }, TODAY, []).queue).toBeDefined();
    expect(() => add(queue, { needs: [MAP] })).toThrow('#1');
  });

  test('a clash already in the file stops only the start of its items, and says which one waits', () => {
    const clash: Queue = {
      ...holding,
      items: [item(1, { needs: [MAP], state: 'running', thread: { title: 'T' } }), item(2, { needs: [MAP] })],
    };
    expect(runTool(clash, { action: 'update', n: 2, note: 'n' }, TODAY, []).queue).toBeDefined();
    expect(() => runTool(clash, { action: 'update', n: 2, state: 'running', thread: { title: 'U' } }, TODAY, [])).toThrow(
      'add a wait to #2 on #1',
    );
    const queued: Queue = { ...holding, items: [item(1, { needs: [MAP] }), item(2, { needs: [MAP] })] };
    for (const [n, other] of [[1, 2], [2, 1]])
      expect(() => runTool(queued, { action: 'update', n, state: 'running', thread: { title: 'U' } }, TODAY, [])).toThrow(
        `add a wait to #${other} on #${n}`,
      );
  });

  test('refuses to reopen an item into a circle of waits', () => {
    const queue: Queue = {
      ...holding,
      items: [
        item(1, { state: 'dropped', waits: [{ kind: 'item', item: 2 }] }),
        item(2, { waits: [{ kind: 'item', item: 1 }] }),
      ],
    };
    const change = (rest: Record<string, unknown>) => runTool(queue, { action: 'update', n: 1, ...rest }, TODAY, []);
    expect(() => change({ state: 'queued' })).toThrow('wait on itself');
    // its waits hold nothing while it stays ended, and it can come back without them
    expect(change({ state: 'done', outcome: 'o' }).queue).toBeDefined();
    expect(change({ state: 'queued', clearWaits: [{ kind: 'item', item: 2 }] }).queue).toBeDefined();
  });

  test('an item reopens behind one that runs, whatever that one once waited on', () => {
    const queue: Queue = {
      ...holding,
      items: [
        item(1, { state: 'dropped', waits: [{ kind: 'item', item: 2 }] }),
        item(2, { state: 'running', thread: { title: 'T' }, waits: [{ kind: 'item', item: 1 }] }),
      ],
    };
    const reopened = runTool(queue, { action: 'update', n: 1, state: 'queued' }, TODAY, []).queue!;
    expect(() => runTool(reopened, { action: 'update', n: 2, state: 'queued' }, TODAY, [])).toThrow('wait on itself');
  });

  test('refuses to put a running item back into a circle of waits', () => {
    const queue: Queue = {
      ...holding,
      items: [
        item(1, { state: 'running', thread: { title: 'T' }, waits: [{ kind: 'item', item: 2 }] }),
        item(2, { waits: [{ kind: 'item', item: 1 }] }),
      ],
    };
    expect(runTool(queue, { action: 'update', n: 1, note: 'n' }, TODAY, []).queue).toBeDefined();
    expect(() => runTool(queue, { action: 'update', n: 1, state: 'queued' }, TODAY, [])).toThrow('wait on itself');
  });

  test('the gate goes with the work', () => {
    const run = { action: 'update', n: 1, state: 'running', thread: { title: 'T' }, gate: 'waiting' } as const;
    const running = runTool(holding, run, TODAY, []);
    expect(running.queue!.items[0]!.gate).toBe('waiting');
    expect(summaryText(running.queue!, TODAY)).toContain('waiting at the gate');
    const passed = runTool(running.queue!, { action: 'update', n: 1, gate: 'passed' }, TODAY, []).queue!;
    expect(passed.items[0]!.gate).toBe('passed');
    expect(runTool(passed, { action: 'update', n: 1, state: 'done' }, TODAY, []).queue!.items[0]!.gate).toBeUndefined();
  });

  test('refuses malformed values', () => {
    for (const bad of [{ needs: ['GPU'] }, { needs: ['file:'] }, { needs: ['file:./a'] }, { needs: ['file:a/../b'] }, { needs: ['file:a//b'] }, { needs: ['file:a\\b'] }, { needs: ['file: a'] }, { needs: ['file:a '] }, { gate: 'open' }, { approval: 'yes' }])
      expect(() => add(holding, bad)).toThrow(QueueError);
    expect(add(holding, { needs: ['file:Docs/Map: winter.umap'] }).queue).toBeDefined();
    expect(add(holding, { approval: 'needed' }).text).toContain('Approval: needed');
    expect(add(holding, { approval: 'https://claude.ai/code/project/x' }).queue).toBeDefined();
  });

  test('a file from before these fields reads and writes back unchanged', () => {
    const text = JSON.stringify(QUEUE);
    expect(JSON.stringify(parseQueue(text))).toBe(text);
    expect(summaryText(QUEUE, TODAY)).not.toContain('needs');
  });
});

describe('grouping', () => {
  test('sorts each item by what still holds it back', async () => {
    const grouped = groupItems(QUEUE, TODAY);
    // `order` first, then priority (low last), then number
    expect(ns(grouped.ready)).toEqual([3, 8, 10, 1]);
    // a decision outranks the PR it also waits on
    expect(ns(grouped.decision)).toEqual([2, 11]);
    expect(ns(grouped.pr)).toEqual([4]);
    expect(ns(grouped.item)).toEqual([5]);
    expect(ns(grouped.event)).toEqual([7]);
    expect(ns(grouped.running)).toEqual([6]);
    expect(ns(grouped.done)).toEqual([9]);
  });

  test('counts in the status line leave zeros out', async () => {
    expect(statusText(groupItems(QUEUE, TODAY))).toBe(
      'queue 4 ready · 2 need you · 1 wait on PRs · 1 running',
    );
    expect(statusText(groupItems({ version: 1, items: [] }, TODAY))).toBe(
      'queue empty',
    );
  });

  test('summary lists open items with their waits', async () => {
    const text = summaryText(QUEUE, TODAY);
    expect(text).toContain('Needs your call (2)\n  #2 Item 2 [Pick a or b?]');
    expect(text).toContain('#4 Item 4 [#4349]');
    expect(text).toContain('#7 Item 7 [Sunday run (2026-11-08)]');
    expect(text).not.toContain('#9');
    expect(summaryText(QUEUE, TODAY, { withDone: true })).toContain(
      '#9 Item 9 [2026-11-01]',
    );
  });

  test('markdown copy has every item under its group', async () => {
    const md = toMarkdown(QUEUE, TODAY);
    expect(md).toContain('## Needs your call\n\n### 2. Item 2');
    expect(md).toContain('### 9. Item 9');
    expect(md).toContain('Ended: 2026-11-01: PR merged');
  });
});

describe('queue tool logic', () => {
  test('add numbers past the highest item', async () => {
    const ran = runTool(QUEUE, { action: 'add', title: 'New', brief: 'B' }, TODAY, []);
    expect(ran.queue?.items.at(-1)).toEqual(item(12, { title: 'New', brief: 'B' }));
  });

  test('update stamps start and end dates and edits waits', async () => {
    const started = runTool(QUEUE, { action: 'update', n: 4, state: 'running', thread: { title: 'T' } }, TODAY, []);
    const four = started.queue?.items.find(one => one.n === 4);
    expect(four?.started).toBe(TODAY);
    expect(four?.thread).toEqual({ title: 'T' });

    const done = runTool(QUEUE, { action: 'update', n: 6, state: 'done', outcome: 'Merged #1' }, TODAY, []);
    // item 5 waited on item 6 and is now ready
    expect(ns(groupItems(done.queue!, TODAY).ready)).toContain(5);

    const edited = runTool(
      QUEUE,
      { action: 'update', n: 11, clearWaits: [{ kind: 'decision', ask: 'Is it final?' }], addWaits: [{ kind: 'item', item: 2 }], note: 'asked' },
      TODAY, [],
    );
    const eleven = edited.queue?.items.find(one => one.n === 11);
    expect(eleven?.waits).toEqual([
      { kind: 'pr', pr: 'reactive/data-client#4359' },
      { kind: 'item', item: 2 },
    ]);
    expect(eleven?.notes).toEqual([{ date: TODAY, text: 'asked' }]);
  });

  test('refuses bad input with a reason', async () => {
    expect(() =>
      runTool(QUEUE, { action: 'update', n: 1, addWaits: [{ kind: 'pr', pr: '4349' }] }, TODAY, []),
    ).toThrow(QueueError);
    expect(() => runTool(QUEUE, { action: 'update', n: 99 }, TODAY, [])).toThrow('no item #99');
    expect(() => parseQueue('{"version":1,"items":[{"n":1,"title":"a","brief":"","state":"open","waits":[]}]}')).toThrow(
      'state must be',
    );
    expect(() => parseQueue(JSON.stringify({ version: 1, items: [item(1), item(1)] }))).toThrow('appears twice');
    expect(() => runTool(QUEUE, { action: 'add', title: 't', brief: 'b', waits: [] } as never, TODAY, [])).toThrow(
      'waits go in addWaits',
    );
    expect(() => runTool(QUEUE, { action: 'update', n: 1, clearWaits: [null as never] }, TODAY, [])).toThrow(QueueError);
    expect(() => runTool(QUEUE, { action: 'update', n: 1, addWaits: [{ kind: 'item', item: 1 }] }, TODAY, [])).toThrow(
      'waits on itself',
    );
    expect(() => runTool(QUEUE, { action: 'update', n: 1, addWaits: [{ kind: 'item', item: 0 }] }, TODAY, [])).toThrow(
      'item must be an item number',
    );
    expect(() => runTool(QUEUE, { action: 'update', n: 1, addWaits: [{ kind: 'item', item: 40 }] }, TODAY, [])).toThrow(
      'does not exist',
    );
    // below lastN but never in the archive
    expect(() =>
      runTool({ ...QUEUE, lastN: 30 }, { action: 'update', n: 1, addWaits: [{ kind: 'item', item: 25 }] }, TODAY, [item(24)]),
    ).toThrow('no item #25 in the queue or its archive');
    expect(
      runTool({ ...QUEUE, lastN: 30 }, { action: 'update', n: 1, addWaits: [{ kind: 'item', item: 24 }] }, TODAY, [item(24)]).queue,
    ).toBeDefined();
    // 5 waits on 6, so 6 waiting on 5 would never clear
    expect(() => runTool(QUEUE, { action: 'update', n: 6, addWaits: [{ kind: 'item', item: 5 }] }, TODAY, [])).toThrow(
      '#6 would wait on itself through #5',
    );
  });

  test('refuses taking an item another thread is running', async () => {
    const take = (n: number, thread?: Item['thread'], queue = QUEUE) =>
      runTool(queue, { action: 'update', n, state: 'running', thread }, TODAY, []);
    expect(() => take(6, { title: 'Other' })).toThrow('#6 is already running in Six');
    expect(() => take(6)).toThrow('marking #6 running needs thread');
    expect(() => take(4)).toThrow('marking #4 running needs thread');
    // a blank title or url names no one, so it could never be told apart; a bad shape is refused the same way
    for (const thread of [{ title: ' ' }, { title: 'T', url: ' ' }, { url: 'u' }, { title: 'T', url: null }, null])
      expect(() => take(4, thread as never)).toThrow('thread needs a title, and a url if any, that are not blank');
    expect(() => runTool(QUEUE, { action: 'update', n: 6, thread: { title: '' } }, TODAY, [])).toThrow(QueueError);
    // a file that already holds a blank thread stays readable
    expect(parseQueue(JSON.stringify({ version: 1, items: [item(1, { thread: { title: '' } })] })).items).toHaveLength(1);
    const threadOf = (queue: Queue | undefined, n: number) => queue?.items.find(one => one.n === n)?.thread;
    // the thread that runs it can mark it again
    expect(threadOf(take(6, { title: 'Six' }).queue, 6)).toEqual({ title: 'Six' });
    // a thread is told apart by its url when either has one
    const byUrl: Queue = { version: 1, items: [item(1, { state: 'running', thread: { title: 'Fix', url: 'u1' } })] };
    expect(() => take(1, { title: 'Fix', url: 'u2' }, byUrl)).toThrow('#1 is already running in Fix (u1)');
    expect(() => take(1, { title: 'Fix' }, byUrl)).toThrow('#1 is already running in Fix (u1)');
    expect(threadOf(take(1, { title: 'Renamed', url: 'u1' }, byUrl).queue, 1)).toEqual({ title: 'Renamed', url: 'u1' });
    // an item running with no thread recorded (written before claims named one) has no one to refuse for
    const unowned: Queue = { version: 1, items: [item(1, { state: 'running' })] };
    expect(threadOf(take(1, { title: 'Mine' }, unowned).queue, 1)).toEqual({ title: 'Mine' });
    // handing it over names the new thread without asking to start it again
    const handed = runTool(QUEUE, { action: 'update', n: 6, thread: { title: 'Other' } }, TODAY, []);
    expect(handed.queue?.items.find(one => one.n === 6)?.thread).toEqual({ title: 'Other' });
  });

  test('reopening an item clears its end', async () => {
    const reopened = runTool(QUEUE, { action: 'update', n: 9, state: 'queued' }, TODAY, []);
    const nine = reopened.queue?.items.find(one => one.n === 9);
    expect(nine?.ended).toBeUndefined();
    expect(nine?.outcome).toBeUndefined();
  });

  test('moving between done and dropped keeps the day it ended', async () => {
    const undated = runTool({ version: 1, items: [item(1, { state: 'done' })] }, { action: 'update', n: 1, state: 'dropped' }, TODAY, []);
    expect(undated.queue?.items[0]?.ended).toBeUndefined();
    const dropped = runTool(QUEUE, { action: 'update', n: 9, state: 'dropped' }, TODAY, []);
    expect(dropped.queue?.items.find(one => one.n === 9)?.ended).toBe('2026-11-01');
  });

  test('a PR closed without merging becomes a question, on queued items only', async () => {
    const pr = 'reactive/data-client#4359';
    const withDone = { ...QUEUE, items: [...QUEUE.items, item(12, { state: 'done', waits: [{ kind: 'pr', pr }] })] };
    const settled = settlePrs(withDone, new Set(), new Set([pr]));
    expect(settled.items.find(one => one.n === 11)?.waits[0]).toEqual({
      kind: 'decision',
      ask: `${pr} closed without merging: drop this item, or wait on another PR?`,
    });
    expect(settled.items.find(one => one.n === 12)?.waits).toEqual([{ kind: 'pr', pr }]);
    expect(settlePrs(QUEUE, new Set(), new Set())).toBe(QUEUE);
  });
});

describe('archive', () => {
  const OLD: Queue = {
    version: 1,
    order: [2, 3],
    items: [
      item(1, { state: 'done', ended: '2026-10-01', outcome: 'Shipped the theme' }),
      item(2, { state: 'dropped' }),
      item(3, { state: 'done', ended: '2026-11-01' }),
      item(4, { waits: [{ kind: 'item', item: 2 }] }),
    ],
  };

  test('moves items that ended before the cutoff, keeping their numbers used', async () => {
    expect(daysBefore('2026-11-02', 14)).toBe('2026-10-19');
    const { queue, archived } = prune(OLD, daysBefore(TODAY, 14));
    // no end date counts as old
    expect(ns(archived)).toEqual([1, 2]);
    expect(ns(queue.items)).toEqual([3, 4]);
    expect(queue.order).toEqual([3]);
    expect(queue.lastN).toBe(4);
    // a wait on an archived item has cleared
    expect(ns(groupItems(queue, TODAY).ready)).toEqual([4]);
    expect(parseQueue(JSON.stringify(queue))).toEqual(queue);
    // the next number skips archived ones
    const top = prune({ ...OLD, items: OLD.items.filter(one => one.n !== 4) }, TODAY).queue;
    expect(runTool(top, { action: 'add', title: 'New', brief: 'B' }, TODAY, []).queue?.items.at(-1)?.n).toBe(4);
    expect(prune(queue, '2026-01-01').queue).toBe(queue);
  });

  test('history finds archived items by words, newest first', async () => {
    const { items: archived } = parseArchive(`${JSON.stringify(item(1, { state: 'done', ended: '2026-10-01', outcome: 'Shipped the theme' }))}\n${JSON.stringify(item(2, { state: 'dropped', ended: '2026-10-05' }))}\n`);
    expect(historyText(archived, '')).toBe('Archived (2)\n  #2 Item 2 [dropped 2026-10-05]\n  #1 Item 1 [done 2026-10-01: Shipped the theme]');
    expect(historyText(archived, 'THEME shipped')).toContain('#1 Item 1');
    expect(historyText(archived, 'nothing')).toBe('No archived item matches "nothing".');
    expect(parseArchive(`{nope\n${JSON.stringify(item(3))}\n{"n":4}`)).toEqual({ items: [item(3)], skipped: [1, 3] });
  });
});

/** An in-memory file system; `files` and `mtime` are the host's */
async function fakeFs(on: On, initial?: Queue) {
  const clock = mock.clock(on);
  // midday on TODAY
  await clock.set(Date.parse(`${TODAY}T12:00:00Z`));
  const name = (path: string) => path.split('/').pop()!;
  const files = new Map<string, string>();
  const mtime = new Map<string, number>();
  let tick = 1;
  const put = (path: string, text: string) => {
    files.set(path, text);
    mtime.set(path, tick++);
  };
  if (initial) put(FILE, JSON.stringify(initial));
  on('fs.exists', async ($, e) => ({ value: files.has(name(e.path)) }));
  /** Runs once, right after the next read: another session writing then */
  let afterRead: (() => void) | undefined;
  on('fs.read', async ($, e) => {
    const text = files.get(name(e.path));
    if (text === undefined) throw new Error('ENOENT');
    const after = afterRead;
    afterRead = undefined;
    after?.();
    return { value: text };
  });
  const written: string[] = [];
  on('fs.write', async ($, e) => {
    written.push(e.path);
    put(name(e.path), e.text);
    return { value: undefined };
  });
  on('fs.stat', async ($, e) => {
    const text = files.get(name(e.path));
    if (text === undefined) throw new Error('ENOENT');
    return { value: { kind: 'file', size: text.length, mtimeMs: mtime.get(name(e.path))!, isLink: false } };
  });
  return {
    clock,
    files,
    written,
    put,
    read: () => parseQueue(files.get(FILE)!),
    onNextRead: (run: () => void) => {
      afterRead = run;
    },
  };
}

/** gh answers MERGED for the PRs in `merged` */
function fakeGh(on: On, merged: Set<string>) {
  const calls: string[][] = [];
  on('process.run', async ($, e) => {
    calls.push([...e.argv]);
    const pr = `${e.argv[5]}#${e.argv[3]}`;
    return {
      value: {
        exitCode: 0,
        stdout: merged.has(pr) ? 'MERGED\n' : 'OPEN\n',
        stderr: '',
        isStdoutTruncated: false,
        isStderrTruncated: false,
      },
    };
  });
  return calls;
}

function capture(on: On) {
  const toasts: string[] = [];
  const prompts: string[] = [];
  const status: (string | undefined)[] = [];
  on('ui.toast', ($, e) => {
    toasts.push(e.text);
    return { value: undefined };
  });
  on('ui.status', ($, e) => {
    status.push(e.text);
    return { value: undefined };
  });
  on('prompt.submit', ($, e) => {
    prompts.push(e.text);
    return { text: e.text };
  });
  on('ui.open', () => ({ value: { isPlaced: true } }));
  return { toasts, prompts, status };
}

const queueTool = ($: any, input: object) =>
  $.tool.call({ tool: TOOL, ...input }).then((ran: { result: unknown }) => String(ran.result));

const run = ($: any, args: string) =>
  $.command.run({
    command: 'queue',
    args,
    origin: { kind: 'composer' },
    presentation: { isFullscreen: false, columns: 80 },
  });

const PANE = {
  plugin: 'factory',
  component: 'Pane',
  requestId: 'work-queue',
  props: {
    title: 'Work queue',
    isFocused: true,
    bodyColumns: 60,
    placement: 'dock',
    scroll: { offset: 0, bodyRows: 40 },
    view: {},
  },
} as const;

describe('the plugin', () => {
  test('the tool adds to a missing file and writes it', async ($, on) => {
    const fs = await fakeFs(on);
    capture(on);
    const text = await queueTool($, {
      action: 'add',
      title: 'First',
      brief: 'Start here',
      addWaits: [{ kind: 'decision', ask: 'Go?' }],
    });
    expect(text).toContain('#1 First');
    expect(text).toContain(`This started a new queue file: ${FILE};`);
    expect(fs.read().items).toEqual([
      item(1, { title: 'First', brief: 'Start here', waits: [{ kind: 'decision', ask: 'Go?' }] }),
    ]);
  });

  test("uses the project's shared queue where the project's folder is", async ($, on) => {
    const fs = await fakeFs(on);
    capture(on);
    fs.put('project-files', '');
    const tools: string[] = [];
    on('session.start', (_, e) => ({ cwd: e.cwd }));
    on('command.register', (_, e) => ({ value: { command: e.name } }));
    on('tool.register', (_, e) => {
      tools.push(e.description);
      return { value: { tool: e.name } };
    });
    const shared = '/mnt/project-files/work-queue/work-queue.json';
    await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true });
    expect(tools[0]).toContain(`(${shared})`);
    expect(await queueTool($, { action: 'add', title: 'First', brief: 'B' })).toContain(`new queue file: ${shared};`);
    expect(fs.written).toEqual([shared]);
  });

  test('keeps a configured file where that folder is', { options: { file: 'own.json' } }, async ($, on) => {
    const fs = await fakeFs(on);
    capture(on);
    fs.put('project-files', '');
    await queueTool($, { action: 'add', title: 'First', brief: 'B' });
    expect(fs.written).toHaveLength(1);
    expect(fs.written[0]).toMatch(/own\.json$/);
    expect(fs.written[0]).not.toContain('project-files');
  });

  test('writes a markdown copy when configured', { options: { markdown: 'queue.md' } }, async ($, on) => {
    const fs = await fakeFs(on, QUEUE);
    capture(on);
    await queueTool($, { action: 'update', n: 2, clearWaits: [{ kind: 'decision', ask: 'Pick a or b?' }] });
    expect(fs.files.get('queue.md')).toContain('# Work queue');
    expect(fs.files.get('queue.md')).toContain('### 2. Item 2');
  });

  test('keeps edits made by others since the last read', async ($, on) => {
    const fs = await fakeFs(on, QUEUE);
    capture(on);
    await queueTool($, { action: 'list' });
    // another session adds an item
    fs.put(FILE, JSON.stringify({ ...QUEUE, items: [...QUEUE.items, item(20)] }));
    await queueTool($, { action: 'update', n: 1, state: 'running', thread: { title: 'T' } });
    const ns20 = fs.read().items.map(one => one.n);
    expect(ns20).toContain(20);
    expect(fs.read().items.find(one => one.n === 1)?.state).toBe('running');
  });

  test('runs a change again when another session wrote while it ran', async ($, on) => {
    const fs = await fakeFs(on, QUEUE);
    capture(on);
    fs.onNextRead(() =>
      fs.put(FILE, JSON.stringify({ ...QUEUE, items: [...QUEUE.items, item(12)] })),
    );
    expect(await queueTool($, { action: 'add', title: 'Mine', brief: 'B' })).toContain('#13 Mine');
    expect(fs.read().items.slice(-2).map(one => one.n)).toEqual([12, 13]);
  });

  test('a session that loses the race to take an item is refused', async ($, on) => {
    const fs = await fakeFs(on, QUEUE);
    capture(on);
    const first = { ...QUEUE, items: QUEUE.items.map(one => (one.n === 3 ? { ...one, state: 'running', thread: { title: 'First' } } : one)) };
    // the first session's write lands while the second one's change runs
    fs.onNextRead(() => fs.put(FILE, JSON.stringify(first)));
    expect(await queueTool($, { action: 'update', n: 3, state: 'running', thread: { title: 'Second' } })).toBe(
      'Error: #3 is already running in First',
    );
    expect(fs.read().items.find(one => one.n === 3)?.thread).toEqual({ title: 'First' });
  });

  test('a bad call answers with the reason and leaves the file alone', async ($, on) => {
    const fs = await fakeFs(on, QUEUE);
    capture(on);
    const before = fs.files.get(FILE);
    expect(await queueTool($, { action: 'update', n: 99 })).toBe('Error: no item #99');
    expect(fs.files.get(FILE)).toBe(before);
  });

  test('archives items that ended long ago and still finds them', async ($, on) => {
    const fs = await fakeFs(on, {
      version: 1,
      items: [item(1, { state: 'done', ended: '2026-10-01', outcome: 'Shipped' }), item(2)],
    });
    capture(on);
    await queueTool($, { action: 'update', n: 2, note: 'hi' });
    expect(ns(fs.read().items)).toEqual([2]);
    expect(parseArchive(fs.files.get('work-queue.archive.jsonl')!).items).toEqual([
      item(1, { state: 'done', ended: '2026-10-01', outcome: 'Shipped' }),
    ]);
    expect(await queueTool($, { action: 'get', n: 1 })).toContain('Ended: 2026-10-01: Shipped\n');
    expect((await run($, 'history ship')).text).toContain('#1 Item 1 [done 2026-10-01: Shipped]');
    expect((await queueTool($, { action: 'add', title: 'Next', brief: 'B' }))).toContain('#3 Next');
    // still closed, an edit stays in the archive; its later line wins
    expect(await queueTool($, { action: 'update', n: 1, outcome: 'Shipped v2' })).toContain('Updated an archived item');
    expect(ns(fs.read().items)).toEqual([2, 3]);
    expect(await queueTool($, { action: 'get', n: 1 })).toContain('Shipped v2');
    expect(await queueTool($, { action: 'update', n: 1, state: 'dropped' })).toContain('Ended: 2026-10-01');
    expect(ns(fs.read().items)).toEqual([2, 3]);
    expect(await queueTool($, { action: 'update', n: 1, state: 'queued' })).toContain('Restored from the archive');
    expect(ns(fs.read().items)).toEqual([2, 3, 1]);
  });

  test('a new queue file numbers past the archive', async ($, on) => {
    const fs = await fakeFs(on);
    capture(on);
    // its last line has no newline: the next one still starts on a line of its own
    fs.put('work-queue.archive.jsonl', `${JSON.stringify(item(6, { state: 'done' }))}\n${JSON.stringify(item(7, { state: 'done' }))}`);
    expect(await queueTool($, { action: 'add', title: 'Fresh', brief: 'B' })).toContain('#8 Fresh');
    await queueTool($, { action: 'add', title: 'Old', brief: 'B' });
    await queueTool($, { action: 'update', n: 9, state: 'dropped' });
    fs.put(FILE, JSON.stringify({ ...fs.read(), items: fs.read().items.map(one => (one.n === 9 ? { ...one, ended: '2026-01-01' } : one)) }));
    await queueTool($, { action: 'update', n: 8, note: 'prune' });
    expect(ns(parseArchive(fs.files.get('work-queue.archive.jsonl')!).items)).toEqual([6, 7, 9]);
  });

  test('keeps finished items when archiving is off', { options: { archiveAfterDays: 0 } }, async ($, on) => {
    const fs = await fakeFs(on, { version: 1, items: [item(1, { state: 'done' }), item(2)] });
    capture(on);
    await queueTool($, { action: 'update', n: 2, note: 'hi' });
    expect(ns(fs.read().items)).toEqual([1, 2]);
    expect(fs.files.has('work-queue.archive.jsonl')).toBe(false);
  });

  test('a read of a missing file says there is none', async ($, on) => {
    await fakeFs(on);
    capture(on);
    expect(await queueTool($, { action: 'list' })).toContain('No queue file yet');
  });

  test('gives up, without writing, when the file keeps changing', async ($, on) => {
    const fs = await fakeFs(on, QUEUE);
    capture(on);
    let n = 20;
    const churn = () => {
      fs.put(FILE, JSON.stringify({ ...QUEUE, items: [...QUEUE.items, item(n++)] }));
      fs.onNextRead(churn);
    };
    fs.onNextRead(churn);
    expect(await queueTool($, { action: 'update', n: 1, note: 'mine' })).toContain('kept changing');
    expect(fs.read().items.find(one => one.n === 1)?.notes).toBeUndefined();
  });

  test('says when the file is invalid', async ($, on) => {
    const fs = await fakeFs(on);
    fs.put(FILE, '{ nope');
    capture(on);
    expect(await queueTool($, { action: 'list' })).toContain('The queue file is invalid: not JSON');
  });

  test('/queue shows the summary; done and drop finish items', async ($, on) => {
    const fs = await fakeFs(on, QUEUE);
    capture(on);
    expect((await run($, '')).text).toContain('Ready (4)');
    expect((await run($, '4')).text).toContain('#4 Item 4');
    expect((await run($, 'done 6 PR #4600 merged')).text).toContain(`Ended: ${TODAY}: PR #4600 merged`);
    await run($, 'drop 7');
    expect(fs.read().items.find(one => one.n === 7)?.state).toBe('dropped');
    expect((await run($, 'start')).text).toContain('Usage');
  });

  test('/queue start asks Claude to start the item', async ($, on) => {
    const { clock } = await fakeFs(on, QUEUE);
    const { prompts } = capture(on);
    expect((await run($, 'start 3')).text).toBe('Starting #3.');
    await clock.advance(1);
    expect(prompts).toHaveLength(1);
    expect(prompts[0]).toContain('Start work-queue item #3');
    expect(prompts[0]).toContain('Do thing 3');
  });

  test('clears merged PR waits and toasts what became ready', async ($, on) => {
    const fs = await fakeFs(on, QUEUE);
    const { clock } = fs;
    const merged = new Set<string>();
    const gh = fakeGh(on, merged);
    const { toasts, status } = capture(on);
    await queueTool($, { action: 'list' });
    merged.add('reactive/data-client#4349');
    await clock.advance(5 * 60_000);
    expect(gh.length).toBeGreaterThan(0);
    expect(fs.read().items.find(one => one.n === 4)?.waits).toEqual([
      { kind: 'pr', pr: 'reactive/data-client#4349', isMerged: true },
    ]);
    expect(toasts).toEqual(['Queue #4 is ready: Item 4']);
    expect(status.at(-1)).toBe('queue 5 ready · 2 need you · 1 running');
  });

  test('toasts items whose date passed when the day changes', async ($, on) => {
    const { clock } = await fakeFs(on, QUEUE);
    const { toasts } = capture(on);
    on('session.start', (_, e) => ({ cwd: e.cwd }));
    on('command.register', (_, e) => ({ value: { command: e.name } }));
    on('tool.register', (_, e) => ({ value: { tool: e.name } }));
    await queueTool($, { action: 'list' });
    await clock.set(Date.parse('2026-11-08T12:00:00Z'));
    // starts the poll and re-reads the file on the new day
    await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true });
    await clock.advance(1);
    expect(toasts).toEqual(['Queue #7 is ready: Item 7']);
  });

  test('the pane groups items and opens one', async ($, on) => {
    const { clock } = await fakeFs(on, QUEUE);
    const { prompts } = capture(on);
    await queueTool($, { action: 'list' });
    for (const surface of ['terminal', 'desktop', 'mobile'] as const) {
      const ui = await $.ui.mount({ ...PANE, surface });
      expect(await ui.find({ text: /Needs your call/ })).toBeDefined();
      expect(await ui.find({ key: 'item-2' })).toBeDefined();
      expect(await ui.find({ key: 'item-9' })).toBeUndefined();
      await ui.press({ key: 'tab-done' });
      expect(await ui.find({ key: 'item-9' })).toBeDefined();
      await ui.press({ key: 'item-9' });
      expect(await ui.find({ text: /PR merged/ })).toBeDefined();
      await ui.press({ key: 'back' });
      await ui.press({ key: 'tab-open' });
      await ui.unmount();
    }
    const ui = await $.ui.mount({ ...PANE, surface: 'desktop' });
    await ui.press({ key: 'item-3' });
    await ui.press({ key: 'start' });
    await clock.advance(1);
    expect(prompts[0]).toContain('Start work-queue item #3');
    await ui.unmount();
  });
});
