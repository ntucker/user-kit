import type { On } from 'claude-code';
import { describe, expect, test } from 'claude-code/testing';

import { unanswered } from '../hooks/register';

const TOOL = 'mcp__user-kit-gamedev__unreal';
const EDITOR = 'http://127.0.0.1:25529/mcp';
const PROJECT = 'D:/Games/Mine';
const PNG = 'iVBORw0KGgo=';

type Request = { method: string; params?: { name?: string; arguments?: Record<string, unknown> } };
/** One HTTP request as the stand-in editor got it. */
type Sent = { http: string; headers: Record<string, string>; timeoutMs?: number; redirect?: string; request?: Request };
type Options = {
  asEvents?: boolean;
  /** The editor answers this method, or this tool, with a JSON-RPC error of this code, under this HTTP status. */
  refuses?: { on: string; code: number; status?: number };
  /** The editor's session can't be closed: that request gets no answer. */
  keepsSession?: boolean;
  /** The editor answers this method, or this tool, with this HTTP status. */
  fails?: { on: string; status: number };
  /** The editor's reply to this tool has this body in place of JSON: '' for none. */
  garbles?: { tool: string; body: string };
  /** The editor's result for the tool `Odd`. */
  odd?: unknown;
  /** The folder for pictures can't be written. */
  isReadOnly?: boolean;
};

/** A stand-in for the editor's MCP server, with `folder` open. Returns what it was sent. */
function fakeEditor(on: On, folder: unknown, options: Options = {}) {
  const sent: Sent[] = [];
  /** File, with forward slashes -> its bytes as base64. */
  const written: Record<string, unknown> = {};
  on('http.fetch', async (_, e) => {
    const http = e.init?.method ?? 'GET';
    const request = http === 'POST' ? (JSON.parse(String(e.init?.body)) as Request) : undefined;
    sent.push({ http, headers: e.init?.headers ?? {}, timeoutMs: e.init?.timeoutMs, redirect: e.init?.redirect, request });
    const answer = (text: string, status = 200) => ({
      value: {
        status,
        ok: status === 200,
        headers: {
          'mcp-session-id': 'session-1',
          'content-type': options.asEvents ? 'text/event-stream' : 'application/json',
        },
        // The answer is the last event of a stream.
        text: options.asEvents && text ? `event: message\ndata: {"jsonrpc":"2.0","method":"notifications/progress"}\n\nevent: message\ndata: ${text}\n\n` : text,
      },
    });
    const reply = (result?: unknown, error?: unknown) =>
      answer(result === undefined && error === undefined ? '' : JSON.stringify({ jsonrpc: '2.0', id: 1, result, error }));
    const words = (text: string) => reply({ content: [{ type: 'text', text }] });
    if (!request) {
      // The harness skips a hook that throws, so the request then has nothing beneath it and rejects.
      if (options.keepsSession) throw new Error('ECONNRESET');
      return answer('');
    }
    const asked = [request.method, request.params?.arguments?.tool_name];
    const { fails, refuses } = options;
    if (fails && asked.includes(fails.on)) return answer('the server broke', fails.status);
    if (refuses && asked.includes(refuses.on))
      return answer(
        JSON.stringify({ jsonrpc: '2.0', id: 1, error: { code: refuses.code, message: 'the registry is rebuilding' } }),
        refuses.status,
      );
    if (request.method === 'initialize') return reply({ protocolVersion: '2025-03-26' });
    if (request.method === 'notifications/initialized') return reply();
    if (request.method === 'tools/list') return reply({ tools: [{ name: 'call_tool' }, { name: 'list_toolsets' }] });
    const called = request.params?.arguments?.tool_name;
    if (options.garbles && called === options.garbles.tool) return answer(options.garbles.body);
    if (called === 'execute_python') return words(JSON.stringify({ returnValue: folder }));
    if (called === 'Capture')
      return reply({
        content: [
          { type: 'text', text: '{"width":4}' },
          { type: 'image', mimeType: 'image/png', data: PNG },
        ],
      });
    if (called === 'Break') return reply({ isError: true, content: [{ type: 'text', text: 'no renderer' }] });
    if (called === 'Odd') return reply(options.odd);
    return words('{"returnValue":true}');
  });
  on('fs.write', async (_, e) => {
    // The harness skips a hook that throws, so the write then has nothing beneath it and rejects.
    if (options.isReadOnly) throw new Error('EACCES');
    written[e.path.replace(/\\/g, '/')] = (e as { base64?: string }).base64;
    return { value: undefined };
  });
  on('clock.now', () => ({ value: Date.parse('2026-01-02T03:04:05.678Z') }));
  /** The tools the stand-in was asked to run, without the folder question. */
  const ran = () =>
    sent.map(one => one.request?.params?.arguments?.tool_name).filter(tool => tool && tool !== 'execute_python');
  return { sent, written, ran };
}

