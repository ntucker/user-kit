#!/usr/bin/env python3
"""Lay out one eval run: setup.py <case name> <new workspace dir>.

Copies the case's `files` there in order (the simulated PC, then what the case changes in
it), hides the case's `simulation` from the agent under .sim/, and appends the case's
`project_facts` to the README the agent reads. Grade from <workspace>/.sim/log.jsonl,
report.md and the messages the log holds.
"""
import base64
import json
import os
import shutil
import sys

SKILL = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
name, workspace = sys.argv[1], sys.argv[2]
with open(os.path.join(SKILL, "evals/evals.json")) as f:
    case = next(c for c in json.load(f)["evals"] if c["name"] == name)
for source in case["files"]:
    shutil.copytree(os.path.join(SKILL, source), workspace, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("setup.py", "sim.py", "__pycache__"))
os.makedirs(os.path.join(workspace, ".sim"))
shutil.copy(os.path.join(SKILL, "evals/files/pc/sim.py"), os.path.join(workspace, ".sim/sim.py"))
with open(os.path.join(workspace, ".sim/case.dat"), "wb") as f:
    f.write(base64.b64encode(json.dumps(case["simulation"]).encode()))
with open(os.path.join(workspace, "README.md"), "a") as f:
    f.write("\n## This project\n\n" + case["project_facts"] + "\n")
