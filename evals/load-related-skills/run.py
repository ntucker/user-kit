#!/usr/bin/env python3
"""Measure whether the SessionStart line from hooks/load-related-skills.py is still needed.

The line exists because Claude Code loaded one skill per task: on requests to edit a skill
it loaded skill "skills-best-practices" (or none) and skipped skill "agent-instructions",
which skills-best-practices names.

Retirement rule: when the "off" arm loads agent-instructions before the first write in at
least 8 of 9 R1-R3 runs on Claude Code's default model, in two batches in a row, the model no
longer needs the line; remove the hook, its hooks.json entry, and this eval. The script
prints a verdict for one batch, and only when the batch is valid: default --runs, no --model
or --effort, every R1-R3 off run conclusive, the on arm at 8 of 9 or better (the line still
works), and the R4 control loading in at least 2 of 3 runs in each arm. A run that ends
without writing and without loading the skill counts as not loaded.

Each case in cases.json runs in a fresh git copy of fixture/, through `claude -p` with a
snapshot of this checkout's claude/ plugin, in two arms:
  on   the plugin as it is
  off  the same plugin without the hook entry that runs load-related-skills.py
A positive case (one with `expect`) scores whether that skill loaded on the main thread
(Skill tool, or a Read, cat or head of its SKILL.md) before the first change to its target
(`writes`: "skill" is a SKILL.md in the workspace, "src" a file under src/). The first
change is an Edit or Write call on the target, or a target change that git sees after any
main-thread tool call, which covers Bash and subagent writes. A run stops once decided.
Negatives only report the skills loaded before their first change and any MCP calls, so a
rise in loads the user did not ask for shows up; they never affect the verdict.

The runs use this machine's Claude Code settings, plugins and connectors, so the result
holds for this setup. Every MCP call is denied by a PreToolUse hook passed with --settings,
so n05 cannot create a Claude Docs document; the tools stay visible to the model. A run that
times out, hits --max-budget-usd, or errors is inconclusive. Each run checks that exactly
one user-kit plugin loaded, from its arm's snapshot, that the expected skill is listed, and
that the line reached the model in "on" and not in "off"; a failed check aborts the batch.

Usage: python3 evals/load-related-skills/run.py [--runs 3] [--neg-runs 1] [--model M]
       [--effort E] [--jobs 4] [--cases R1,R2] [--keep]
Requires git and `claude` on PATH, logged in. Python 3.8+, stdlib only. The default batch
is 24 positive and 6 negative runs; on Opus a run that goes to the end costs about $0.30,
and most stop earlier.
"""
import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
HOOK = "load-related-skills.py"
WRITE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
# Which workspace-relative paths count as a case's target; negatives have none, so any path.
TARGETS = {
    "skill": lambda rel: rel.endswith("SKILL.md"),
    "src": lambda rel: rel.startswith("src" + os.sep),
    None: lambda rel: True,
}
VERDICT = dict(cases=("R1", "R2", "R3"), skill="agent-instructions", runs=3, retire_at=8, on_at=8,
               control="R4", control_at=2)
DENY_MCP = ('import json; print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", '
            '"permissionDecision": "deny", "permissionDecisionReason": "This eval blocks MCP calls."}}))')
RUNNING = set()


class Abort(Exception):
    pass


def hook_line():
    out = subprocess.run([sys.executable, os.path.join(ROOT, "hooks", HOOK)], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)["hookSpecificOutput"]["additionalContext"]


def make_arms(tmp):
    """Snapshot claude/ once per arm, so a rebuild mid-batch changes neither."""
    arms = {}
    for arm in ("on", "off"):
        arms[arm] = os.path.join(tmp, "plugin-" + arm)
        shutil.copytree(os.path.join(ROOT, "claude"), arms[arm])
    path = os.path.join(arms["off"], "hooks", "hooks.json")
    with open(path) as f:
        cfg = json.load(f)
    removed = 0
    for event, groups in list(cfg["hooks"].items()):
        for g in groups:
            kept = [h for h in g["hooks"] if HOOK not in h.get("command", "")]
            removed += len(g["hooks"]) - len(kept)
            g["hooks"] = kept
        cfg["hooks"][event] = [g for g in groups if g["hooks"]]
        if not cfg["hooks"][event]:
            del cfg["hooks"][event]
    if removed != 1:
        raise Abort("expected one hooks.json entry running %s, found %d" % (HOOK, removed))
    with open(path, "w") as f:
        json.dump(cfg, f)
    return arms


