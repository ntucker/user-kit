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
/**
 * How long each request may take: the longest the host waits. A busy editor answers late, and a
 * closed port refuses at once. A compile can take longer: launchers have their own command for it.
 */
const REQUEST_MS = 600_000;

const DESCRIPTION =
  "Calls the MCP server of a running Unreal editor: how to look at and change what is open in it. Give the address its launcher printed and the checkout it was opened from. The call is refused when the editor at that address has another folder open, so it never changes someone else's editor. Leave `name` out to list the editor's own MCP tools with their input schemas (in Unreal 5.9: list_toolsets, describe_toolsets, describe_tools and call_tool), then call one by `name`. A picture in an answer comes back as an image. An answer over 4 MiB is refused, so limit the size of a capture. To open, compile into or close the editor, use its launcher (skill unreal-live-editor).";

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
type Result = { content?: Block[]; isError?: boolean; protocolVersion?: string };
type Message = { result?: Result; error?: { message?: string } };
/** Sends one request to the editor and gives its result. No result is never a success. */
type Ask = (method: string, params?: unknown) => Promise<Result>;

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
    return `The editor's answer is over the 4 MiB that this tool can carry. Ask for less, such as a smaller capture, or have the editor write the result to a file. (${why})`;
  return `No editor answered at ${url} (${why}). Is it open? Its launcher prints the address.`;
}

/** A new MCP session with the editor at `url`: initialized, and ready for requests. */
async function connect($: EngineInterface, url: string): Promise<Ask> {
  const headers: Record<string, string> = {
    'content-type': 'application/json',
    accept: 'application/json, text/event-stream',
  };
  const post = async (message: { method: string; id?: number; params?: unknown }): Promise<Message> => {
    let reply;
    try {
      reply = await $.http.fetch(url, {
        method: 'POST',
        headers,
        body: JSON.stringify({ jsonrpc: '2.0', ...message }),
        timeoutMs: REQUEST_MS,
        redirect: 'manual',
      });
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
    if (!reply.ok)
      throw new Refused(`The editor at ${url} refused ${message.method} with HTTP ${reply.status}. ${text}`.trim());
    return text ? (JSON.parse(text) as Message) : {};
  };
  let id = 0;
  const ask: Ask = async (method, params) => {
    const answer = await post({ method, id: ++id, ...(params === undefined ? {} : { params }) });
    if (answer.error)
      throw new Refused(`The editor refused ${method}: ${answer.error.message ?? JSON.stringify(answer.error)}`);
    if (!answer.result)
      throw new Refused(`The editor gave no result for ${method}, so whether it was done is unknown. Look before you repeat it.`);
    return answer.result;
  };
  const hello = await ask('initialize', {
    protocolVersion: '2025-03-26',
    capabilities: {},
    clientInfo: { name: 'user-kit-gamedev', version: '1' },
  });
  if (hello.protocolVersion) headers['mcp-protocol-version'] = hello.protocolVersion;
  await post({ method: 'notifications/initialized' });
  return ask;
}

function textOf(result: Result): string {
  return (result.content ?? [])
    .filter(block => block.type === 'text')
    .map(block => block.text ?? '')
    .join('\n');
}

/**
 * Refuses unless the editor at `url` has `project` open. It asks on every call, which takes
 * the editor some hundredths of a second: another checkout's editor can open at an address later.
 */
async function checkProject(ask: Ask, url: string, project: string): Promise<void> {
  const said = textOf(
    await ask('tools/call', {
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

/** Writes each picture into `folder` and returns a line for each: where it is, or why it is not there. */
async function savePictures($: EngineInterface, pictures: Block[], folder: string): Promise<string[]> {
  // To the millisecond, so that two captures in one second keep both files.
  const stamp = new Date(await $.clock.now()).toISOString().replace(/[-:.Z]/g, '');
  const lines: string[] = [];
  for (const [index, picture] of pictures.entries()) {
    const file = `${folder.replace(/[\\/]+$/, '')}/${stamp}-${index + 1}.${(picture.mimeType ?? 'image/png').split('/').pop()}`;
    try {
      await $.fs.write(file, { base64: picture.data! });
      lines.push(`Saved ${file}`);
    } catch (error) {
      lines.push(`Could not save ${file}: ${(error as Error).message}`);
    }
  }
  return lines;
}

async function call($: EngineInterface, input: Input) {
  if (!LOCAL.test(input.editor))
    throw new Refused(
      `"${input.editor}" is not the address of an editor on this computer, such as http://127.0.0.1:25529/mcp`,
    );
  const ask = await connect($, input.editor);
  await checkProject(ask, input.editor, input.project);
  if (!input.name) return { result: JSON.stringify(await ask('tools/list', {}), null, 1) };
  const result = await ask('tools/call', { name: input.name, arguments: input.arguments ?? {} });
  if (result.isError) return { result: `Error: ${textOf(result)}`, isError: true as const };
  const pictures = (result.content ?? []).filter(block => block.type === 'image' && block.data);
  if (!pictures.length) return { result: textOf(result) };
  const saved = input.save_images_in ? await savePictures($, pictures, input.save_images_in) : [];
  const text = [textOf(result), ...saved].join('\n');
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
