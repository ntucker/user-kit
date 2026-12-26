import type { EngineInterface, Register } from 'claude-code';

/**
 * Tool `unreal`: the session's way to the MCP server of a running Unreal editor.
 *
 * A session's MCP servers are fixed when it starts, before any editor is open, and each
 * checkout's editor listens on a port of its own. So the tool takes the address on every
 * call, and passes the editor's own tools through without knowing them.
 */

const TOOL = 'mcp__user-kit-gamedev__unreal';
const PYTHON = 'editor_toolset.toolsets.python_scripting.PythonScriptingTools';
const PROJECT_FOLDER = 'import unreal\nunreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir())';
/** Only an editor on this computer, and no redirect away from it: the tool must not become a way to post anywhere. */
const LOCAL = /^http:\/\/(127\.0\.0\.1|localhost|\[::1\]):\d+\//;
const CONNECT_MS = 30_000;
/** The longest the host waits. A compile can take longer: launchers have their own command for it. */
const CALL_MS = 600_000;

const DESCRIPTION =
  "Calls the MCP server of a running Unreal editor: how to look at and change what is open in it. Give the address its launcher printed and the checkout it was opened from. The call is refused when the editor at that address has another folder open, so it never changes someone else's editor. Leave `name` out to list the editor's own MCP tools with their input schemas (in Unreal 5.9: list_toolsets, describe_toolsets, describe_tools and call_tool), then call one by `name`. A picture in an answer comes back as an image; an answer over 4 MiB is refused, so ask for a capture of at most 2048 pixels on its long edge. To open, compile into or close the editor, use its launcher (skill unreal-live-editor).";

const SCHEMA = {
  type: 'object',
  properties: {
    editor: {
      type: 'string',
      description: "The editor's MCP address, as its launcher printed it, such as http://127.0.0.1:25529/mcp",
    },
    project: {
      type: 'string',
      description: 'The folder of the checkout that editor was opened from: the one with the .uproject file',
    },
    name: {
      type: 'string',
      description: "One of the editor's MCP tools. Leave out to list them with their input schemas",
    },
    arguments: { type: 'object', description: 'The arguments of that tool, as its input schema says' },
    save_images_in: {
      type: 'string',
      description: 'An existing folder. Pictures in the answer are also written there, and the answer names the files',
    },
  },
  required: ['editor', 'project'],
  additionalProperties: false,
};

type Input = {
  editor: string;
  project: string;
  name?: string;
  arguments?: Record<string, unknown>;
  save_images_in?: string;
};
type Block = { type: string; text?: string; data?: string; mimeType?: string };
type Answer = {
  result?: { content?: Block[]; isError?: boolean; protocolVersion?: string };
  error?: { message?: string };
};
type Send = (method: string, params?: unknown, options?: { isNotice?: boolean; timeoutMs?: number }) => Promise<Answer>;

/** What the caller reads as the tool's error, as opposed to a fault in this module. */
class Refused extends Error {}

function sameFolder(a: string, b: string): boolean {
  const plain = (path: string) => path.replace(/\\/g, '/').replace(/\/+$/, '').toLowerCase();
  return plain(a) === plain(b);
}

/** What to tell the caller when the host gave no answer from `url`, for the reason `why`. */
export function unanswered(url: string, why: string): string {
  // The host reads at most 4 MiB of an answer, and says so in these words.
  if (/over the \d+-byte limit/.test(why))
    return `The editor's answer is too large for this tool, which carries 4 MiB. Ask for less, such as a capture of at most 2048 pixels on its long edge, or have the editor write the result to a file. (${why})`;
  return `No editor answered at ${url} (${why}). Is it open? Its launcher prints the address.`;
}