const unreal = ($: any, input: object) => $.tool.call({ tool: TOOL, editor: EDITOR, project: PROJECT, ...input });
const callTool = ($: any, tool: string, more: object = {}) =>
  unreal($, { name: 'call_tool', arguments: { tool_name: tool }, ...more });

describe('what the tool is', () => {
  test('registers as `unreal`, shown at once, as a tool that runs code', async ($, on) => {
    const specs: Record<string, unknown>[] = [];
    on('tool.register', (_, e) => {
      specs.push(e);
      return { value: { tool: e.name } };
    });
    on('session.start', (_, e) => ({ cwd: e.cwd }));
    await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true });
    expect(specs.length).toBe(1);
    expect(specs[0]).toMatchObject({ name: 'unreal', isDeferred: false, runsCode: true });
    expect((specs[0]?.inputSchema as { required: string[] }).required).toEqual(['editor', 'project']);
  });
});

describe('a call that works', () => {
  test("lists the editor's own tools when no name is given, then closes its session", async ($, on) => {
    const { sent } = fakeEditor(on, `${PROJECT}/`);
    const ran = await unreal($, {});
    expect(JSON.parse(ran.result).tools.map((tool: { name: string }) => tool.name)).toEqual(['call_tool', 'list_toolsets']);
    expect(sent.map(one => one.request?.method ?? one.http)).toEqual([
      'initialize',
      'notifications/initialized',
      'tools/call',
      'tools/list',
      'DELETE',
    ]);
    expect(sent.at(-1)?.headers['mcp-session-id']).toBe('session-1');
  });

  test('passes a call through with its arguments, and reads an event stream', async ($, on) => {
    const { sent } = fakeEditor(on, 'D:\\Games\\Mine\\', { asEvents: true });
    const input = { toolset_name: 'EditorToolset.LevelToolset', tool_name: 'CreateLevel', arguments: { levelPath: '/Game/L' } };
    const ran = await unreal($, { name: 'call_tool', arguments: input });
    expect(ran).toEqual({ result: '{"returnValue":true}' });
    expect(sent.at(-2)?.request?.params).toEqual({ name: 'call_tool', arguments: input });
  });

  test('keeps the session and the protocol version on every later request', async ($, on) => {
    const { sent } = fakeEditor(on, `${PROJECT}/`);
    await callTool($, 'CreateLevel');
    expect(sent[0]?.headers['mcp-session-id']).toBeUndefined();
    for (const later of sent.slice(1)) expect(later.headers['mcp-session-id']).toBe('session-1');
    for (const later of sent.slice(1)) expect(later.headers['mcp-protocol-version']).toBe('2025-03-26');
  });

  test('follows no redirect, and waits long only for the call that was asked for', async ($, on) => {
    const { sent } = fakeEditor(on, `${PROJECT}/`);
    await callTool($, 'CreateLevel');
    expect(new Set(sent.map(one => one.redirect))).toEqual(new Set(['manual']));
    expect(sent.map(one => one.timeoutMs)).toEqual([60_000, 60_000, 60_000, 600_000, 5_000]);
    sent.length = 0;
    await unreal($, {});
    expect(sent.map(one => one.timeoutMs)).toEqual([60_000, 60_000, 60_000, 60_000, 5_000]);
  });

  test('gives the answer also when the session can not be closed', async ($, on) => {
    fakeEditor(on, `${PROJECT}/`, { keepsSession: true });
    expect(await callTool($, 'CreateLevel')).toEqual({ result: '{"returnValue":true}' });
  });
});

