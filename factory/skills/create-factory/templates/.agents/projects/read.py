"""Print the part of a process file on origin/main that one reader needs.

    git fetch -q origin +main:refs/remotes/origin/main && git show origin/main:.agents/projects/read.py | python3 - <role> [<tool>] [<file>]

Role: worker, coordinator or last-reviewer. Tool: claude or cursor. File: PROJECTS.md unless given.

In the file, a line `<!-- for: worker -->` starts text only that role or tool needs, and `<!-- /for -->`
ends it. Text in nested blocks is only for a reader that each of them names. Text in no block is for
everyone. When the marks are broken, or no tool is given, this prints more rather than hide a rule.
"""
import re
import subprocess
import sys

ROLES = ("worker", "coordinator", "last-reviewer")
TOOLS = ("claude", "cursor")
MARK = re.compile(r"\s*<!-- (?:for: (%s)|/for) -->\s*" % "|".join(ROLES + TOOLS))


def part(text, role, tool):
    """The reader's part of `text`, and each (heading, reader) left out of it. Raises ValueError on broken marks."""
    kept, left, open_blocks, heading = [], [], [], ""
    for number, line in enumerate(text.splitlines(), 1):
        mark = MARK.fullmatch(line)
        if mark and mark[1]:
            open_blocks.append(mark[1])
        elif mark:
            if not open_blocks:
                raise ValueError("line %d ends a block that none starts" % number)
            open_blocks.pop()
        elif re.search(r"<!--\s*/?\s*for\b", line):
            raise ValueError("line %d has a mark this script can't read" % number)
        else:
            if line.startswith("#"):
                heading = line.strip("# ")
            others = [r for r in open_blocks if r != role and not (r in TOOLS and tool in (None, r))]
            if not others:
                kept.append(line)
            elif (heading, others[0]) not in left:
                left.append((heading, others[0]))
    if open_blocks:
        raise ValueError("a block for %s never ends" % open_blocks[-1])
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip(), left


def main(args):
    role = args.pop(0) if args else ""
    if role not in ROLES:
        return "Name your role first: %s. Then your tool: %s." % (", ".join(ROLES), " or ".join(TOOLS))
    tool = args.pop(0) if args and args[0] in TOOLS else None
    path = args.pop(0) if args else "PROJECTS.md"
    if args:
        return "Not understood: %s" % " ".join(args)
    found = subprocess.run(["git", "rev-parse", "--verify", "origin/main:" + path], stdout=subprocess.PIPE)
    if found.returncode:
        return found.returncode
    version = found.stdout.decode().strip()  # read by it, so the version printed is the one of this text
    text = subprocess.check_output(["git", "cat-file", "blob", version]).decode("utf-8", errors="replace")
    try:
        body, left = part(text, role, tool)
    except ValueError as error:
        body, left = text.strip(), []
        print("%s: %s, so this is the whole file. Tell the coordinator." % (path, error), file=sys.stderr)
    body += "\n\n---\n%s, version %s." % (path, version)
    if left:
        named = "; ".join("%s (%s)" % each for each in left)
        body += (
            " This is your part of it. Left out, with who needs it: %s. If you do that work yourself, "
            "print that role's part too. Before you edit the file, read all of it." % named
        )
    sys.stdout.buffer.write((body + "\n").encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