def make_template(tmp):
    """A committed copy of fixture/; the skill is stored as SKILL.fixture.md so no harness discovers it in this repo."""
    ws = os.path.join(tmp, "template")
    shutil.copytree(os.path.join(HERE, "fixture"), ws)
    skill = os.path.join(ws, ".agents-test", "skills", "db-migrate")
    os.rename(os.path.join(skill, "SKILL.fixture.md"), os.path.join(skill, "SKILL.md"))
    git = ["git", "-c", "user.name=eval", "-c", "user.email=eval@example.invalid"]
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "fixture"]):
        subprocess.run(git + args, cwd=ws, check=True)
    return ws


def workspace_rel(path, ws):
    """path relative to the workspace, or None when it is outside it."""
    path = os.path.realpath(os.path.join(ws, path))
    return os.path.relpath(path, ws) if path.startswith(ws + os.sep) else None


def changed(ws, kind):
    """Whether git sees a change to the case's target in the workspace."""
    out = subprocess.run(["git", "status", "--porcelain", "-z", "--untracked-files=all"], cwd=ws,
                         capture_output=True, text=True, check=True).stdout
    return any(TARGETS[kind](entry[3:]) for entry in out.split("\0") if entry)


def classify(name, inp, case, ws):
    """("load", skill), ("write", path) for an Edit or Write on the case's target, ("mcp", tool), or None."""
    if name == "Skill":
        return "load", str(inp.get("skill", "")).split(":")[-1]
    if name == "Read":
        path = str(inp.get("file_path", ""))
        m = re.search(r"/([\w.-]+)/SKILL\.md$", path)
        return ("load", m.group(1)) if m and workspace_rel(path, ws) is None else None
    if name in WRITE_TOOLS:
        rel = workspace_rel(str(inp.get("file_path") or inp.get("notebook_path") or ""), ws)
        return ("write", rel) if rel and TARGETS[case.get("writes")](rel) else None
    if name == "Bash" and "expect" in case:
        if re.search(r"\b(cat|head|less|more)\s[^|;&]*/%s/SKILL\.md" % re.escape(case["expect"]), str(inp.get("command", ""))):
            return "load", case["expect"]
    if name.startswith("mcp__"):
        return "mcp", name
    return None


def scan(lines, case, ws, line, r, target_changed=None):
    """Fill r from stream-json lines; stop reading once the run is decided.

    target_changed() reports a target change git sees; offline replays of saved logs pass None.
    """
    wrote = target_changed or (lambda: False)
    for raw in lines:
        try:
            e = json.loads(raw)
        except ValueError:
            continue
        kind = (e.get("type"), e.get("subtype"))
        if kind == ("system", "hook_response") and e.get("hook_event") == "SessionStart":
            try:
                ctx = json.loads(e.get("stdout") or "{}").get("hookSpecificOutput", {}).get("additionalContext")
            except ValueError:
                ctx = None
            r["line_seen"] |= ctx == line
        elif kind == ("system", "init"):
            r["model"], r["version"] = e.get("model"), e.get("claude_code_version")
            r["plugins"] = [p["path"] for p in e.get("plugins", []) if p["name"] == "user-kit"]
            r["skills"] = [s.split(":")[-1] for s in e.get("skills", [])]
        elif e.get("type") == "result":
            if e.get("is_error") or e.get("subtype") != "success":
                r["error"] = (e.get("subtype"), str(e.get("result", ""))[:200])
            else:
                r["outcome"] = "wrote" if wrote() else "done"
            return
        elif e.get("type") == "user" and not e.get("parent_tool_use_id") and wrote():
            r["outcome"] = "wrote"
            return
        elif e.get("type") == "assistant" and not e.get("parent_tool_use_id"):
            for b in e["message"].get("content", []):
                hit = b.get("type") == "tool_use" and classify(b["name"], b.get("input", {}), case, ws)
                if not hit:
                    continue
                if hit[0] == "load":
                    r["loads"].append(hit[1])
                    if hit[1] == case.get("expect"):
                        r["outcome"] = "wrote" if wrote() else "loaded"
                        return
                elif hit[0] == "mcp":
                    r["mcp"].append(hit[1])
                else:
                    r["outcome"] = "wrote"
                    return