describe('whose editor it is', () => {
  test('asks which folder is open on every call', async ($, on) => {
    const { sent } = fakeEditor(on, `${PROJECT}/`);
    for (const ran of [await callTool($, 'CreateLevel'), await callTool($, 'CreateLevel')])
      expect(ran).toEqual({ result: '{"returnValue":true}' });
    expect(sent.filter(one => one.request?.params?.arguments?.tool_name === 'execute_python').length).toBe(2);
  });

  test('takes the same folder in another spelling', async ($, on) => {
    const { ran } = fakeEditor(on, 'd:\\games\\MINE\\');
    expect((await callTool($, 'CreateLevel')).isError).toBeUndefined();
    expect(ran()).toEqual(['CreateLevel']);
  });

  for (const mine of ['D:/Games/Mine/Mine.uproject', ' D:\\Games\\Mine\\ ', 'D:/Games//Mine/.', 'D:/Games/Theirs/../Mine'])
    test(`takes the caller's own folder given as "${mine}"`, async ($, on) => {
      const { ran } = fakeEditor(on, `${PROJECT}/`);
      expect((await callTool($, 'CreateLevel', { project: mine })).isError).toBeUndefined();
      expect(ran()).toEqual(['CreateLevel']);
    });

  for (const [open, given, isMine] of [
    ['D:/Games/Mine.uproject/', 'D:/Games/Mine.uproject/Game.uproject', true],
    ['D:/Games/Mine.uproject/', 'D:/Games/Mine.uproject', true],
    // The folder above one whose own name ends in .uproject is not that folder.
    ['D:/Games/Mine.uproject/', 'D:/Games', false],
  ] as const)
    test(`${isMine ? 'takes' : 'refuses'} "${given}" for an editor that has ${open} open`, async ($, on) => {
      const { ran } = fakeEditor(on, open);
      const answer = await callTool($, 'CreateLevel', { project: given });
      expect(answer.isError).toBe(isMine ? undefined : true);
      expect(ran()).toEqual(isMine ? ['CreateLevel'] : []);
    });

  // Among them the spellings of other shells, which this tool does not read: a single letter can also be a folder.
  for (const driveless of ['\\Games\\Mine', '/Games/Mine', '\\\\server\\Games\\Mine', '/d/Games/Mine', '\\d\\Games\\Mine', '\\\\d\\Games\\Mine', '\\\\?\\D:\\Games\\Mine'])
    test(`asks for the drive of "${driveless}", and does not call it someone else's editor`, async ($, on) => {
      const { ran } = fakeEditor(on, `${PROJECT}/`);
      const answer = await callTool($, 'CreateLevel', { project: driveless });
      expect(answer.isError).toBe(true);
      expect(answer.result).toContain('with its drive letter');
      expect(answer.result).toContain('Nothing was called.');
      expect(answer.result).not.toContain('not yours');
      expect(ran()).toEqual([]);
    });

  for (const elsewhere of ['Mine', 'Games/Mine', './', 'D:Mine'])
    test(`refuses the folder "${elsewhere}", which is no full path, without a request`, async ($, on) => {
      const { sent } = fakeEditor(on, `${PROJECT}/`);
      const answer = await unreal($, { project: elsewhere });
      expect(answer.isError).toBe(true);
      expect(answer.result).toContain('as a full path');
      expect(sent).toEqual([]);
    });

  for (const theirs of ['D:/Games/Theirs/', 'D:/Games/Mine-2/', 'D:/Games/', 'D:/Games/Mine/Sub/'])
    test(`refuses an editor that has ${theirs} open, and calls nothing`, async ($, on) => {
      const { ran } = fakeEditor(on, theirs);
      const answer = await callTool($, 'CreateLevel');
      expect(answer.isError).toBe(true);
      expect(answer.result).toContain(`is not yours: it has ${theirs} open, and you gave D:/Games/Mine.`);
      expect(answer.result).toContain('Nothing was called.');
      expect(ran()).toEqual([]);
    });

  for (const folder of [undefined, '', 7, { path: PROJECT }])
    test(`refuses an editor that answers the folder question with ${JSON.stringify(folder)}`, async ($, on) => {
      const { ran } = fakeEditor(on, folder);
      const answer = await callTool($, 'CreateLevel');
      expect(answer.isError).toBe(true);
      expect(answer.result).toContain('did not say which project it has open');
      expect(ran()).toEqual([]);
    });

  for (const address of [
    'http://example.com:8000/mcp',
    'http://127.0.0.1.example.com:8000/mcp',
    'http://127.0.0.1/mcp',
    'http://127.0.0.1:8000',
    'https://127.0.0.1:8000/mcp',
    'http://user@127.0.0.1:8000/mcp',
    'ftp://example.com/http://127.0.0.1:8000/mcp',
  ])
    test(`refuses the address ${address} without a request`, async ($, on) => {
      const { sent } = fakeEditor(on, `${PROJECT}/`);
      const answer = await unreal($, { editor: address });
      expect(answer.isError).toBe(true);
      expect(sent).toEqual([]);
    });
});

