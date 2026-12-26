import type { EngineInterface, Register } from 'claude-code';

/**
 * Tool `unreal`: the session's way to the MCP server of a running Unreal editor.
 *
 * A session's MCP servers are fixed when it starts, before any editor is open, and each
 * checkout's editor listens on a port of its own. So the tool takes the address on every
 * call and passes one request through. It lists and calls the editor's tools without
 * knowing them, with one exception: the question below.
 */

const TOOL = 'mcp__user-kit-gamedev__unreal';
/** The one request of its own: which project the editor has open, asked of its Python tool. */
const WHICH_PROJECT = {
  name: 'call_tool',
  arguments: {
    toolset_name: 'editor_toolset.toolsets.python_scripting.PythonScriptingTools',
    tool_name: 'execute_python',
    arguments: {
      script: {
        language: 'Python',
        content: 'import unreal\nunreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir())',
      },
    },
  },
};
/** Only an editor on this computer, and no redirect away from it: the tool must not become a way to post anywhere. */
const LOCAL = /^http:\/\/(127\.0\.0\.1|localhost|\[::1\]):\d+\//;
/** For each request before the caller's own: an editor that is only busy answers these within a minute. */
const SETUP_MS = 60_000;
/** For the caller's request: the longest the host waits. A compile can take longer, and launchers have their own command for it. */
const CALL_MS = 600_000;
/**
 * The errors that JSON-RPC defines for a request that the server did not run. Any other leaves that open:
 * Unreal answers -32603 for a call that it would not start, and for one that it cancelled partway.
 */
const NOT_RUN = [-32700, -32600, -32601, -32602];
const MAY_HAVE_RUN = 'The call was sent, so the editor may have done it, or part of it: look before you repeat it.';
/** The pictures the model can be shown, and the file ending each is saved with. */
const PICTURE_FILES: Record<string, string> = {
  'image/png': 'png',
  'image/jpeg': 'jpg',
  'image/gif': 'gif',
  'image/webp': 'webp',
};

const DESCRIPTION =
  "Calls the MCP server of a running Unreal editor: how to look at and change what is open in it. Give the address that your editor's launcher printed, and your own checkout. The call is refused when the editor at that address has another project open: that editor is someone else's, so never repeat the call with its folder. Leave `name` out to list the editor's own MCP tools with their input schemas (in Unreal 5.9: list_toolsets, describe_toolsets, describe_tools and call_tool), then call one by `name`. A picture in an answer comes back as an image. An answer over 4 MiB is lost, so limit the size of a capture. A call that runs over ten minutes is cut off. To open, compile into or close the editor, use its launcher (skill unreal-live-editor).";