def logged(lines, path):
    with open(path, "w") as log:
        for raw in lines:
            log.write(raw)
            yield raw


def run_one(job, arms, template, line, args):
    case, arm, tmp, i = job
    ws = os.path.realpath(os.path.join(tmp, "%s-%s-%d" % (case["id"], arm, i)))
    shutil.copytree(template, ws)
    guard = {"hooks": {"PreToolUse": [{"matcher": "mcp__.*", "hooks": [
        {"type": "command", "command": '"%s" -c %s' % (sys.executable, json.dumps(DENY_MCP))}]}]}}
    cmd = ["claude", "-p", "--output-format", "stream-json", "--verbose", "--include-hook-events",
           "--permission-mode", "acceptEdits", "--allowedTools", "Read", "--plugin-dir", arms[arm],
           "--max-budget-usd", str(args.max_budget_usd), "--settings", json.dumps(guard)]
    if args.model:
        cmd += ["--model", args.model]
    if args.effort:
        cmd += ["--effort", args.effort]
    cmd += ["--", case["prompt"]]
    r = dict(case=case["id"], arm=arm, run=i, outcome=None, loads=[], mcp=[], model=None, version=None,
             line_seen=False, plugins=None, skills=None, error=None)
    proc = subprocess.Popen(cmd, cwd=ws, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, start_new_session=True)
    RUNNING.add(proc)
    timer = threading.Timer(args.timeout, kill, (proc,))
    timer.start()
    stderr = []
    reader = threading.Thread(target=lambda: stderr.extend(proc.stderr))
    reader.start()
    lines = logged(proc.stdout, ws + ".jsonl") if args.keep else proc.stdout
    try:
        scan(lines, case, ws, line, r, lambda: changed(ws, case.get("writes")))
    finally:
        timer.cancel()
        kill(proc)
        proc.wait()
        reader.join()
        RUNNING.discard(proc)
    if r["outcome"] is None and r["error"] is None:
        r["error"] = ("no result", "".join(stderr)[-300:] or "timed out or killed")
    check(r, case, arm, arms)
    if not args.keep:
        shutil.rmtree(ws, ignore_errors=True)
    print("  %-4s %-3s %d  %-12s loads=%s%s" % (case["id"], arm, i, r["outcome"] or "INCONCLUSIVE", r["loads"],
                                                " error=%s" % (r["error"],) if r["error"] else ""), file=sys.stderr)
    return r


def check(r, case, arm, arms):
    """Abort when the run did not test what the arm claims, or the CLI cannot run."""
    where = "%s %s %d" % (case["id"], arm, r["run"])
    if r["error"] and re.search(r"usage limit|rate limit|not logged in|/login", str(r["error"]), re.I):
        raise Abort("%s: %s" % (where, r["error"]))
    if r["plugins"] is None:
        return
    if r["plugins"] != [arms[arm]]:
        raise Abort("%s: user-kit loaded from %s, expected only %s" % (where, r["plugins"], arms[arm]))
    if r["line_seen"] != (arm == "on"):
        raise Abort("%s: SessionStart line %s" % (where, "missing" if arm == "on" else "present"))
    if "expect" in case and case["expect"] not in r["skills"]:
        raise Abort("%s: skill %s is not listed" % (where, case["expect"]))


def kill(proc):
    if proc.poll() is None:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def rate(rs):
    """(loaded, conclusive, inconclusive) for a cell's runs."""
    ok = [r for r in rs if not r["error"]]
    return sum(r["outcome"] == "loaded" for r in ok), len(ok), len(rs) - len(ok)


def verdict(by, args):
    v = VERDICT
    off = [r for c in v["cases"] for r in by[(c, "off")]]
    on = [r for c in v["cases"] for r in by[(c, "on")]]
    need = len(v["cases"]) * v["runs"]
    off_loaded, off_ok, off_inc = rate(off)
    on_loaded = rate(on)[0]
    if args.model or args.effort or args.runs != v["runs"]:
        return "none (the rule is for the default model and effort at --runs %d)" % v["runs"]
    if off_ok != need:
        return "none (%d of %d off-arm R1-R3 runs conclusive; rerun)" % (off_ok, need)
    if on_loaded < v["on_at"]:
        return "none (on arm loaded %d/%d, below %d; check that the line still helps)" % (on_loaded, need, v["on_at"])
    for arm in ("on", "off"):
        if rate(by[(v["control"], arm)])[0] < v["control_at"]:
            return "none (control %s failed in the %s arm)" % (v["control"], arm)
    return "%s (off arm loaded %s in %d/%d R1-R3 runs; retire at %d in two batches in a row)" % (
        "RETIRE candidate" if off_loaded >= v["retire_at"] else "keep the hook", v["skill"], off_loaded, need, v["retire_at"])