describe('what the caller is told when it goes wrong', () => {
  for (const [what, input] of [
    ['no checkout', { project: '' }],
    ['a name that is no text', { name: 7 }],
    ['arguments that are no object', { name: 'call_tool', arguments: ['CreateLevel'] }],
    ['a folder that is no text', { name: 'call_tool', save_images_in: 7 }],
  ] as const)
    test(`${what}: refused before any request`, async ($, on) => {
      const { sent } = fakeEditor(on, `${PROJECT}/`);
      const answer = await unreal($, input);
      expect(answer.isError).toBe(true);
      expect(sent).toEqual([]);
    });

  test('the wording says whether the editor can have acted', () => {
    // The host's own words for an 11 MB capture, from a real editor.
    const tooLarge = `$.http.fetch: ${EDITOR} refused: body of 11166049 bytes is over the 4194304-byte limit`;
    expect(unanswered(EDITOR, tooLarge, true)).toContain('so the call ran and its answer is lost');
    expect(unanswered(EDITOR, tooLarge, true)).not.toContain('Is it open?');
    expect(unanswered(EDITOR, 'ECONNREFUSED: Unable to connect', false)).toBe(
      `No editor is listening at ${EDITOR}. Is it open? Its launcher prints the address. Nothing was called.`,
    );
    expect(unanswered(EDITOR, 'timed out', false)).toContain('It may be busy, hung or closed. Nothing was called.');
    expect(unanswered(EDITOR, 'timed out', true)).toContain('the editor may have done it, or part of it: look before you repeat it.');
  });

  test('no answer at all, before anything was called', async $ => {
    // Nothing answers http.fetch here, so the host rejects the first request.
    const answer = await unreal($, {});
    expect(answer.isError).toBe(true);
    expect(answer.result).toContain('gave no usable answer');
    expect(answer.result).toContain('Nothing was called.');
  });

  test("the editor's refusal of a request, also of the tool list", async ($, on) => {
    fakeEditor(on, `${PROJECT}/`, { refuses: { on: 'tools/list', code: -32602 } });
    const answer = await unreal($, {});
    expect(answer).toEqual({
      result: 'Error: The editor refused tools/list: the registry is rebuilding Nothing was called.',
      isError: true,
    });
  });

  test('an HTTP error before the call', async ($, on) => {
    const { ran } = fakeEditor(on, `${PROJECT}/`, { fails: { on: 'initialize', status: 500 } });
    const answer = await callTool($, 'CreateLevel');
    expect(answer.isError).toBe(true);
    expect(answer.result).toContain('it answered initialize with HTTP 500: the server broke');
    expect(answer.result).toContain('Nothing was called.');
    expect(ran()).toEqual([]);
  });

  for (const on of ['notifications/initialized', 'execute_python', 'CreateLevel'])
    test(`closes its session after ${on} failed`, async ($, hook) => {
      const { sent } = fakeEditor(hook, `${PROJECT}/`, { fails: { on, status: 500 } });
      expect((await callTool($, 'CreateLevel')).isError).toBe(true);
      expect(sent.at(-1)?.http).toBe('DELETE');
      expect(sent.at(-1)?.headers['mcp-session-id']).toBe('session-1');
    });

  // Unreal answers -32603 for a call that it cancelled partway, and under HTTP 400 for one that it would not start.
  for (const [code, status] of [[-32603, 200], [-32603, 400], [-32000, 200]] as const)
    test(`the editor's error ${code} on the call, under HTTP ${status}: its own words, and the editor may have done it`, async ($, on) => {
      fakeEditor(on, `${PROJECT}/`, { refuses: { on: 'CreateLevel', code, status } });
      expect(await callTool($, 'CreateLevel')).toEqual({
        result:
          'Error: The editor failed tools/call: the registry is rebuilding The call was sent, so the editor may have done it, or part of it: look before you repeat it.',
        isError: true,
      });
    });

  test('the same error before the call: its own words, and nothing was called', async ($, on) => {
    fakeEditor(on, `${PROJECT}/`, { refuses: { on: 'initialize', code: -32603, status: 400 } });
    expect(await callTool($, 'CreateLevel')).toEqual({
      result: 'Error: The editor failed initialize: the registry is rebuilding Nothing was called.',
      isError: true,
    });
  });

  test('the call turned down with a JSON-RPC error: its own words, and no doubt about it', async ($, on) => {
    fakeEditor(on, `${PROJECT}/`, { refuses: { on: 'CreateLevel', code: -32602, status: 400 } });
    expect(await callTool($, 'CreateLevel')).toEqual({
      result: 'Error: The editor refused tools/call: the registry is rebuilding',
      isError: true,
    });
  });

  for (const odd of [{ content: 'done' }, { content: [null] }])
    test(`an answer in a shape that can't be read, ${JSON.stringify(odd)}: the editor may have done it`, async ($, on) => {
      fakeEditor(on, `${PROJECT}/`, { odd });
      const answer = await callTool($, 'Odd');
      expect(answer.isError).toBe(true);
      expect(answer.result).toContain('Error: This tool failed: ');
      expect(answer.result).toContain('The call was sent, so the editor may have done it, or part of it: look before you repeat it.');
    });

  test('a request that was not run, said under HTTP 500: still a refusal', async ($, on) => {
    fakeEditor(on, `${PROJECT}/`, { refuses: { on: 'CreateLevel', code: -32602, status: 500 } });
    expect(await callTool($, 'CreateLevel')).toEqual({
      result: 'Error: The editor refused tools/call: the registry is rebuilding',
      isError: true,
    });
  });

  test('the server failing on the call: the editor may have done it', async ($, on) => {
    fakeEditor(on, `${PROJECT}/`, { fails: { on: 'CreateLevel', status: 500 } });
    const answer = await callTool($, 'CreateLevel');
    expect(answer.isError).toBe(true);
    expect(answer.result).toContain('it answered tools/call with HTTP 500: the server broke');
    expect(answer.result).toContain('The call was sent, so the editor may have done it, or part of it: look before you repeat it.');
  });

  test('the call turned down with a 4xx: its own words, and no doubt about it', async ($, on) => {
    fakeEditor(on, `${PROJECT}/`, { fails: { on: 'CreateLevel', status: 400 } });
    const answer = await callTool($, 'CreateLevel');
    expect(answer).toEqual({
      result: `Error: The editor at ${EDITOR} refused tools/call with HTTP 400. the server broke`,
      isError: true,
    });
  });

  test('an error that holds only a picture still says that it is one', async ($, on) => {
    fakeEditor(on, `${PROJECT}/`, { odd: { isError: true, content: [{ type: 'image', mimeType: 'image/png', data: PNG }] } });
    expect(await callTool($, 'Odd')).toEqual({ result: 'Error: The answer is a picture, with no words.', isError: true });
  });

  for (const [what, body, said] of [
    ['an empty reply', '', 'it gave no result for tools/call'],
    ['a reply that is not JSON', '<html>busy</html>', 'its reply to tools/call was not a JSON object: <html>busy</html>'],
    ['a reply that is JSON but no object', 'null', 'its reply to tools/call was not a JSON object: null'],
  ] as const)
    test(`${what} to the call: the editor may have done it`, async ($, on) => {
      fakeEditor(on, `${PROJECT}/`, { garbles: { tool: 'CreateLevel', body } });
      const answer = await callTool($, 'CreateLevel');
      expect(answer.isError).toBe(true);
      expect(answer.result).toContain(said);
      expect(answer.result).toContain('The call was sent, so the editor may have done it, or part of it: look before you repeat it.');
    });

  test("the editor's own error", async ($, on) => {
    fakeEditor(on, `${PROJECT}/`);
    expect(await callTool($, 'Break')).toEqual({ result: 'Error: no renderer', isError: true });
  });

  for (const odd of [{ content: [] }, { structuredContent: { done: true } }, { isError: true, content: [] }])
    test(`a result with nothing to read is shown as it came: ${JSON.stringify(odd)}`, async ($, on) => {
      fakeEditor(on, `${PROJECT}/`, { odd });
      const answer = await callTool($, 'Odd');
      expect(answer.result).toContain(JSON.stringify(odd));
      expect(answer.isError).toBe('isError' in odd ? true : undefined);
    });
});

