import type { On } from 'claude-code';
import { describe, expect, test } from 'claude-code/testing';

import { unanswered } from '../hooks/register';

const TOOL = 'mcp__user-kit-gamedev__unreal';
const EDITOR = 'http://127.0.0.1:25529/mcp';
const PROJECT = 'D:/Games/Mine';
const PNG = 'iVBORw0KGgo=';

type Request = { method: string; params?: { name?: string; arguments?: Record<string, unknown> } };
type Options = {
  asEvents?: boolean;
  isClosed?: boolean;
  /** The editor answers this method with a JSON-RPC error. */
  refuses?: string;
  /** The editor's reply to this tool is empty. */
  isSilentOn?: string;
  /** The folder for pictures can't be written. */
  isReadOnly?: boolean;
};

/** A stand-in for the editor's MCP server, with `folder` open. Returns the requests it got. */
function fakeEditor(on: On, folder: string, options: Options = {}) {
  const requests: Request[] = [];
  const redirects: unknown[] = [];
  /** File, with forward slashes -> its bytes as base64. */
  const written: Record<string, unknown> = {};
  on('http.fetch', async (_, e) => {
    if (options.isClosed) throw new Error('ECONNREFUSED');
    redirects.push(e.init?.redirect);
    const request = JSON.parse(String(e.init?.body)) as Request;
    requests.push(request);
    const reply = (result?: unknown, error?: unknown) => {
      const text = result === undefined && error === undefined ? '' : JSON.stringify({ jsonrpc: '2.0', id: 1, result, error });
      return {
        value: {
          status: 200,
          ok: true,
          headers: {
            'mcp-session-id': 'session-1',
            'content-type': options.asEvents ? 'text/event-stream' : 'application/json',
          },
          text: options.asEvents && text ? `event: message\ndata: ${text}\n\n` : text,
        },
      };
    };
    const words = (text: string) => reply({ content: [{ type: 'text', text }] });
    if (options.refuses && request.method === options.refuses)
      return reply(undefined, { code: -32603, message: 'the registry is rebuilding' });
    if (request.method === 'initialize') return reply({ protocolVersion: '2025-03-26' });
    if (request.method === 'notifications/initialized') return reply();
    if (request.method === 'tools/list') return reply({ tools: [{ name: 'call_tool' }, { name: 'list_toolsets' }] });
    const called = request.params?.arguments?.tool_name;
    if (options.isSilentOn && called === options.isSilentOn) return reply();
    if (called === 'execute_python') return words(JSON.stringify({ returnValue: folder }));
    if (called === 'Capture')
      return reply({
        content: [
          { type: 'text', text: '{"width":4}' },
          { type: 'image', mimeType: 'image/png', data: PNG },
        ],
      });
    if (called === 'Break') return reply({ isError: true, content: [{ type: 'text', text: 'no renderer' }] });
    return words('{"returnValue":true}');
  });
  on('fs.write', async (_, e) => {
    if (options.isReadOnly) throw new Error('EACCES');
    written[e.path.replace(/\\/g, '/')] = (e as { base64?: string }).base64;
    return { value: undefined };
  });
  on('clock.now', () => ({ value: Date.parse('2026-01-02T03:04:05Z') }));
  return { requests, redirects, written };
}

const unreal = ($: any, input: object) => $.tool.call({ tool: TOOL, editor: EDITOR, project: PROJECT, ...input });