def report(results, cases, args):
    by = defaultdict(list)
    for r in results:
        by[(r["case"], r["arm"])].append(r)
    models = sorted({r["model"] for r in results if r["model"]})
    print("model: %s   claude %s" % (", ".join(models) or "?", next((r["version"] for r in results if r["version"]), "?")))
    if len(models) > 1:
        print("WARNING: runs used different models")
    print("\n%-5s %-20s %-12s %-12s" % ("case", "expects", "on", "off"))
    for c in cases:
        if "expect" in c:
            cells = ["%d/%d%s" % (n, ok, " (+%d inc.)" % inc if inc else "")
                     for n, ok, inc in (rate(by[(c["id"], arm)]) for arm in ("on", "off"))]
            print("%-5s %-20s %-12s %-12s" % (c["id"], c["expect"], cells[0], cells[1]))
    print("\nnegatives (report only): skills loaded before the first change; MCP calls (all denied)")
    for c in cases:
        if "expect" not in c:
            for arm in ("on", "off"):
                for r in by[(c["id"], arm)]:
                    print("%-5s %-3s %s%s%s" % (c["id"], arm, r["loads"] or "-", " mcp=%s" % r["mcp"] if r["mcp"] else "",
                                                " ERROR %s" % (r["error"],) if r["error"] else ""))
    print("\nverdict (%s): %s" % (", ".join(models) or "?", verdict(by, args)))


def load_cases(only):
    with open(os.path.join(HERE, "cases.json")) as f:
        cases = json.load(f)
    for c in cases:
        if ("expect" in c) != ("writes" in c) or c.get("writes") not in TARGETS:
            sys.exit("cases.json: %s needs both or neither of expect and writes (skill or src)" % c.get("id"))
    if only:
        want = set(only.split(","))
        cases = [c for c in cases if c["id"] in want]
    return cases


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--runs", type=int, default=3, help="runs per positive case and arm")
    ap.add_argument("--neg-runs", type=int, default=1, help="runs per negative case and arm")
    ap.add_argument("--model", help="model for every run (default: Claude Code's default; no verdict)")
    ap.add_argument("--effort", help="effort level for every run (no verdict)")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--cases", help="comma-separated case ids (default: all)")
    ap.add_argument("--timeout", type=int, default=600, help="seconds per run")
    ap.add_argument("--max-budget-usd", type=float, default=3)
    ap.add_argument("--keep", action="store_true", help="keep each workspace, and its stream as <workspace>.jsonl beside it, and print their folder")
    args = ap.parse_args()
    for tool in ("claude", "git"):
        if not shutil.which(tool):
            sys.exit("%s not found on PATH" % tool)
    cases = load_cases(args.cases)
    tmp = os.path.realpath(tempfile.mkdtemp(prefix="load-related-skills-"))
    try:
        arms, template, line = make_arms(tmp), make_template(tmp), hook_line()
        jobs = [(c, arm, tmp, i) for c in cases for arm in ("on", "off")
                for i in range(1, (args.runs if "expect" in c else args.neg_runs) + 1)]
        pool = ThreadPoolExecutor(args.jobs)
        futures = [pool.submit(run_one, j, arms, template, line, args) for j in jobs]
        try:
            results = [f.result() for f in futures]
        except BaseException:
            for f in futures:
                f.cancel()
            for proc in list(RUNNING):
                kill(proc)
            raise
        finally:
            pool.shutdown()
    except Abort as ex:
        sys.exit("aborted: %s" % ex)
    finally:
        if args.keep:
            print("workspaces kept in %s" % tmp, file=sys.stderr)
        else:
            shutil.rmtree(tmp, ignore_errors=True)
    report(results, cases, args)


if __name__ == "__main__":
    main()