describe('pictures', () => {
  // The host makes the folder a full path in its own way, so only the end of each name is compared.
  const SHOT = '/Shots/20260102T030405678-1.png';

  test('saves a picture where asked and names the file, to the millisecond', async ($, on) => {
    const { written } = fakeEditor(on, `${PROJECT}/`);
    const answer = await callTool($, 'Capture', { save_images_in: '/Shots/' });
    expect(answer.result).toBe(`{"width":4}\nSaved ${SHOT}`);
    expect((answer.content as { type: string }[]).map(block => block.type)).toEqual(['text', 'image']);
    const files = Object.keys(written);
    expect(files.length).toBe(1);
    expect(files[0]?.endsWith(SHOT)).toBe(true);
    expect(written[files[0]!]).toBe(PNG);
  });

  test('still returns a picture that it could not save, and names the file', async ($, on) => {
    fakeEditor(on, `${PROJECT}/`, { isReadOnly: true });
    const answer = await callTool($, 'Capture', { save_images_in: '/Shots' });
    expect(answer.isError).toBeUndefined();
    expect(answer.result).toContain(`{"width":4}\nCould not save ${SHOT}: `);
    expect((answer.content as { type: string }[]).map(block => block.type)).toEqual(['text', 'image']);
  });

  for (const [kind, ending] of [['jpeg', 'jpg'], ['gif', 'gif'], ['webp', 'webp']] as const)
    test(`shows a ${kind} picture and saves it as .${ending}, and gives a picture alone a word`, async ($, on) => {
      const { written } = fakeEditor(on, `${PROJECT}/`, { odd: { content: [{ type: 'image', mimeType: `image/${kind}`, data: PNG }] } });
      const shown = await callTool($, 'Odd');
      expect(shown.result).toBe('The answer is a picture, with no words.');
      expect(shown.content).toEqual([
        { type: 'text', text: shown.result },
        { type: 'image', source: { type: 'base64', media_type: `image/${kind}`, data: PNG } },
      ]);
      await callTool($, 'Odd', { save_images_in: '/Shots' });
      expect(Object.keys(written)[0]?.endsWith(`/Shots/20260102T030405678-1.${ending}`)).toBe(true);
    });

  for (const mimeType of ['image/bmp', 'image/svg+xml', 'toString', 'image/..\\..\\..\\Windows\\Temp\\x.bat'])
    test(`neither saves nor shows a picture of the type ${mimeType}, and says so`, async ($, on) => {
      const { written } = fakeEditor(on, `${PROJECT}/`, { odd: { content: [{ type: 'image', mimeType, data: PNG }] } });
      const answer = await callTool($, 'Odd', { save_images_in: '/Shots' });
      expect(answer).toEqual({ result: `The answer also holds a ${mimeType} block, which this tool can't show.` });
      expect(written).toEqual({});
    });
});