/** A new MCP session with the editor at `url`: initialized, and ready for requests. */
async function connect($: EngineInterface, url: string): Promise<Send> {
  const headers: Record<string, string> = {
    'content-type': 'application/json',
    accept: 'application/json, text/event-stream',
  };
  let id = 0;
  const send: Send = async (method, params, { isNotice = false, timeoutMs = CONNECT_MS } = {}) => {
    const body = JSON.stringify({
      jsonrpc: '2.0',
      method,
      ...(isNotice ? {} : { id: ++id }),
      ...(params === undefined ? {} : { params }),
    });
    let reply;
    try {
      reply = await $.http.fetch(url, { method: 'POST', headers, body, timeoutMs, redirect: 'manual' });
    } catch (error) {
      throw new Refused(unanswered(url, (error as Error).message));
    }
    if (reply.headers['mcp-session-id']) headers['mcp-session-id'] = reply.headers['mcp-session-id'];
    let text = reply.text;
    // The server may answer as an event stream: the last data line is the answer.
    if ((reply.headers['content-type'] ?? '').startsWith('text/event-stream'))
      text =
        text
          .split('\n')
          .filter(line => line.startsWith('data:'))
          .map(line => line.slice('data:'.length).trim())
          .filter(Boolean)
          .pop() ?? '';
    if (!reply.ok) throw new Refused(`The editor at ${url} refused ${method} with HTTP ${reply.status}. ${text}`.trim());
    return text ? (JSON.parse(text) as Answer) : {};
  };
  const hello = await send('initialize', {
    protocolVersion: '2025-03-26',
    capabilities: {},
    clientInfo: { name: 'user-kit-gamedev', version: '1' },
  });
  if (hello.result?.protocolVersion) headers['mcp-protocol-version'] = hello.result.protocolVersion;
  await send('notifications/initialized', undefined, { isNotice: true });
  return send;
}

function textOf(answer: Answer): string {
  if (answer.error) return answer.error.message ?? JSON.stringify(answer.error);
  return (answer.result?.content ?? [])
    .filter(block => block.type === 'text')
    .map(block => block.text ?? '')
    .join('\n');
}

/**
 * Refuses unless the editor at `url` has `project` open. It asks on every call, which takes
 * the editor some hundredths of a second: another checkout's editor can open at an address later.
 */
async function checkProject(send: Send, url: string, project: string): Promise<void> {
  const said = textOf(
    await send('tools/call', {
      name: 'call_tool',
      arguments: {
        toolset_name: PYTHON,
        tool_name: 'execute_python',
        arguments: { script: { language: 'Python', content: PROJECT_FOLDER } },
      },
    }),
  );
  let folder: string | undefined;
  try {
    folder = (JSON.parse(said) as { returnValue?: string }).returnValue;
  } catch {
    // said below
  }
  if (!folder)
    throw new Refused(`The editor at ${url} did not say which project it has open, so nothing was called. It said: ${said}`);
  if (!sameFolder(folder, project))
    throw new Refused(
      `The editor at ${url} has ${folder} open, not ${project}. Nothing was called. Use the address your own editor's launcher printed.`,
    );
}

async function call($: EngineInterface, input: Input) {
  if (!LOCAL.test(input.editor))
    throw new Refused(
      `"${input.editor}" is not the address of an editor on this computer, such as http://127.0.0.1:25529/mcp`,
    );
  const send = await connect($, input.editor);
  await checkProject(send, input.editor, input.project);
  if (!input.name) {
    const listed = await send('tools/list', {});
    return { result: JSON.stringify(listed.result ?? listed.error, null, 1) };
  }
  const answer = await send(
    'tools/call',
    { name: input.name, arguments: input.arguments ?? {} },
    { timeoutMs: CALL_MS },
  );
  if (answer.error || answer.result?.isError) return { result: `Error: ${textOf(answer)}`, isError: true as const };
  const pictures = (answer.result?.content ?? []).filter(block => block.type === 'image' && block.data);
  let text = textOf(answer);
  if (!pictures.length) return { result: text };
  if (input.save_images_in) {
    const folder = input.save_images_in.replace(/[\\/]+$/, '');
    const stamp = new Date(await $.clock.now()).toISOString().replace(/[-:]/g, '').replace(/\..*/, '');
    for (const [index, picture] of pictures.entries()) {
      const file = `${folder}/${stamp}-${index + 1}.${(picture.mimeType ?? 'image/png').split('/').pop()}`;
      await $.fs.write(file, { base64: picture.data! });
      text += `\nSaved ${file}`;
    }
  }
  return {
    result: text,
    content: [
      { type: 'text', text },
      ...pictures.map(picture => ({
        type: 'image',
        source: { type: 'base64', media_type: picture.mimeType ?? 'image/png', data: picture.data },
      })),
    ],
  };
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    // runsCode: the editor's tools include one that runs Python.
    await $.tool.register({ name: 'unreal', description: DESCRIPTION, inputSchema: SCHEMA, isDeferred: false, runsCode: true });
    return next(e);
  });

  on('tool.run', { tool: TOOL }, async ($, e) => {
    try {
      return await call($, e as unknown as Input);
    } catch (error) {
      if (error instanceof Refused) return { result: `Error: ${error.message}`, isError: true };
      throw error;
    }
  });
};