describe('tool unreal', () => {
  test("lists the editor's own tools when no name is given", async ($, on) => {
    const { requests } = fakeEditor(on, `${PROJECT}/`);
    const ran = await unreal($, {});
    expect(JSON.parse(ran.result).tools.map((tool: { name: string }) => tool.name)).toEqual(['call_tool', 'list_toolsets']);
    expect(requests.map(request => request.method)).toEqual([
      'initialize',
      'notifications/initialized',
      'tools/call',
      'tools/list',
    ]);
  });

  test('passes a call through with its arguments, and reads an event stream', async ($, on) => {
    const { requests } = fakeEditor(on, 'D:\\Games\\Mine\\', { asEvents: true });
    const input = { toolset_name: 'EditorToolset.LevelToolset', tool_name: 'CreateLevel', arguments: { levelPath: '/Game/L' } };
    const ran = await unreal($, { name: 'call_tool', arguments: input });
    expect(ran.result).toBe('{"returnValue":true}');
    expect(requests.at(-1)?.params).toEqual({ name: 'call_tool', arguments: input });
  });

  test('asks which folder is open on every call, and follows no redirect', async ($, on) => {
    const { requests, redirects } = fakeEditor(on, `${PROJECT}/`);
    for (const ran of [await unreal($, { name: 'list_toolsets' }), await unreal($, { name: 'list_toolsets' })])
      expect(ran).toEqual({ result: '{"returnValue":true}' });
    expect(requests.filter(request => request.params?.arguments?.tool_name === 'execute_python').length).toBe(2);
    expect(new Set(redirects)).toEqual(new Set(['manual']));
  });

  test("refuses another checkout's editor and calls nothing", async ($, on) => {
    const { requests } = fakeEditor(on, 'D:/Games/Theirs/');
    const ran = await unreal($, { name: 'call_tool', arguments: { tool_name: 'CreateLevel' } });
    expect(ran.isError).toBe(true);
    expect(ran.result).toContain('has D:/Games/Theirs/ open, not D:/Games/Mine');
    expect(requests.some(request => request.params?.arguments?.tool_name === 'CreateLevel')).toBe(false);
  });

  test('refuses an address that is not on this computer, without a request', async ($, on) => {
    const { requests } = fakeEditor(on, `${PROJECT}/`);
    const ran = await unreal($, { editor: 'http://example.com:8000/mcp' });
    expect(ran.isError).toBe(true);
    expect(requests).toEqual([]);
  });

  test('says so when no editor answers', async ($, on) => {
    fakeEditor(on, `${PROJECT}/`, { isClosed: true });
    const ran = await unreal($, {});
    expect(ran.isError).toBe(true);
    expect(ran.result).toContain('No editor answered at http://127.0.0.1:25529/mcp');
  });

  test('says how to ask for less when the answer is too large to carry', () => {
    // The host's own words for an 11 MB capture, from a real editor.
    const said = unanswered(EDITOR, `$.http.fetch: ${EDITOR} refused: body of 11166049 bytes is over the 4194304-byte limit`);
    expect(said).toContain('over the 4 MiB that this tool can carry');
    expect(said).not.toContain('Is it open?');
    expect(unanswered(EDITOR, 'ECONNREFUSED')).toContain('Is it open?');
  });

  test("gives the editor's own error", async ($, on) => {
    fakeEditor(on, `${PROJECT}/`);
    const ran = await unreal($, { name: 'call_tool', arguments: { tool_name: 'Break' } });
    expect(ran.isError).toBe(true);
    expect(ran.result).toBe('Error: no renderer');
  });

  test("gives the editor's refusal of a request, also of the tool list", async ($, on) => {
    fakeEditor(on, `${PROJECT}/`, { refuses: 'tools/list' });
    const ran = await unreal($, {});
    expect(ran.isError).toBe(true);
    expect(ran.result).toBe('Error: The editor refused tools/list: the registry is rebuilding');
  });

  test('never takes an empty reply for a result', async ($, on) => {
    fakeEditor(on, `${PROJECT}/`, { isSilentOn: 'CreateLevel' });
    const ran = await unreal($, { name: 'call_tool', arguments: { tool_name: 'CreateLevel' } });
    expect(ran.isError).toBe(true);
    expect(ran.result).toContain('no result for tools/call, so whether it was done is unknown');
  });

  // The host makes the folder a full path in its own way, so only the end of each name is compared.
  const SHOT = '/Shots/20260102T030405000-1.png';

  test('saves a picture where asked and names the file, to the millisecond', async ($, on) => {
    const { written } = fakeEditor(on, `${PROJECT}/`);
    const ran = await unreal($, { name: 'call_tool', arguments: { tool_name: 'Capture' }, save_images_in: '/Shots/' });
    expect(ran.result).toBe(`{"width":4}\nSaved ${SHOT}`);
    const files = Object.keys(written);
    expect(files.length).toBe(1);
    expect(files[0]?.endsWith(SHOT)).toBe(true);
    expect(written[files[0]!]).toBe(PNG);
  });

  test('still returns a picture that it could not save, and names the file', async ($, on) => {
    fakeEditor(on, `${PROJECT}/`, { isReadOnly: true });
    const ran = await unreal($, { name: 'call_tool', arguments: { tool_name: 'Capture' }, save_images_in: '/Shots' });
    expect(ran.isError).toBeUndefined();
    expect(ran.result).toContain(`{"width":4}\nCould not save ${SHOT}: `);
    expect((ran.content as { type: string }[]).map(block => block.type)).toEqual(['text', 'image']);
  });
});