const SCHEMA = {
  type: 'object',
  properties: {
    editor: {
      type: 'string',
      description: "Your editor's MCP address, as its launcher printed it, such as http://127.0.0.1:25529/mcp",
    },
    project: {
      type: 'string',
      description:
        'Your own checkout: the folder with the .uproject file that you opened the editor from. Never a folder that an error of this tool names',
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
  arguments: Record<string, unknown>;
  save_images_in?: string;
};
type Block = { type: string; text?: string; data?: string; mimeType?: string };
type Picture = Block & { data: string; mimeType: string };
type Result = { content?: Block[]; isError?: boolean; protocolVersion?: string };
/** Sends one request to the editor and gives its result. */
type Ask = (method: string, params: unknown, timeoutMs: number) => Promise<Result>;
type Editor = { ask: Ask; close: () => Promise<void> };

/** The editor, or this tool, said no: the caller reads the message as the tool's error. */
class Refused extends Error {
  /** `mayHaveRun`: the editor's words do not say that it left the request undone. */
  constructor(
    message: string,
    readonly mayHaveRun = false,
  ) {
    super(message);
  }
}
/** No usable answer came back. Whether the editor did what was asked depends on what had been sent. */
class NoAnswer extends Error {}

const reason = (error: unknown): string => (error instanceof Error ? error.message : String(error));
const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value);

/** A path in one spelling, so that two spellings of one folder compare equal. */
function plainPath(path: string): string {
  const parts: string[] = [];
  // Editors run on Windows, where a folder's name has one spelling in any case.
  for (const part of path.trim().replace(/\\/g, '/').toLowerCase().split('/')) {
    if (part === '..') parts.pop();
    else if (part && part !== '.') parts.push(part);
  }
  // A drive as other shells on Windows spell it: \\?\C:\… and /c/…
  if (parts[0] === '?') parts.shift();
  if (/^[a-z]$/.test(parts[0] ?? '')) parts[0] += ':';
  return parts.join('/');
}

/**
 * What to tell the caller when no usable answer came from `url`, for the reason `why`.
 * `wasSent` says whether the caller's own request had gone out: only then can the editor have acted on it.
 */
export function unanswered(url: string, why: string, wasSent: boolean): string {
  // The host reads at most 4 MiB of an answer, and says so in these words.
  if (/over the \d+-byte limit/.test(why))
    return `The editor's answer is over the 4 MiB that this tool carries${wasSent ? ', so the call ran and its answer is lost' : ''}. Ask for less, such as a smaller capture, or have the editor write the result to a file. (${why})`;
  const what = /ECONNREFUSED/.test(why)
    ? `No editor is listening at ${url}. Is it open? Its launcher prints the address.`
    : `The editor at ${url} gave no usable answer (${why}). It may be busy, hung or closed.`;
  return `${what} ${wasSent ? MAY_HAVE_RUN : 'Nothing was called.'}`;
}

/** A new MCP session with the editor at `url`: initialized, and ready for requests. */
async function connect($: EngineInterface, url: string): Promise<Editor> {
  const headers: Record<string, string> = {
    'content-type': 'application/json',
    accept: 'application/json, text/event-stream',
  };
  const post = async (message: { method: string; id?: number; params?: unknown }, timeoutMs: number) => {
    let reply;
    try {
      reply = await $.http.fetch(url, {
        method: 'POST',
        headers,
        body: JSON.stringify({ jsonrpc: '2.0', ...message }),
        timeoutMs,
        redirect: 'manual',
      });
    } catch (error) {
      throw new NoAnswer(reason(error));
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
    let answer: { result?: Result; error?: { code?: number; message?: string } } | undefined;
    try {
      const read: unknown = JSON.parse(text || '{}');
      if (isObject(read)) answer = read;
    } catch {
      // no answer to read: said below, or by the caller
    }
    // The editor's own error counts under any status. Without one, a 5xx is the server failing, which says
    // nothing of how far it got, and a 4xx turns the request down.
    const error = answer?.error;
    if (error) {
      const mayHaveRun = !NOT_RUN.includes(error.code ?? 0);
      throw new Refused(
        `The editor ${mayHaveRun ? 'failed' : 'refused'} ${message.method}: ${error.message ?? JSON.stringify(error)}`,
        mayHaveRun,
      );
    }
    if (reply.status >= 500) throw new NoAnswer(`it answered ${message.method} with HTTP ${reply.status}: ${text.slice(0, 200)}`);
    if (!reply.ok)
      throw new Refused(`The editor at ${url} refused ${message.method} with HTTP ${reply.status}. ${text}`.trim());
    return { answer, text };
  };
  let id = 0;
  const ask: Ask = async (method, params, timeoutMs) => {
    const { answer, text } = await post({ method, id: ++id, params }, timeoutMs);
    if (!answer) throw new NoAnswer(`its reply to ${method} was not a JSON object: ${text.slice(0, 200)}`);
    if (!answer.result) throw new NoAnswer(`it gave no result for ${method}`);
    return answer.result;
  };
  // The editor keeps a session until it is told. Its answer to this changes nothing for the caller.
  const close = async () => {
    if (headers['mcp-session-id'])
      await $.http.fetch(url, { method: 'DELETE', headers, timeoutMs: 5_000, redirect: 'manual' }).catch(() => undefined);
  };
  try {
    const hello = await ask(
      'initialize',
      { protocolVersion: '2025-03-26', capabilities: {}, clientInfo: { name: 'user-kit-gamedev', version: '1' } },
      SETUP_MS,
    );
    if (hello.protocolVersion) headers['mcp-protocol-version'] = hello.protocolVersion;
    await post({ method: 'notifications/initialized' }, SETUP_MS);
  } catch (error) {
    await close();
    throw error;
  }
  return { ask, close };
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
  const said = textOf(await ask('tools/call', WHICH_PROJECT, SETUP_MS));
  let folder: unknown;
  try {
    folder = (JSON.parse(said) as { returnValue?: unknown }).returnValue;
  } catch {
    // said below
  }
  if (typeof folder !== 'string' || !folder)
    throw new Refused(`The editor at ${url} did not say which project it has open. It said: ${said}`);
  const open = plainPath(folder);
  const given = plainPath(project);
  // The caller may give the project's .uproject file for its folder. The editor's answer is taken as it is.
  if (open === given || open === given.replace(/\/[^/]+\.uproject$/, '')) return;
  const hasDrive = (path: string) => /^[a-z]:/.test(path);
  // Windows reads such a path on the drive that the caller's shell is on, which this tool can't know.
  if (hasDrive(open) && !hasDrive(given))
    throw new Refused(`Give \`project\` with its drive letter. "${project}" has none, so it can't be compared with the editor's folder.`);
  throw new Refused(
    `The editor at ${url} is not yours: it has ${folder} open, and you gave ${project}. Use the address that your own editor's launcher printed, and leave this editor alone.`,
  );
}

/** Writes each picture into `folder` and returns a line for each: where it is, or why it is not there. */
async function savePictures($: EngineInterface, pictures: Picture[], folder: string): Promise<string[]> {
  // To the millisecond, so that two captures in one second keep both files.
  const stamp = new Date(await $.clock.now()).toISOString().replace(/[-:.Z]/g, '');
  const lines: string[] = [];
  for (const [index, picture] of pictures.entries()) {
    const file = `${folder.replace(/[\\/]+$/, '')}/${stamp}-${index + 1}.${PICTURE_FILES[picture.mimeType]}`;
    try {
      await $.fs.write(file, { base64: picture.data });
      lines.push(`Saved ${file}`);
    } catch (error) {
      lines.push(`Could not save ${file}: ${reason(error)}`);
    }
  }
  return lines;
}

/** What the caller reads of a result: its text and its pictures, and a word on anything this tool can't show. */
async function present($: EngineInterface, result: Result, saveIn: string | undefined) {
  const blocks = result.content ?? [];
  const isPicture = (block: Block): block is Picture =>
    block.type === 'image' && !!block.data && Object.hasOwn(PICTURE_FILES, block.mimeType ?? '');
  const pictures = blocks.filter(isPicture);
  const lines = [
    textOf(result),
    ...blocks
      .filter(block => block.type !== 'text' && !isPicture(block))
      .map(block => `The answer also holds a ${block.mimeType ?? block.type} block, which this tool can't show.`),
    ...(saveIn ? await savePictures($, pictures, saveIn) : []),
  ].filter(Boolean);
  // An answer with nothing to read is shown as it came, so that it is never taken for an empty success.
  // Pictures alone get a word too, so that no empty text goes out with them.
  const text = lines.join('\n') || (pictures.length ? 'The answer is a picture, with no words.' : JSON.stringify(result));
  if (result.isError) return { result: `Error: ${text}`, isError: true as const };
  if (!pictures.length) return { result: text };
  return {
    result: text,
    content: [
      { type: 'text', text },
      ...pictures.map(picture => ({
        type: 'image',
        source: { type: 'base64', media_type: picture.mimeType, data: picture.data },
      })),
    ],
  };
}

/** The tool's arguments as the model gave them, checked: nothing before this has held them to the schema's types. */
function readInput(given: Record<string, unknown>): Input {
  const { editor, project, name, arguments: toolArguments, save_images_in: saveIn } = given;
  if (typeof editor !== 'string' || typeof project !== 'string' || !project)
    throw new Refused("Give `editor`, your editor's MCP address, and `project`, your own checkout.");
  if (!LOCAL.test(editor))
    throw new Refused(`"${editor}" is not the address of an editor on this computer, such as http://127.0.0.1:25529/mcp`);
  // A path from somewhere else can't be compared with the folder that the editor names.
  if (!/^\s*([a-z]:)?[\\/]/i.test(project)) throw new Refused(`Give \`project\` as a full path. "${project}" is not one.`);
  if (name !== undefined && typeof name !== 'string') throw new Refused('`name` is the name of one tool.');
  if (saveIn !== undefined && typeof saveIn !== 'string') throw new Refused('`save_images_in` is a folder.');
  if (toolArguments !== undefined && !isObject(toolArguments)) throw new Refused('`arguments` is an object.');
  return { editor, project, name: name || undefined, arguments: toolArguments ?? {}, save_images_in: saveIn || undefined };
}

async function call($: EngineInterface, input: Input) {
  let editor: Editor | undefined;
  // Only once the caller's own request has gone out can the editor have acted on it.
  let wasSent = false;
  try {
    editor = await connect($, input.editor);
    await checkProject(editor.ask, input.editor, input.project);
    if (!input.name) return { result: JSON.stringify(await editor.ask('tools/list', {}, SETUP_MS), null, 1) };
    wasSent = true;
    const result = await editor.ask('tools/call', { name: input.name, arguments: input.arguments }, CALL_MS);
    return await present($, result, input.save_images_in);
  } catch (error) {
    if (error instanceof Refused) {
      if (!wasSent) throw new Refused(`${error.message} Nothing was called.`);
      throw error.mayHaveRun ? new Refused(`${error.message} ${MAY_HAVE_RUN}`) : error;
    }
    if (error instanceof NoAnswer) throw new Refused(unanswered(input.editor, error.message, wasSent));
    // Anything else is this tool's own failure, such as on an answer in a shape that it can't read.
    throw new Refused(`This tool failed: ${reason(error)}. ${wasSent ? MAY_HAVE_RUN : 'Nothing was called.'}`);
  } finally {
    await editor?.close();
  }
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    // runsCode: the editor's tools include one that runs Python.
    await $.tool.register({ name: 'unreal', description: DESCRIPTION, inputSchema: SCHEMA, isDeferred: false, runsCode: true });
    return next(e);
  });

  on('tool.run', { tool: TOOL }, async ($, e) => {
    try {
      return await call($, readInput(e));
    } catch (error) {
      if (error instanceof Refused) return { result: `Error: ${error.message}`, isError: true };
      throw error;
    }
  });
};
