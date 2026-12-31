"""Runs the installed command as real processes, as sessions on one computer do."""

import importlib.util
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

SOURCE = Path(__file__).parents[1] / "scripts" / "computer.py"
PY = sys.executable


class ComputerTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name) / "home"
        self.env = {**os.environ, "COMPUTER_HOME": str(self.home), "COMPUTER_POLL_SECONDS": "0.1", "COMPUTER_ASK_SECONDS": "0.2", "COMPUTER_CLOSE_SECONDS": "1", "COMPUTER_FAKE_GPU": "32000,30000,0"}
        self.env.pop("COMPUTER_JOB", None)
        done = subprocess.run([PY, SOURCE, "setup", "--yes", "--type", "gpu=1/1", "--type", "phone=1/1"], env=self.env, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        # the machine that runs the tests may have little memory: only the GPU, which is pretended, is scarce
        self.configure(graceMinutes=0.02, kinds={kind: {"memoryMiB": 1} for kind in ("headless", "picture", "editor")})

    def configure(self, kinds=None, **values):
        path = self.home / "computer.json"
        now = json.loads(path.read_text())
        for kind, each in (kinds or {}).items():
            now.setdefault("kinds", {}).setdefault(kind, {}).update(each)
        path.write_text(json.dumps({**now, **values}))

    def start(self, *args):
        process = subprocess.Popen([PY, self.home / "computer.py", *map(str, args)], env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

        def close():
            process.terminate()  # which ends its job too
            process.communicate()

        self.addCleanup(close)
        return process

    def call(self, *args, code=0):
        process = self.start(*args)
        out, err = process.communicate(timeout=30)
        self.assertEqual(process.returncode, code, out + err)
        return out + err

    def session(self):
        process = subprocess.Popen([PY, "-c", "import time; time.sleep(60)"])
        self.addCleanup(lambda: (process.kill(), process.wait()))
        return process

    def gate(self, item, needs, session):
        return self.start("gate", item, "--needs", needs, "--session-pid", session.pid)

    def state(self):
        return json.loads(self.start("status", "--json").communicate(timeout=30)[0])

    def until(self, check, seconds=10):
        end = time.time() + seconds
        while time.time() < end:
            if check():
                return
            time.sleep(0.05)
        self.fail("it never happened")

    def held(self):
        return sorted(p["item"] for p in self.state()["places"])

    def waiting(self):
        return [t["item"] for t in self.state()["waiting"]]

    # --- places

    def test_one_place_goes_to_one_item_in_order(self):
        a, b, c = self.session(), self.session(), self.session()
        self.assertIn("go ahead", self.gate("game/1", "gpu", a).communicate(timeout=10)[0])
        second = self.gate("game/2", "gpu", b)
        self.until(lambda: self.waiting() == ["game/2"])
        third = self.gate("other/1", "gpu", c)
        self.until(lambda: self.waiting() == ["game/2", "other/1"])
        self.call("release", "game/1")
        second.communicate(timeout=10)
        self.assertEqual(self.held(), ["game/2"])
        self.assertIsNone(third.poll())

    def test_a_waiting_item_passes_an_earlier_one_only_if_they_share_no_type(self):
        self.gate("g/1", "gpu", self.session()).communicate(timeout=10)
        self.gate("g/2", "gpu,phone", self.session())
        self.until(lambda: self.waiting() == ["g/2"])
        phone = self.gate("g/3", "phone", self.session())
        self.until(lambda: self.waiting() == ["g/2", "g/3"])
        time.sleep(0.5)
        self.assertIsNone(phone.poll(), "it took the phone the earlier item waits for")
        self.configure(types={"gpu": {"inUse": 1, "away": 1}, "phone": {"inUse": 1, "away": 1}, "mic": {"inUse": 1, "away": 1}})
        self.assertIn("go ahead", self.gate("g/4", "mic", self.session()).communicate(timeout=10)[0])

    def test_needing_more_gives_everything_back_first(self):
        a, b = self.session(), self.session()
        self.gate("g/1", "gpu", a).communicate(timeout=10)
        self.gate("g/2", "phone", b).communicate(timeout=10)
        more = self.gate("g/1", "gpu,phone", a)
        self.until(lambda: self.held() == ["g/2"] and self.waiting() == ["g/1"])
        # the other way round would deadlock if either kept what it had
        self.assertIn("go ahead", self.gate("g/2", "phone", b).communicate(timeout=10)[0])
        self.call("release", "g/2")
        more.communicate(timeout=10)
        self.assertEqual(self.held(), ["g/1"])

    def test_gate_again_is_harmless_and_moves_the_place_to_the_new_session(self):
        old, new = self.session(), self.session()
        self.gate("g/1", "gpu", old).communicate(timeout=10)
        self.gate("g/1", "gpu", new).communicate(timeout=10)
        old.kill(), old.wait()
        time.sleep(2)
        self.assertEqual(self.held(), ["g/1"])

    def test_a_dead_session_loses_its_place_after_the_grace_time(self):
        dead = self.session()
        self.gate("g/1", "gpu", dead).communicate(timeout=10)
        waiter = self.gate("g/2", "gpu", self.session())
        dead.kill(), dead.wait()
        self.assertIn("go ahead", waiter.communicate(timeout=15)[0])

    def test_a_waiting_item_whose_session_died_gets_no_place(self):
        self.gate("g/1", "gpu", self.session()).communicate(timeout=10)
        dead = self.session()
        self.configure(graceMinutes=5)
        waiter = self.gate("g/2", "gpu", dead)
        self.until(lambda: self.waiting() == ["g/2"])
        dead.kill(), dead.wait()
        self.call("release", "g/1")
        time.sleep(0.5)
        self.assertEqual(self.held(), [])
        self.configure(graceMinutes=0.01)
        self.assertEqual(waiter.wait(timeout=10), 2)

    def test_a_cut_off_gate_command_keeps_its_turn(self):
        self.configure(graceMinutes=5)
        self.gate("g/1", "gpu", self.session()).communicate(timeout=10)
        session = self.session()
        cut = self.gate("g/2", "gpu", session)
        self.until(lambda: self.waiting() == ["g/2"])
        later = self.gate("g/3", "gpu", self.session())
        self.until(lambda: self.waiting() == ["g/2", "g/3"])
        cut.kill(), cut.wait()
        self.call("release", "g/1")
        time.sleep(0.5)
        self.assertEqual(self.held(), [], "the later item took the turn")
        again = self.gate("g/2", "gpu", session)
        again.communicate(timeout=10)
        self.assertEqual(self.held(), ["g/2"])
        self.assertIsNone(later.poll())

    def test_computer_and_files_need_no_place_and_unknown_types_are_refused(self):
        self.assertIn("needs no place", self.call("gate", "g/1", "--needs", "computer,file:Content/Main.umap"))
        self.assertIn("no type 'gpus'", self.call("gate", "g/1", "--needs", "gpus", code=2))
        self.assertIn("<project>/<number>", self.call("gate", "41", "--needs", "gpu", code=2))

    # --- jobs

    def job(self, kind, code, *options):
        return self.start("run", "--kind", kind, *options, "--", PY, "-c", code)

    def test_passes_the_exit_code_and_output_through(self):
        process = self.job("other", "print('hello'); raise SystemExit(7)")
        out, _ = process.communicate(timeout=10)
        self.assertEqual((out.strip(), process.returncode), ("hello", 7))
        self.assertEqual(json.loads((self.home / "jobs.jsonl").read_text())["exit"], 7)
        self.assertEqual(self.state()["jobs"], [])

    def test_two_compiles_never_overlap_and_other_work_passes(self):
        mark = Path(self.home) / "mark"
        code = f"import os,time; p={str(mark)!r}; assert not os.path.exists(p); open(p,'w').close(); time.sleep(.6); os.remove(p)"
        jobs = [self.job("compile", code) for _ in range(3)]
        self.assertEqual(self.job("other", "pass").wait(timeout=5), 0)
        for each in jobs:
            _, err = each.communicate(timeout=20)
            self.assertEqual(each.returncode, 0, err)

    def test_one_changed_setting_of_a_kind_keeps_the_others(self):
        self.configure(kinds={"compile": {"memoryMiB": 1}})
        self.job("compile", "import time; time.sleep(30)")
        self.until(lambda: len(self.state()["jobs"]) == 1)
        self.job("compile", "pass")
        self.until(lambda: len(self.state()["queue"]) == 1)
        self.configure(kinds={"compile": {"memoryMiB": -1}})
        self.assertIn("negative", self.call("status", code=2))

    def test_other_programs_memory_counts_beside_what_jobs_may_still_take(self):
        self.env["COMPUTER_FAKE_GPU"] = "24000,16000,0"  # 8000 used by other programs
        self.job("picture", "import time; time.sleep(30)", "--memory-mib", 1, "--gpu-mib", 12000)
        self.until(lambda: len(self.state()["jobs"]) == 1)
        path = self.home / "state.json"
        state = json.loads(path.read_text())
        state["jobs"][0]["since"] -= 1000  # no longer young, and it took only 2000 of its 12000 so far
        path.write_text(json.dumps(state))
        self.env["COMPUTER_FAKE_GPU"] = "24000,14000,0"
        self.job("picture", "pass", "--memory-mib", 1, "--gpu-mib", 8000)
        self.until(lambda: len(self.state()["queue"]) == 1)

    def test_a_gpu_that_cannot_be_read_holds_a_render_back(self):
        self.env["COMPUTER_FAKE_GPU"] = "none"
        job = self.job("picture", "pass", "--memory-mib", 1, "--gpu-mib", 100)
        self.until(lambda: len(self.state()["queue"]) == 1)
        time.sleep(0.5)
        self.assertIsNone(job.poll())
        self.configure(watchGpu=False)
        self.assertEqual(job.wait(timeout=10), 0)

    def test_gpu_memory_admits_what_fits(self):
        wait = "import time; time.sleep(30)"
        options = ("--memory-mib", 1, "--gpu-mib", 13000)
        for _ in range(2):
            self.job("picture", wait, *options)
        self.until(lambda: len(self.state()["jobs"]) == 2)
        self.job("picture", wait, *options)
        self.until(lambda: len(self.state()["queue"]) == 1)
        time.sleep(0.5)
        self.assertEqual(len(self.state()["jobs"]), 2)
        self.assertIn("never fits", self.call("run", "--kind", "picture", "--gpu-mib", 40000, "--memory-mib", 1, "--", PY, "-c", "pass", code=2))

    def test_a_whole_computer_job_waits_for_others_and_holds_new_ones_back(self):
        self.job("other", "import time; time.sleep(1.5)")
        self.until(lambda: len(self.state()["jobs"]) == 1)
        whole = self.job("measure", "import time; time.sleep(1)")
        self.until(lambda: len(self.state()["queue"]) == 1)
        late = self.job("other", "pass")
        self.until(lambda: [j["kind"] for j in self.state()["jobs"]] == ["measure"])
        self.assertIsNone(late.poll())
        self.assertEqual(whole.wait(timeout=10), 0)
        self.assertEqual(late.wait(timeout=10), 0)

    def test_a_dead_runner_takes_its_children_along(self):
        mark = Path(self.home) / "pid"
        process = self.job("compile", f"import os,time; open({str(mark)!r},'w').write(str(os.getpid())); time.sleep(60)")
        self.until(lambda: mark.exists() and mark.read_text() and self.state()["jobs"][0].get("child"))
        process.kill(), process.wait()
        self.until(lambda: self.state()["jobs"] == [])
        self.until(lambda: not running(int(mark.read_text())))

    def test_an_unused_editor_closes_for_a_job_that_needs_its_memory_and_a_busy_one_stays(self):
        stop, busy = Path(self.home) / "stop", Path(self.home) / "busy"
        busy.touch()
        editor = f"import os,time\nwhile not os.path.exists({str(stop)!r}): time.sleep(.05)"
        reclaim = [PY, "-c", f"import os,sys\nif os.path.exists({str(busy)!r}): sys.exit(1)\nopen({str(stop)!r},'w').close()"]
        self.job("editor", editor, "--memory-mib", 1, "--gpu-mib", 20000, "--reclaim", json.dumps(reclaim))
        self.until(lambda: len(self.state()["jobs"]) == 1)
        capture = self.job("picture", "pass", "--memory-mib", 1, "--gpu-mib", 20000)
        time.sleep(1)
        self.assertIsNone(capture.poll())
        self.assertFalse(stop.exists())
        busy.unlink()
        self.assertEqual(capture.wait(timeout=10), 0)

    def test_an_editor_that_waits_is_cancelled_by_release_and_one_without_the_scarce_thing_stays(self):
        reclaim = json.dumps([PY, "-c", "raise SystemExit(0)"])
        self.job("picture", "import time; time.sleep(30)", "--memory-mib", 1, "--gpu-mib", 25000)
        self.job("editor", "import time; time.sleep(30)", "--memory-mib", 1, "--gpu-mib", 0, "--reclaim", reclaim)
        self.until(lambda: len(self.state()["jobs"]) == 2)
        waiting = self.job("editor", "pass", "--memory-mib", 1, "--gpu-mib", 20000, "--item", "g/1", "--reclaim", reclaim)
        self.until(lambda: len(self.state()["queue"]) == 1)
        time.sleep(0.5)
        self.assertFalse(any("asked" in j for j in self.state()["jobs"]))
        self.call("release", "g/1")
        self.assertEqual(waiting.wait(timeout=10), 2)

    def test_what_a_killed_command_started_ends_too(self):
        mark = Path(self.home) / "pid"
        code = f"import os,subprocess,sys,time; p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']); open({str(mark)!r},'w').write(str(p.pid)); time.sleep(.2); os.abort()"
        ended = self.job("compile", code).wait(timeout=20)
        self.assertEqual(ended, ended if os.name == "nt" and ended else 128 + signal.SIGABRT)
        self.until(lambda: not running(int(mark.read_text())))

    def test_a_replaced_request_does_not_pass_with_the_new_ones_places(self):
        self.gate("g/0", "gpu", self.session()).communicate(timeout=10)
        session = self.session()
        old = self.gate("g/1", "gpu", session)
        self.until(lambda: self.waiting() == ["g/1"])
        self.gate("g/1", "phone", session).communicate(timeout=10)
        self.assertEqual(old.wait(timeout=10), 2)

    def test_a_request_without_a_place_replaces_the_one_before(self):
        self.gate("g/0", "gpu", self.session()).communicate(timeout=10)
        old = self.gate("g/1", "gpu", self.session())
        self.until(lambda: self.waiting() == ["g/1"])
        self.gate("g/1", "computer,file:Map", self.session()).communicate(timeout=10)
        self.call("release", "g/0")
        self.assertEqual(old.wait(timeout=10), 2)

    def test_an_editor_that_ends_anyway_spares_the_others(self):
        self.configure(graceMinutes=0)
        asked, session = Path(self.home) / "asked", self.session()
        editor = ("editor", "import time; time.sleep(60)", "--memory-mib", 1, "--gpu-mib", 6000)
        self.job(*editor, "--session-pid", session.pid, "--reclaim", json.dumps([PY, "-c", "import time; time.sleep(1)"]))
        self.until(lambda: len(self.state()["jobs"]) == 1)
        self.job(*editor, "--reclaim", json.dumps([PY, "-c", f"open({str(asked)!r}, 'w')"]))
        self.until(lambda: len(self.state()["jobs"]) == 2)
        session.kill(), session.wait()
        picture = self.job("picture", "pass", "--memory-mib", 1, "--gpu-mib", 17000)
        self.assertEqual(picture.wait(timeout=20), 0)
        self.assertFalse(asked.exists())

    def test_malformed_calls_are_refused(self):
        for options in (("--reclaim", "[1]"), ("--reclaim", "{"), ("--memory-mib", "-5")):
            self.assertIn("computer:", self.call("run", "--kind", "other", *options, "--", PY, "-c", "pass", code=2))
        gone = self.session()
        gone.kill(), gone.wait()
        self.assertIn("not running", self.call("gate", "g/1", "--needs", "gpu", "--session-pid", gone.pid, code=2))

    def test_status_ends_the_editor_of_a_dead_session(self):
        session = self.session()
        process = self.job("editor", "import time; time.sleep(60)", "--memory-mib", 1, "--gpu-mib", 1, "--session-pid", session.pid, "--reclaim", json.dumps([PY, "-c", "raise SystemExit(1)"]))
        self.until(lambda: len(self.state()["jobs"]) == 1)
        session.kill(), session.wait()
        self.until(lambda: not self.state()["jobs"], 20)
        process.wait(timeout=10)

    def test_an_editor_must_say_how_it_closes_early(self):
        self.call("run", "--kind", "editor", "--", PY, "-c", "pass", code=2)

    def test_a_job_outside_a_measurement_asks_nothing_inside_it_to_close(self):
        mark = Path(self.home) / "asked"
        reclaim = json.dumps([PY, "-c", f"open({str(mark)!r}, 'w')"])
        measure = self.job("measure", self.nested("editor", "import time; time.sleep(1.5)", "--memory-mib", "1", "--gpu-mib", "1", "--reclaim", reclaim))
        self.until(lambda: len(self.state()["jobs"]) == 2)
        self.assertEqual(self.job("compile", "pass").wait(timeout=20), 0)
        self.assertEqual(measure.wait(timeout=10), 0)
        self.assertFalse(mark.exists())

    def test_an_editor_that_uses_another_jobs_memory_is_not_asked_to_close(self):
        mark = Path(self.home) / "asked"
        reclaim = json.dumps([PY, "-c", f"open({str(mark)!r}, 'w')"])
        outer = self.job("headless", self.nested("editor", "import time; time.sleep(1.5)", "--memory-mib", "1", "--gpu-mib", "6000", "--reclaim", reclaim), "--gpu-mib", 20000)
        self.until(lambda: len(self.state()["jobs"]) == 2)
        self.assertEqual(self.job("picture", "pass", "--gpu-mib", 12000).wait(timeout=20), 0)
        self.assertEqual(outer.wait(timeout=10), 0)
        self.assertFalse(mark.exists())

    def test_jobs_inside_one_job_close_for_each_other(self):
        stop = str(Path(self.home) / "stop")
        reclaim = json.dumps([PY, "-c", f"open({stop!r}, 'w')"])
        editor = [PY, str(self.home / "computer.py"), "run", "--kind", "editor", "--gpu-mib", "6000", "--reclaim", reclaim, "--", PY, "-c", f"import os,time\nwhile not os.path.exists({stop!r}): time.sleep(.05)"]
        picture = self.nested("picture", "pass", "--gpu-mib", "10240")
        outer = self.job("headless", f"import subprocess,time; subprocess.Popen({editor!r}); time.sleep(1); {picture}", "--gpu-mib", 15000)
        self.assertEqual(outer.wait(timeout=20), 0)

    def test_an_editor_that_has_not_answered_is_not_asked_again(self):
        asked = Path(self.home) / "asked"
        reclaim = json.dumps([PY, "-c", f"import time; open({str(asked)!r}, 'a').write('x'); time.sleep(3)"])
        self.job("editor", "import time; time.sleep(30)", "--gpu-mib", 1, "--reclaim", reclaim)
        self.until(lambda: len(self.state()["jobs"]) == 1)
        for _ in range(2):
            self.job("measure", "pass")
        self.until(asked.exists)
        time.sleep(1.5)
        self.assertEqual(asked.read_text(), "x")

    def test_a_waiting_editor_whose_session_ended_never_opens(self):
        session = self.session()
        block = self.job("other", "import time; time.sleep(60)", "--gpu-mib", 25000)
        self.until(lambda: len(self.state()["jobs"]) == 1)
        editor = self.job("editor", "pass", "--gpu-mib", 9000, "--session-pid", session.pid, "--reclaim", '["x"]')
        self.until(lambda: len(self.state()["queue"]) == 1)
        session.kill(), session.wait()
        self.assertEqual(editor.wait(timeout=10), 2)
        self.assertIsNone(block.poll())

    def test_a_session_that_takes_an_item_over_keeps_the_editor_about_to_be_ended(self):
        old, new = self.session(), self.session()
        mark = Path(self.home) / "asked"
        reclaim = json.dumps([PY, "-c", f"import time; open({str(mark)!r}, 'w'); time.sleep(1.5); raise SystemExit(1)"])
        editor = self.job("editor", "import time; time.sleep(60)", "--memory-mib", 1, "--gpu-mib", 1, "--item", "g/1", "--session-pid", old.pid, "--reclaim", reclaim)
        self.until(lambda: len(self.state()["jobs"]) == 1)
        old.kill(), old.wait()
        self.state()
        time.sleep(1.5)  # past the grace time
        ending = self.start("status")
        self.until(mark.exists)
        self.gate("g/1", "gpu", new).communicate(timeout=10)
        ending.communicate(timeout=20)
        self.assertIsNone(editor.poll())
        third = self.session()
        self.gate("g/1", "computer", third).communicate(timeout=10)
        self.assertEqual(self.state()["jobs"][0]["session"]["pid"], third.pid, "also when it needs no place")

    def test_an_editor_that_waits_is_taken_over_under_the_name_of_its_script(self):
        block, old, new, script = (self.session() for _ in range(4))
        ticket = self.begin("compile", block).communicate(timeout=10)[0].strip()
        waits = self.begin("editor", script, "--takes", "compiler", "--item", "g/1", "--session-pid", old.pid, "--reclaim", '["x"]')
        self.until(lambda: len(self.state()["queue"]) == 1)
        self.assertIn(f"process {script.pid} belongs", self.call("gate", "g/1", "--needs", "computer", "--session-pid", new.pid))
        self.call("end", ticket)
        self.assertEqual(waits.wait(timeout=10), 0)
        self.assertEqual(self.state()["jobs"][0]["session"]["pid"], new.pid)

    def test_an_editor_that_is_closing_is_not_taken_over(self):
        old, new, script = self.session(), self.session(), self.session()
        self.env["COMPUTER_CLOSE_SECONDS"] = "20"
        asked, go = Path(self.home) / "asked", Path(self.home) / "go"
        reclaim = json.dumps([PY, "-c", f"import os,time\nopen({str(asked)!r}, 'w').close()\nwhile os.path.exists({str(asked)!r}) and not os.path.exists({str(go)!r}): time.sleep(.05)"])
        self.call("begin", "--kind", "editor", "--item", "g/1", "--process", script.pid, "--session-pid", old.pid, "--reclaim", reclaim)
        self.assertIn(f"process {script.pid} belongs", self.call("gate", "g/1", "--needs", "computer", "--session-pid", old.pid))
        old.kill(), old.wait()
        self.call("status")
        time.sleep(1.5)
        status = self.start("status")
        self.until(asked.exists)
        for needs in ("computer", "gpu"):
            gate = self.gate("g/1", needs, new)
            time.sleep(0.5)
            self.assertIsNone(gate.poll())
            if needs == "computer":
                gate.kill()
        go.touch()
        time.sleep(1)
        self.assertIsNone(gate.poll(), "it agreed and has yet to close")
        script.kill(), script.wait()
        out, err = gate.communicate(timeout=10)
        self.assertIn("is closing", err)
        self.assertNotIn("belongs", out)
        self.assertEqual((gate.returncode, status.wait(timeout=10), self.state()["jobs"]), (0, 0, []))

    def closing_editor(self):
        """An editor whose session is gone, and the `status` that is asking it to close. It agrees once `go` is there."""
        old, script, asked, go = self.session(), self.session(), Path(self.home) / "asked", Path(self.home) / "go"
        self.env["COMPUTER_CLOSE_SECONDS"] = "20"
        # `released` is refused at once
        reclaim = f"import os,time\nif os.environ['COMPUTER_RECLAIM'] == 'released': raise SystemExit(1)\nopen({str(asked)!r}, 'w').close()\nwhile os.path.exists({str(asked)!r}) and not os.path.exists({str(go)!r}): time.sleep(.05)"
        self.call("begin", "--kind", "editor", "--item", "g/1", "--process", script.pid, "--session-pid", old.pid, "--reclaim", json.dumps([PY, "-c", reclaim]))
        old.kill(), old.wait()
        self.call("status")
        time.sleep(1.5)
        status = self.start("status")
        self.until(asked.exists)
        return script, status, go

    def test_a_release_cancels_a_gate_that_waits_for_the_editor_to_close(self):
        script, status, go = self.closing_editor()
        gate = self.gate("g/1", "gpu", self.session())
        self.until(lambda: self.state()["waiting"])
        self.start("release", "g/1")
        self.assertIn("released", gate.communicate(timeout=10)[1])
        go.touch()
        script.kill(), script.wait()
        self.assertEqual((gate.returncode, status.wait(timeout=10), self.state()["places"]), (2, 0, []))

    def test_an_editor_is_not_taken_over_because_the_closing_command_was_cut_off(self):
        script, status, go = self.closing_editor()
        status.kill(), status.wait()
        gate = self.gate("g/1", "computer", self.session())
        time.sleep(1)
        self.assertIsNone(gate.poll())
        script.kill(), script.wait()
        self.assertNotIn("belongs", gate.communicate(timeout=10)[0])
        go.touch()

    def test_a_gate_after_a_release_keeps_the_editor(self):
        self.env["COMPUTER_CLOSE_SECONDS"] = "4"
        session = self.session()
        options = "--memory-mib", 1, "--gpu-mib", 1, "--item", "g/1", "--session-pid", session.pid, "--reclaim", json.dumps([PY, "-c", "raise SystemExit(1)"])
        editor = self.job("editor", "import time; time.sleep(60)", *options)
        self.until(lambda: len(self.state()["jobs"]) == 1)
        release = self.start("release", "g/1")
        self.until(lambda: self.state()["jobs"][0].get("answer"))
        self.assertIn("belongs", self.call("gate", "g/1", "--needs", "computer", "--session-pid", session.pid))
        self.assertEqual(release.wait(timeout=15), 0)
        self.assertIsNone(editor.poll())

    def test_a_release_closes_what_refused_another_reason(self):
        session, script, reasons = self.session(), self.session(), Path(self.home) / "reasons"
        reclaim = f"import os,time\nwhy = os.environ['COMPUTER_RECLAIM']\nopen({str(reasons)!r}, 'a').write(why + ' ')\ntime.sleep(1.5)\nraise SystemExit(why != 'released')"
        self.call("begin", "--kind", "editor", "--item", "g/1", "--process", script.pid, "--session-pid", session.pid, "--reclaim", json.dumps([PY, "-c", reclaim]))
        session.kill(), session.wait()
        self.call("status")
        time.sleep(1.5)
        status = self.start("status")
        self.until(reasons.exists)
        self.call("release", "g/1")
        status.wait(timeout=10)
        self.assertEqual(reasons.read_text(), "session-gone released ")

    def test_a_second_close_waits_for_the_request_of_a_command_that_was_cut_off(self):
        script, status, go = self.closing_editor()
        status.kill(), status.wait()
        self.start("release", "g/1")  # which the editor would refuse at once
        time.sleep(1)
        gate = self.gate("g/1", "computer", self.session())
        time.sleep(1)
        self.assertIsNone(gate.poll())
        go.touch()
        script.kill(), script.wait()
        self.assertNotIn("belongs", gate.communicate(timeout=10)[0])

    def test_a_session_that_ends_during_the_wait_takes_no_job_over(self):
        self.end_a_session_while_it_waits("computer")

    def test_a_session_that_ends_during_the_wait_takes_no_place_over(self):
        self.end_a_session_while_it_waits("gpu")

    def end_a_session_while_it_waits(self, needs):
        owner, script, late, asked, go = self.session(), self.session(), self.session(), Path(self.home) / "asked", Path(self.home) / "go"
        reclaim = f"import os,time\nopen({str(asked)!r}, 'w').close()\nwhile os.path.exists({str(asked)!r}) and not os.path.exists({str(go)!r}): time.sleep(.05)\nraise SystemExit(1)"
        self.gate("g/1", "gpu", owner).communicate(timeout=10)
        self.call("begin", "--kind", "editor", "--item", "g/1", "--gpu-mib", 25000, "--process", script.pid, "--session-pid", owner.pid, "--reclaim", json.dumps([PY, "-c", reclaim]))
        self.job("picture", "pass", "--gpu-mib", 25000)
        self.until(asked.exists)
        gate = self.gate("g/1", needs, late)
        self.until(lambda: self.state()["waiting"])
        late.kill(), late.wait()
        go.touch()
        self.assertIn("ended while", gate.communicate(timeout=10)[1])
        now = self.state()
        self.assertEqual(gate.returncode, 2)
        self.assertEqual({each["session"]["pid"] for each in now["jobs"] + now["places"]}, {owner.pid})

    def test_a_job_counts_as_asked_only_once_it_is_asked(self):
        gone, asked, go = self.session(), Path(self.home) / "asked", Path(self.home) / "go"
        slow = f"import os,time\nopen({str(asked)!r}, 'w').close()\nwhile os.path.exists({str(asked)!r}) and not os.path.exists({str(go)!r}): time.sleep(.05)\nraise SystemExit(1)"
        for item, session, reclaim in (("g/1", gone, slow), ("g/2", self.session(), "raise SystemExit(1)")):
            self.call("begin", "--kind", "editor", "--item", item, "--process", self.session().pid, "--session-pid", session.pid, "--reclaim", json.dumps([PY, "-c", reclaim]))
        gone.kill(), gone.wait()
        self.call("status")
        time.sleep(1.5)
        self.job("measure", "pass")
        self.until(asked.exists)
        self.assertNotIn("asked", self.state()["jobs"][1])
        go.touch()
        self.until(lambda: "asked" in self.state()["jobs"][1])

    def test_a_program_that_got_the_id_of_a_dead_job_is_not_ended(self):
        editor = self.job("editor", "import time; time.sleep(60)", "--item", "g/1", "--reclaim", json.dumps([PY, "-c", "raise SystemExit(1)"]))
        self.until(lambda: len(self.state()["jobs"]) == 1)
        other = self.session()
        with mock.patch.dict(os.environ, self.env):
            computer = self.installed()

        def sleep(seconds):
            """While this close waits for the job, another one starts. Before that one is done, the job dies and its id goes to a new program."""
            with computer.state() as now:
                job = now["jobs"][0]
                if seconds == computer.POLL:
                    job["runner"]["started"] -= 1
                    job.pop("closer", None)
                else:
                    job["closer"] = computer.me(other.pid)
            real(seconds)

        real = time.sleep
        with mock.patch.object(computer.time, "sleep", side_effect=sleep):
            computer.release("g/1")
        real(0.5)
        self.assertIsNone(editor.poll())

    def test_a_second_close_does_not_undo_the_first(self):
        script, status, go = self.closing_editor()
        release = self.start("release", "g/1")
        time.sleep(1)
        gate = self.gate("g/1", "computer", self.session())
        time.sleep(0.5)
        self.assertIsNone(gate.poll())
        go.touch()
        script.kill(), script.wait()
        self.assertNotIn("belongs", gate.communicate(timeout=10)[0])
        self.assertEqual((gate.returncode, release.wait(timeout=10), status.wait(timeout=10)), (0, 0, 0))

    def test_an_editor_that_agreed_to_close_for_another_job_is_not_taken_over(self):
        self.env["COMPUTER_CLOSE_SECONDS"] = "20"
        script = self.session()
        self.call("begin", "--kind", "editor", "--item", "g/1", "--gpu-mib", 25000, "--process", script.pid, "--session-pid", self.session().pid, "--reclaim", json.dumps([PY, "-c", "pass"]))
        render = self.job("picture", "pass", "--gpu-mib", 25000)
        self.until(lambda: self.state()["jobs"][0].get("answer"))
        gate = self.gate("g/1", "computer", self.session())
        time.sleep(1)
        self.assertIsNone(gate.poll())
        script.kill(), script.wait()
        self.assertNotIn("belongs", gate.communicate(timeout=10)[0])
        self.assertEqual(render.wait(timeout=10), 0)

    def test_release_ends_the_items_editor(self):
        process = self.job("editor", "import time; time.sleep(60)", "--memory-mib", 1, "--gpu-mib", 1, "--item", "g/1", "--reclaim", json.dumps([PY, "-c", "raise SystemExit(1)"]))
        self.until(lambda: len(self.state()["jobs"]) == 1)
        self.call("release", "g/1")
        process.wait(timeout=10)

    def test_a_job_inside_its_own_kind_does_not_wait_for_itself(self):
        self.assertEqual(self.job("package", self.nested("compile", "pass")).wait(timeout=10), 0)
        self.assertEqual(self.job("compile", self.nested("package", "pass")).wait(timeout=10), 2)
        self.assertEqual(self.job("other", self.nested("measure", "pass")).wait(timeout=10), 2)
        self.assertEqual(self.job("measure", self.nested("compile", "pass")).wait(timeout=10), 0)

    def nested(self, kind, code, *options):
        """Code for a job that runs another job."""
        return f"import subprocess,sys; sys.exit(subprocess.run({[PY, str(self.home / 'computer.py'), 'run', '--kind', kind, *options, '--', PY, '-c', code]!r}).returncode)"

    def test_jobs_three_deep_and_beside_a_waiting_measurement_go_on(self):
        self.assertEqual(self.job("package", self.nested("compile", self.nested("compile", "pass"))).wait(timeout=10), 0)
        go = Path(self.home) / "go"
        wait = f"import os,time\nwhile not os.path.exists({str(go)!r}): time.sleep(.05)\n"
        editor = self.job("other", wait + self.nested("compile", "pass"))
        self.until(lambda: len(self.state()["jobs"]) == 1)
        measure = self.job("measure", "pass")
        self.until(lambda: len(self.state()["queue"]) == 1)
        go.touch()
        self.assertEqual(editor.wait(timeout=10), 0)
        self.assertEqual(measure.wait(timeout=10), 0)

    def test_a_job_inside_one_that_holds_nothing_takes_turns_with_all_others(self):
        go = Path(self.home) / "go"
        self.job("compile", f"import os,time\nwhile not os.path.exists({str(go)!r}): time.sleep(.05)")
        self.until(lambda: len(self.state()["jobs"]) == 1)
        inside = self.job("editor", self.nested("compile", "pass"), "--memory-mib", 1, "--gpu-mib", 1, "--reclaim", '["x"]')
        self.until(lambda: any("compiler" in j["takes"] for j in self.state()["queue"]))
        go.touch()
        self.assertEqual(inside.wait(timeout=10), 0)

    def test_what_a_measurement_runs_still_has_to_fit_in_memory(self):
        picture = [PY, str(self.home / "computer.py"), "run", "--kind", "picture", "--memory-mib", "1", "--gpu-mib", "20000", "--", PY, "-c", "import time; time.sleep(5)"]
        self.job("measure", f"import subprocess; ps=[subprocess.Popen({picture!r}) for _ in range(2)]; [p.wait() for p in ps]")
        self.until(lambda: len(self.state()["queue"]) == 1 and len(self.state()["jobs"]) == 2)
        time.sleep(0.5)
        self.assertEqual([j["kind"] for j in self.state()["queue"]], ["picture"])

    def test_a_killed_job_ends_the_jobs_inside_it(self):
        mark = Path(self.home) / "pid"
        inner = f"import os,time; open({str(mark)!r},'w').write(str(os.getpid())); time.sleep(60)"
        outer = self.job("package", self.nested("compile", inner))
        self.until(lambda: mark.exists() and mark.read_text())
        outer.terminate(), outer.wait()
        self.until(lambda: not running(int(mark.read_text())))
        self.until(lambda: self.state()["jobs"] == [])

    def test_a_measurement_gives_up_when_the_computer_stays_busy(self):
        self.job("other", "import time; time.sleep(30)")
        self.until(lambda: len(self.state()["jobs"]) == 1)
        measure = self.job("measure", "pass", "--wait-minutes", 0.02)
        self.assertEqual(measure.wait(timeout=10), 75)
        self.assertEqual(self.job("other", "pass").wait(timeout=10), 0)

    def installed(self):
        """The installed copy, in this process, so that what it sees of the computer can be pretended."""
        with mock.patch.dict(os.environ, self.env):
            spec = importlib.util.spec_from_file_location("installed_computer", self.home / "computer.py")
            computer = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(computer)
        return computer

    def test_idle_means_no_person_and_no_session_at_work(self):
        computer = self.installed()
        with mock.patch.object(computer, "idle_minutes", return_value=60):
            self.assertTrue(computer.nobody_here())
            self.gate("game/1", "gpu", self.session()).communicate(timeout=10)
            self.assertFalse(computer.nobody_here())
            self.call("idle", code=75)
            self.call("release", "game/1")
            self.assertTrue(computer.nobody_here())
            self.assertEqual(self.job("other", "pass").wait(timeout=10), 0)
            self.assertFalse(computer.nobody_here(), "a session between two jobs is still at work")
            self.assertTrue(computer.nobody_here(minutes=0))
            with mock.patch.object(computer, "open_programs", return_value=[{"holds": "measure"}]):
                self.assertFalse(computer.nobody_here(minutes=0))
        with mock.patch.object(computer, "idle_minutes", return_value=1):
            self.assertFalse(computer.nobody_here())

    def test_a_job_that_waited_too_long_does_not_start(self):
        self.env["COMPUTER_POLL_SECONDS"] = "0.5"
        reclaim = json.dumps([PY, "-c", "import time; time.sleep(3)"])  # it agrees after the wait's end
        self.job("editor", "import time; time.sleep(1.5)", "--gpu-mib", 25000, "--reclaim", reclaim)
        self.until(lambda: len(self.state()["jobs"]) == 1)
        mark = Path(self.home) / "started"
        late = self.job("picture", f"open({str(mark)!r}, 'w')", "--gpu-mib", 9000, "--wait-minutes", 0.02)
        self.assertEqual(late.wait(timeout=20), 75)
        self.assertFalse(mark.exists())

    def test_a_waiting_editor_goes_to_the_session_that_took_its_item_over(self):
        old, new = self.session(), self.session()
        self.gate("g/1", "gpu", old).communicate(timeout=10)
        block = self.job("other", "import time; time.sleep(60)", "--gpu-mib", 25000)
        self.until(lambda: len(self.state()["jobs"]) == 1)
        self.job("editor", "import time; time.sleep(60)", "--gpu-mib", 9000, "--item", "g/1", "--session-pid", old.pid, "--reclaim", json.dumps([PY, "-c", "raise SystemExit(1)"]))
        self.until(lambda: len(self.state()["queue"]) == 1)
        self.gate("g/1", "gpu", new).communicate(timeout=10)
        block.terminate(), block.wait()
        self.until(lambda: [j["kind"] for j in self.state()["jobs"]] == ["editor"])
        self.assertEqual(self.state()["jobs"][0]["session"]["pid"], new.pid)

    def test_an_item_whose_session_ended_keeps_no_other_waiting(self):
        self.configure(graceMinutes=30)
        holder, gone, last = self.session(), self.session(), self.session()
        self.gate("g/1", "gpu", holder).communicate(timeout=10)
        self.gate("g/2", "gpu", gone)
        self.until(lambda: self.state()["waiting"])
        gone.kill(), gone.wait()
        self.call("release", "g/1")
        self.assertIn("holds gpu", self.gate("g/3", "gpu", last).communicate(timeout=10)[0])

    def test_a_measurement_waits_while_another_program_uses_the_gpu(self):
        self.env["COMPUTER_FAKE_GPU"] = "32000,30000,60"
        measure = self.job("measure", "pass", "--wait-minutes", 0.02)
        self.assertIn("another program uses 60%", measure.communicate(timeout=10)[1])
        waiting = self.job("measure", "pass")
        self.until(lambda: self.state()["queue"])
        self.assertEqual(self.job("compile", "pass").wait(timeout=10), 0, "nobody knows when that program ends")
        waiting.terminate(), waiting.wait()
        self.env["COMPUTER_FAKE_GPU"] = "unreadable"
        measure = self.job("measure", "pass", "--wait-minutes", 0.02)
        self.assertIn("could not be read", measure.communicate(timeout=10)[1])
        editor = self.job("editor", "import time; time.sleep(30)", "--memory-mib", 1, "--gpu-mib", 0, "--reclaim", json.dumps([PY, "-c", "raise SystemExit(0)"]))
        self.until(lambda: len(self.state()["jobs"]) == 1)
        measure = self.job("measure", "pass", "--wait-minutes", 0.02)
        self.assertIn("could not be read", measure.communicate(timeout=10)[1])
        self.assertNotIn("asked", self.state()["jobs"][0])
        editor.terminate(), editor.wait()
        self.env["COMPUTER_FAKE_GPU"] = "32000,30000,2"
        self.assertEqual(self.job("measure", "pass").wait(timeout=10), 0)

    def test_one_more_editor_leaves_room_for_a_render(self):
        reclaim = json.dumps([PY, "-c", "raise SystemExit(1)"])
        editor = ("editor", "import time; time.sleep(30)", "--memory-mib", 1, "--gpu-mib", 9000, "--reclaim", reclaim)
        for _ in range(2):
            self.job(*editor)
        self.until(lambda: len(self.state()["jobs"]) == 1 and len(self.state()["queue"]) == 1)
        self.assertEqual(self.job("picture", "pass", "--memory-mib", 1).wait(timeout=10), 0)

    def test_an_editor_that_waits_to_leave_room_holds_no_render_back(self):
        self.env["COMPUTER_FAKE_GPU"] = "32000,30000,0"
        editor = ("editor", "import time; time.sleep(30)", "--memory-mib", 1, "--reclaim", json.dumps([PY, "-c", "raise SystemExit(1)"]))
        self.job(*editor, "--gpu-mib", 9000)
        self.until(lambda: len(self.state()["jobs"]) == 1)
        self.job(*editor, "--gpu-mib", 9000)
        self.until(lambda: len(self.state()["queue"]) == 1)
        self.job(*editor, "--gpu-mib", 6144)
        self.until(lambda: len(self.state()["jobs"]) + len(self.state()["queue"]) == 3)
        self.assertEqual(self.job("picture", "pass", "--memory-mib", 1).wait(timeout=10), 0)

    def test_a_slow_refusal_does_not_hide_an_editor_that_can_close(self):
        stop = Path(self.home) / "stop"
        slow = json.dumps([PY, "-c", "import time; time.sleep(.5); raise SystemExit(1)"])
        closes = json.dumps([PY, "-c", f"open({str(stop)!r},'w').close()"])
        self.configure(kinds={"picture": {"gpuMiB": 1}})
        self.job("editor", "import time; time.sleep(30)", "--memory-mib", 1, "--gpu-mib", 12000, "--reclaim", slow)
        self.until(lambda: len(self.state()["jobs"]) == 1)
        self.job("editor", f"import os,time\nwhile not os.path.exists({str(stop)!r}): time.sleep(.05)", "--memory-mib", 1, "--gpu-mib", 12000, "--reclaim", closes)
        self.until(lambda: len(self.state()["jobs"]) == 2)
        self.assertEqual(self.job("picture", "pass", "--memory-mib", 1, "--gpu-mib", 12000).wait(timeout=15), 0)

    def test_an_editor_in_use_holds_nobody_back_for_a_job_that_waits_for_it(self):
        self.job("editor", "import time; time.sleep(30)", "--memory-mib", 1, "--gpu-mib", 20000, "--reclaim", json.dumps([PY, "-c", "raise SystemExit(1)"]))
        self.until(lambda: len(self.state()["jobs"]) == 1)
        self.job("measure", "pass")
        self.until(lambda: len(self.state()["queue"]) == 1)
        self.assertEqual(self.job("compile", "pass").wait(timeout=10), 0)
        self.job("picture", "pass", "--memory-mib", 1, "--gpu-mib", 20000)
        self.until(lambda: len(self.state()["queue"]) == 2)
        self.assertEqual(self.job("picture", "pass", "--memory-mib", 1, "--gpu-mib", 2000).wait(timeout=10), 0)

    def test_one_editor_closes_when_its_room_is_enough(self):
        self.configure(kinds={"picture": {"gpuMiB": 1}})
        asked = []
        for i in range(2):
            stop = Path(self.home) / f"stop{i}"
            asked.append(stop)
            code = f"import os,time\nwhile not os.path.exists({str(stop)!r}): time.sleep(.05)\ntime.sleep(.7)"  # it takes a while to close
            # it leaves something running, which must not hold up who asked
            closes = f"import subprocess,sys; open({str(stop)!r},'w').close(); subprocess.Popen([sys.executable,'-c','import time; time.sleep(5)'])"
            self.job("editor", code, "--memory-mib", 1, "--gpu-mib", 12000, "--reclaim", json.dumps([PY, "-c", closes]))
        self.until(lambda: len(self.state()["jobs"]) == 2)
        self.assertEqual(self.job("picture", "pass", "--memory-mib", 1, "--gpu-mib", 12000).wait(timeout=4), 0)
        self.assertEqual(sum(stop.exists() for stop in asked), 1)

    def test_who_takes_an_item_over_takes_its_editor_too(self):
        self.configure(graceMinutes=0.01)
        old, new = self.session(), self.session()
        self.gate("g/1", "gpu", old).communicate(timeout=10)
        editor = self.job("editor", "import time; time.sleep(30)", "--memory-mib", 1, "--gpu-mib", 1, "--item", "g/1", "--session-pid", old.pid, "--reclaim", json.dumps([PY, "-c", "raise SystemExit(1)"]))
        self.until(lambda: len(self.state()["jobs"]) == 1)
        self.gate("g/1", "gpu", new).communicate(timeout=10)
        old.kill(), old.wait()
        time.sleep(1)
        self.assertEqual(len(self.state()["jobs"]), 1)
        self.assertIsNone(editor.poll())

    def test_memory_another_program_gives_back_can_be_used(self):
        self.env["COMPUTER_FAKE_GPU"] = "24000,4000,0"
        self.job("picture", "import time; time.sleep(30)", "--memory-mib", 1, "--gpu-mib", 1500)
        self.until(lambda: len(self.state()["jobs"]) == 1)
        self.env["COMPUTER_FAKE_GPU"] = "24000,22000,0"
        self.assertEqual(self.job("picture", "pass", "--memory-mib", 1, "--gpu-mib", 5000).wait(timeout=10), 0)

    def test_a_state_file_of_an_older_copy_still_works(self):
        (self.home / "state.json").write_text('{"next": 7, "places": [], "waiting": [], "jobs": [], "queue": []}')
        self.assertEqual(self.job("picture", "pass", "--memory-mib", 1, "--gpu-mib", 1).wait(timeout=10), 0)

    def test_a_command_that_runs_too_long_is_ended(self):
        self.job("compile", "import time; time.sleep(1.5)")
        self.until(lambda: len(self.state()["jobs"]) == 1)
        # its wait for the first one does not count
        self.assertEqual(self.job("compile", "pass", "--minutes", 0.02).wait(timeout=10), 0)
        self.assertEqual(self.job("compile", "import time; time.sleep(30)", "--minutes", 0.01).wait(timeout=10), 124)

    @unittest.skipUnless(os.name == "nt", "only there can a program leave the job object")
    def test_what_broke_away_from_a_job_outlives_it(self):
        for then, ends in ("time.sleep(60)", 124), ("sys.exit(3)", 3):
            noted = Path(self.home) / f"left-{ends}"
            sleeps = '[sys.executable, "-c", "import time; time.sleep(60)"]'
            code = f"""import subprocess, sys, time
stays = subprocess.Popen({sleeps}).pid
try:
    left = subprocess.Popen({sleeps}, creationflags=0x01000000).pid  # CREATE_BREAKAWAY_FROM_JOB
except PermissionError:
    left = 0
open({str(noted)!r}, "w").write(f"{{stays}} {{left}}")
{then}"""
            self.assertEqual(self.job("compile", code, "--minutes", 0.05).wait(timeout=30), ends)
            stays, left = map(int, noted.read_text().split())
            self.assertFalse(running(stays))
            if not left:
                self.skipTest("this computer lets nothing leave a job object")
            self.assertTrue(running(left), "others may share it, as an engine's cache server")
            os.kill(left, signal.SIGTERM)

    @unittest.skipUnless(os.name == "nt", "elsewhere a process group says what belongs to a job")
    def test_an_id_that_another_program_has_by_now_is_left_alone(self):
        computer = self.installed()
        # each look: a process, its parent and its start time. The command is 17, which started at 50
        still = {17: (1, 50), 18: (17, 60), 19: (18, 70), 20: (17, 40)}  # 20 is older than the parent it names
        for before, after, ours in (
            (still, still, {17: 50, 18: 60, 19: 70}),
            ({17: (1, 50), 16: (17, 60)}, {17: (1, 50), 16: (17, 60)}, {17: 50, 16: 60}),  # 16 ended, and the command got it again
            ({17: (1, 90), 18: (17, 95)}, {17: (1, 90), 18: (17, 95)}, {}),  # 17 is another program's by now
            (still, {17: (1, 90), 18: (17, 60)}, {}),  # it became that between the looks
            (still, {17: (1, 50), 18: (42, 80)}, {17: 50}),  # 18 went to another program
            ({17: (1, 50), 18: (42, 60), 19: (18, 70)}, {17: (1, 50), 18: (17, 80), 19: (18, 70)}, {17: 50}),  # 18 came from one, which had 19
        ):
            now = [before]

            def look(looks=iter((before, after)), now=now):
                now[0] = next(looks)
                return {pid: (parent, "x") for pid, (parent, _) in now[0].items()}

            def started(pid, ended=False, now=now):
                return now[0][pid][1] if pid in now[0] else None

            with mock.patch.object(computer, "processes", side_effect=look), mock.patch.object(computer, "started", side_effect=started):
                self.assertEqual(computer.tree({17: 50, 16: 55}), ours)

    def test_a_wait_that_is_cut_off_before_it_is_noted_takes_no_other_job_out(self):
        computer = self.installed()
        with mock.patch.object(computer, "replace", side_effect=KeyboardInterrupt), mock.patch.object(computer, "drop") as drop:
            for ask in (["begin", "--process", str(os.getpid())], ["run"]):
                with self.assertRaises(KeyboardInterrupt):
                    computer.main([*ask, "--kind", "other", *(["--", PY, "-V"] if ask == ["run"] else [])])
        drop.assert_not_called()

    @unittest.skipUnless(sys.platform == "linux", "only there does a script run under its own name")
    def test_a_job_finds_the_session_above_it(self):
        session = Path(self.home) / "claude"
        session.write_text(f"#!{PY}\nimport subprocess,sys; subprocess.run({[PY, str(self.home / 'computer.py'), 'run', '--kind', 'other', '--', PY, '-c', 'import time; time.sleep(30)']!r})")
        session.chmod(0o755)
        process = subprocess.Popen([session], env=self.env)
        self.addCleanup(lambda: (process.kill(), process.wait(), self.start("status").wait()))
        self.until(lambda: len(self.state()["jobs"]) == 1)
        found = self.state()["jobs"][0]
        self.assertEqual(found["session"]["pid"], process.pid)
        runner = found["runner"]["pid"]
        self.addCleanup(lambda: running(runner) and os.kill(runner, signal.SIGTERM))

    def test_an_unreadable_gpu_asks_nobody_to_close(self):
        self.env["COMPUTER_FAKE_GPU"] = "32000,30000,0"
        self.configure(marginMiB=0)
        free = self.state()["memoryMiB"][1]  # so that the two don't fit in memory side by side either
        self.job("editor", "import time; time.sleep(30)", "--memory-mib", free * 2 // 3, "--gpu-mib", 1, "--reclaim", json.dumps([PY, "-c", "raise SystemExit(1)"]))
        self.until(lambda: len(self.state()["jobs"]) == 1)
        self.env["COMPUTER_FAKE_GPU"] = "none"
        self.job("picture", "pass", "--memory-mib", free * 2 // 3, "--gpu-mib", 1)
        self.until(lambda: len(self.state()["queue"]) == 1)
        self.assertEqual(self.job("headless", "pass", "--memory-mib", free // 6).wait(timeout=10), 0, "nobody knows when it can be read again")
        self.assertNotIn("asked", self.state()["jobs"][0])

    def test_what_a_failed_command_started_ends_too(self):
        mark = Path(self.home) / "pid"
        code = f"import subprocess,sys; p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']); open({str(mark)!r},'w').write(str(p.pid)); sys.exit(1)"
        self.assertEqual(self.job("compile", code).wait(timeout=20), 1)
        self.until(lambda: not running(int(mark.read_text())))

    def test_a_program_that_does_not_exist_is_refused(self):
        self.assertIn("found no program", self.call("run", "--kind", "other", "--", "no-such-program", code=2))

    def test_compiles_side_by_side_in_one_package_take_turns(self):
        mark = Path(self.home) / "mark"
        code = f"import os,time; p={str(mark)!r}; assert not os.path.exists(p); open(p,'w').close(); time.sleep(.5); os.remove(p)"
        nested = [PY, str(self.home / "computer.py"), "run", "--kind", "compile", "--", PY, "-c", code]
        both = f"import subprocess,sys; ps=[subprocess.Popen({nested!r}) for _ in range(2)]; sys.exit(sum(p.wait() for p in ps))"
        self.assertEqual(self.job("package", both).wait(timeout=20), 0)

    def test_many_at_once_never_hold_more_than_there_is(self):
        sessions = [self.session() for _ in range(6)]
        gates = [self.gate(f"g/{i}", "gpu", s) for i, s in enumerate(sessions)]
        for _ in gates:
            self.until(lambda: len(self.held()) == 1, 20)
            item = self.held()[0]
            self.assertEqual(gates[int(item[2:])].wait(timeout=10), 0)
            self.call("release", item)
        self.assertEqual(self.held(), [])

    # --- things that a job names

    def test_jobs_that_name_the_same_thing_take_turns(self):
        self.job("picture", "import time; time.sleep(30)", "--gpu-mib", 1, "--takes", "desktop")
        self.until(lambda: len(self.state()["jobs"]) == 1)
        self.job("picture", "pass", "--gpu-mib", 1, "--takes", "desktop")
        self.until(lambda: len(self.state()["queue"]) == 1)
        self.assertEqual(self.job("picture", "pass", "--gpu-mib", 1).wait(timeout=10), 0)

    def test_an_editor_holds_the_compiler_only_while_it_starts(self):
        started = Path(self.home) / "started"
        computer = str(self.home / "computer.py")
        code = f"import os,subprocess,sys,time\nwhile not os.path.exists({str(started)!r}): time.sleep(.05)\nsubprocess.run([sys.executable, {computer!r}, 'end', os.environ['COMPUTER_JOB'], '--only', 'compiler'], check=True)\ntime.sleep(30)"
        self.job("editor", code, "--takes", "compiler", "--reclaim", json.dumps([PY, "-c", "raise SystemExit(1)"]))
        self.until(lambda: len(self.state()["jobs"]) == 1)
        waiting = self.job("compile", "pass")
        self.until(lambda: len(self.state()["queue"]) == 1)
        started.touch()
        self.assertEqual(waiting.wait(timeout=10), 0)
        ticket = self.state()["jobs"][0]["ticket"]
        self.assertIn("a command of `run`", self.call("end", ticket, code=2))
        self.assertEqual(len(self.state()["jobs"]), 1)

    # --- jobs of a script that already runs

    def begin(self, kind, process, *options):
        return self.start("begin", "--kind", kind, "--process", process.pid, *options)

    def test_a_script_takes_a_turn_and_ends_it(self):
        script = self.session()
        ticket = self.begin("compile", script).communicate(timeout=10)[0].strip()
        waiting = self.job("compile", "pass")
        self.until(lambda: len(self.state()["queue"]) == 1)
        self.assertEqual([(str(j["ticket"]), j["runner"]["pid"]) for j in self.state()["jobs"]], [(ticket, script.pid)])
        self.call("end", ticket)
        self.assertEqual(waiting.wait(timeout=10), 0)
        self.assertEqual(self.state()["jobs"], [])
        self.call("end", ticket)
        self.assertEqual(len((self.home / "jobs.jsonl").read_text().splitlines()), 2)
        self.assertIsNone(script.poll())

    def test_a_scripts_turn_ends_with_it(self):
        script = self.session()
        self.assertEqual(self.begin("compile", script).wait(timeout=10), 0)
        waiting = self.job("compile", "pass")
        self.until(lambda: len(self.state()["queue"]) == 1)
        script.kill(), script.wait()
        self.assertEqual(waiting.wait(timeout=10), 0)

    def test_a_wait_that_is_cut_off_leaves_nothing(self):
        block = self.job("compile", "import time; time.sleep(30)")
        self.until(lambda: len(self.state()["jobs"]) == 1)
        waiting = self.begin("compile", self.session())  # whose process goes on
        self.until(lambda: len(self.state()["queue"]) == 1)
        waiting.kill(), waiting.wait()
        block.terminate(), block.wait()
        self.assertEqual(self.job("compile", "pass").wait(timeout=10), 0)

    def test_a_script_that_ends_while_it_waits_gets_no_turn(self):
        self.job("compile", "import time; time.sleep(30)")
        self.until(lambda: len(self.state()["jobs"]) == 1)
        script = self.session()
        waiting = self.begin("compile", script)
        self.until(lambda: len(self.state()["queue"]) == 1)
        script.kill(), script.wait()
        self.assertIn("ended while its compile waited", waiting.communicate(timeout=10)[1])
        self.assertEqual(self.state()["queue"], [])
        self.assertIn("is not running", self.call("begin", "--kind", "compile", "--process", script.pid, code=2))

    def test_a_script_gives_one_thing_back_early(self):
        script = self.session()
        ticket = self.begin("package", script).communicate(timeout=10)[0].strip()
        compiles, packages = self.job("compile", "pass"), self.job("package", "pass")
        self.until(lambda: len(self.state()["queue"]) == 2)
        self.assertIn("It holds compiler, packager", self.call("end", ticket, "--only", "compile"))
        self.call("end", ticket, "--only", "compiler")
        self.assertEqual(compiles.wait(timeout=10), 0)
        self.assertIsNone(packages.poll())
        self.call("end", ticket)
        self.assertEqual(packages.wait(timeout=10), 0)

    def test_a_job_inside_a_scripts_turn_uses_what_it_has(self):
        script = self.session()
        ticket = self.begin("compile", script).communicate(timeout=10)[0].strip()
        again = ("begin", "--kind", "compile", "--process", script.pid)
        self.assertIn("could wait for itself", self.call(*again, code=2))
        self.env["COMPUTER_JOB"] = ticket
        inner = self.call(*again).strip()
        self.assertIn(f"COMPUTER_JOB={inner}", self.call(*again, code=2), "the outer job is not the one around it")
        self.env["COMPUTER_JOB"] = inner
        self.call("end", self.call(*again).strip())
        self.call("end", inner)
        self.env["COMPUTER_JOB"] = ticket
        self.assertEqual(self.job("compile", "pass").wait(timeout=10), 0)

    def test_a_job_that_a_script_started_says_whether_it_is_part_of_its_turn(self):
        # a helper that is older than the script's turn does the asking
        code = "import os,subprocess,sys\nfor line in sys.stdin:\n name = line.strip()\n env = {**os.environ, **({} if name == '-' else {'COMPUTER_JOB': name})}\n" + (
            f" done = subprocess.run({[PY, str(self.home / 'computer.py'), 'run', '--kind', 'compile', '--wait-minutes', '0', '--', PY, '-c', 'pass']!r}, env=env, capture_output=True, text=True, timeout=20)\n print(done.returncode, done.stderr.replace(chr(10), ' '), flush=True)"
        )
        script = subprocess.Popen([PY, "-c", code], env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(lambda: (script.kill(), script.communicate()))
        ticket = self.begin("compile", script).communicate(timeout=10)[0].strip()

        def ask(job):
            script.stdin.write(f"{job}\n")
            script.stdin.flush()
            return script.stdout.readline()

        said = ask("-")
        self.assertTrue(said.startswith("2 ") and f"COMPUTER_JOB={ticket} if" in said, said)
        self.assertEqual(ask(ticket).split()[0], "0")
        for other in ("0", "77"):  # 77 stands for a turn that has ended
            self.assertEqual(ask(other).split()[0], "75", "it waits like any other")

    def test_two_turns_asked_for_at_once_for_one_script_do_not_both_start(self):
        block, script = self.begin("compile", self.session()).communicate(timeout=10)[0].strip(), self.session()
        both = [self.begin("compile", script) for _ in range(2)]
        self.until(lambda: len(self.state()["queue"]) == 2)
        self.call("end", block)
        self.assertEqual(sorted(each.wait(timeout=10) for each in both), [0, 2])
        self.assertEqual((len(self.state()["jobs"]), self.state()["queue"]), (1, []))

    def test_a_scripts_editor_is_asked_to_close_but_never_ended(self):
        script, gone, asked = self.session(), self.session(), Path(self.home) / "asked"
        self.assertIn("--reclaim", self.call("begin", "--kind", "editor", "--process", script.pid, code=2))
        command = Path(self.home) / "reclaim.json"
        begin = "begin", "--kind", "editor", "--process", script.pid, "--session-pid", gone.pid, "--reclaim", f"@{command}"
        self.assertIn("can't read", self.call(*begin, code=2))
        command.write_text(json.dumps([PY, "-c", f"import os; open({str(asked)!r},'a').write(os.environ['COMPUTER_RECLAIM'])"]))
        self.call(*begin)
        gone.kill(), gone.wait()
        self.call("status")
        time.sleep(1.5)
        self.assertIn("still has it", self.call("status"))
        self.assertEqual(asked.read_text(), "session-gone")
        self.assertIsNone(script.poll())
        self.assertEqual(len(self.state()["jobs"]), 1)

    def test_an_editor_that_never_closes_hides_no_other(self):
        self.configure(kinds={"editor": {"memoryMiB": 15000, "gpuMiB": 1}}, marginMiB=0)
        self.env["COMPUTER_FAKE_MEMORY"] = "40000,40000"
        script, gone, mark = self.session(), self.session(), Path(self.home) / "asked"
        reclaim = json.dumps([PY, "-c", "raise SystemExit(1)"])
        self.call("begin", "--kind", "editor", "--process", script.pid, "--session-pid", gone.pid, "--reclaim", reclaim)
        reclaim = json.dumps([PY, "-c", f"open({str(mark)!r}, 'w').close()"])
        idle = self.job("editor", f"import os,time\nwhile not os.path.exists({str(mark)!r}): time.sleep(.05)", "--reclaim", reclaim)
        self.until(lambda: len(self.state()["jobs"]) == 2)
        gone.kill(), gone.wait()
        self.call("status")
        time.sleep(1.5)
        self.assertIn("still has it", self.call("status"))
        self.assertEqual(self.job("headless", "pass", "--memory-mib", 20000).wait(timeout=10), 0)
        self.assertEqual(idle.wait(timeout=10), 0)

    def test_a_script_that_ends_its_job_when_asked_holds_up_nobody(self):
        script, gone = self.session(), self.session()
        self.env["COMPUTER_CLOSE_SECONDS"] = "25"
        end = json.dumps([PY, str(self.home / "computer.py"), "end", "1"])
        self.assertEqual(self.call("begin", "--kind", "editor", "--process", script.pid, "--session-pid", gone.pid, "--reclaim", end).strip(), "1")
        gone.kill(), gone.wait()
        self.call("status")
        time.sleep(1.5)
        asked = time.time()
        self.assertNotIn("still has it", self.call("status"))
        self.assertLess(time.time() - asked, 15)
        self.assertEqual((self.state()["jobs"], script.poll()), ([], None))

    # --- a person's programs

    def test_a_program_counts_as_a_persons_unless_a_script_marked_it(self):
        computer = self.installed()
        self.configure(programs={"MyGame*": {"unless": "-unattended", "holds": "jobs"}, "MyEditor*": {"unless": "-unattended", "holds": "measure"}})
        code = "import time; print('up', flush=True); time.sleep(60)"
        processes = [subprocess.Popen([PY, "-c", code, *flags], stdout=subprocess.PIPE) for flags in ([], ["-size=1", "-Unattended"], ["-unattendedly", "-label=-unattended", "a -unattended b"])]
        for each in processes:
            self.addCleanup(lambda each=each: (each.kill(), each.communicate()))
            each.stdout.readline()  # Python can start itself anew first, and meanwhile nothing can read what it was started with
        person, script, other = (each.pid for each in processes)
        self.assertEqual(computer.arguments(other), processes[2].args[1:])  # one that can't be read would count as a person's too

        def look(names, later=None):
            lists = [{pid: (1, name) for pid, name in each.items()} for each in (names, names if later is None else later)]
            with mock.patch.object(computer, "processes", side_effect=[lists[0], *[lists[1]] * 9]):
                return [(each["pid"], each["holds"]) for each in computer.open_programs(computer.config())]

        self.assertEqual(look({person: "mygame-Win64.exe", script: "MyGame.exe", other: "MyGame.exe"}), [(person, "jobs"), (other, "jobs")])
        self.assertEqual(look({person: "MyEditor.exe", script: "MyEditor.exe", other: "Other.exe"}), [(person, "measure")])
        processes[0].kill(), processes[0].wait()
        self.assertEqual(look({person: "MyGame.exe"}, later={}), [])
        with mock.patch.object(computer, "arguments", return_value=None), mock.patch.object(computer, "started", return_value=None):
            self.assertEqual(look({script: "MyGame.exe"}), [(script, "jobs")], "it may be the person's")
        for rules in (("My*", "measure"), ("MyG*", "jobs")), (("MyG*", "jobs"), ("My*", "measure")):
            self.configure(programs={name: {"unless": "-unattended", "holds": holds} for name, holds in rules})
            self.assertEqual(look({other: "MyGame.exe"}), [(other, "jobs")])

    def program(self, name, *flags):
        path = Path(self.home) / name
        if not path.exists():
            path.symlink_to(os.path.realpath(PY))
        process = subprocess.Popen([path, "-c", "import time; time.sleep(60)", *flags])
        self.addCleanup(lambda: (process.kill(), process.wait()))
        return process

    @unittest.skipUnless(sys.platform == "linux", "only there does a link run under its own name")
    def test_no_job_starts_while_a_person_plays(self):
        name = f"game-with-a-long-name{os.getpid()}"  # Linux itself keeps 15 characters
        self.configure(programs={f"{name}*": {"unless": "-n1", "holds": "jobs"}})
        self.program(name, "-n1")
        nested = [PY, str(self.home / "computer.py"), "run", "--kind", "other", "--", PY, "-c", "pass"]
        go = Path(self.home) / "go"
        running_job = self.job("other", f"import os,subprocess,sys,time\nwhile not os.path.exists({str(go)!r}): time.sleep(.05)\nsys.exit(subprocess.run({nested!r}).returncode)")
        self.until(lambda: len(self.state()["jobs"]) == 1)
        game = self.program(name)
        self.assertEqual(self.job("other", "pass", "--wait-minutes", 0).wait(timeout=10), 75)
        waiting = [self.job(kind, "pass", "--wait-minutes", 0.01) for kind in ("other", "compile")]
        go.touch()
        self.assertEqual(running_job.wait(timeout=10), 0, "what already runs goes on")
        time.sleep(1.5)
        self.assertEqual([each.poll() for each in waiting], [None, None], "play does not use up the wait")
        self.assertIn(name, self.call("status"))
        game.kill(), game.wait()
        for each in waiting:
            self.assertEqual(each.wait(timeout=10), 0, each.communicate()[1])

    @unittest.skipUnless(sys.platform == "linux", "only there does a link run under its own name")
    def test_play_during_a_measurement_does_not_use_up_the_wait(self):
        name = f"g{os.getpid()}"
        self.configure(programs={f"{name}*": {"unless": "-n1", "holds": "jobs"}})
        self.job("measure", "import time; time.sleep(30)")
        self.until(lambda: len(self.state()["jobs"]) == 1)
        game = self.program(name)
        waits = self.job("other", "pass", "--wait-minutes", 0.02)
        time.sleep(2.5)
        self.assertIsNone(waits.poll())
        self.assertEqual(self.job("other", "pass", "--wait-minutes", 0).wait(timeout=10), 75)
        game.kill(), game.wait()
        self.assertEqual(waits.wait(timeout=10), 75)

    @unittest.skipUnless(sys.platform == "linux", "only there does a link run under its own name")
    def test_a_job_whose_outer_one_ended_waits_for_play_too(self):
        name, script = f"g{os.getpid()}", self.session()
        self.configure(programs={f"{name}*": {"unless": "-n1", "holds": "jobs"}})
        compiles = self.begin("compile", self.session()).communicate(timeout=10)[0].strip()
        outer = self.begin("other", script).communicate(timeout=10)[0].strip()
        self.env["COMPUTER_JOB"] = outer
        inner = self.job("compile", "pass")
        del self.env["COMPUTER_JOB"]
        self.until(lambda: len(self.state()["queue"]) == 1)
        game = self.program(name)
        self.call("end", outer)
        self.call("end", compiles)
        time.sleep(1)
        self.assertIsNone(inner.poll())
        game.kill(), game.wait()
        self.assertEqual(inner.wait(timeout=10), 0)

    @unittest.skipUnless(sys.platform == "linux", "only there does a link run under its own name")
    def test_only_a_measurement_waits_for_an_editor_a_person_opened(self):
        name = f"e{os.getpid()}"
        self.configure(programs={f"{name}*": {"unless": "-n1", "holds": "measure"}})
        self.program(name)
        measure = self.job("measure", "pass")
        self.until(lambda: len(self.state()["queue"]) == 1)
        self.assertEqual(self.job("other", "pass").wait(timeout=10), 0, "nobody knows when it closes")
        self.assertIsNone(measure.poll())
        self.assertIn("a person has", self.job("measure", "pass", "--wait-minutes", 0.01).communicate(timeout=10)[1])

    def test_a_job_takes_only_plain_names(self):
        for name in ("whole", "memoryMiB", "person?", ""):
            self.assertIn("can't take", self.call("run", "--kind", "other", f"--takes={name}", "--", PY, "-c", "pass", code=2))
        ticket = self.begin("package", self.session()).communicate(timeout=10)[0].strip()
        self.call("end", ticket, "--only=")
        self.assertEqual([j["takes"] for j in self.state()["jobs"]], [["compiler", "packager"]])

    def test_a_turn_needs_a_real_process(self):
        self.assertIn("not running", self.call("begin", "--kind", "other", "--process", 0, code=2))

    def test_a_test_can_pretend_the_memory(self):
        self.env["COMPUTER_FAKE_MEMORY"] = "9000,8000"
        self.assertEqual(json.loads(self.call("status", "--json"))["memoryMiB"], [9000, 8000])

    # --- setup

    def test_setup_notes_a_persons_programs(self):
        def setup(*options):
            return subprocess.run([PY, SOURCE, "setup", "--yes", *options], env=self.env, capture_output=True, text=True)

        self.assertIn("no job", subprocess.run([PY, SOURCE, "setup", "--help"], capture_output=True, text=True).stdout)
        setup("--game", "MyGame*=-unattended")
        self.assertIn("MyGame* without -unattended: every new job", setup("--editor", "MyEditor*=-unattended").stdout)
        self.assertEqual(json.loads((self.home / "computer.json").read_text())["programs"], {"MyGame*": {"unless": "-unattended", "holds": "jobs"}, "MyEditor*": {"unless": "-unattended", "holds": "measure"}})
        self.assertEqual(setup("--game", "MyGame").returncode, 2)
        self.configure(programs={"MyGame*": {"holds": "jobs"}})
        self.assertIn("MyGame*", self.call("status", code=2))

    def test_setup_keeps_what_was_set_and_writes_nothing_without_yes(self):
        fresh = {**self.env, "COMPUTER_HOME": str(self.home.parent / "other")}
        out = subprocess.run([PY, SOURCE, "setup"], env=fresh, capture_output=True, text=True).stdout
        self.assertIn("gpu: 1 / 2", out)
        self.assertFalse(Path(fresh["COMPUTER_HOME"]).exists())
        subprocess.run([PY, SOURCE, "setup", "--yes"], env=self.env, check=True, capture_output=True)
        conf = json.loads((self.home / "computer.json").read_text())
        self.assertEqual((conf["types"]["phone"], conf["graceMinutes"]), ({"inUse": 1, "away": 1}, 0.02))
        self.assertTrue(conf["watchGpu"])
        self.configure(watchGpu=False)
        subprocess.run([PY, SOURCE, "setup", "--yes"], env=self.env, check=True, capture_output=True)
        self.assertFalse(json.loads((self.home / "computer.json").read_text())["watchGpu"])
        self.assertIn("use the installed copy", subprocess.run([PY, SOURCE, "status"], env=self.env, capture_output=True, text=True).stderr)

    def test_no_update_while_a_command_of_version_2_runs_or_waits(self):
        setup = lambda: subprocess.run([PY, SOURCE, "setup", "--yes"], env=self.env, capture_output=True, text=True)  # noqa: E731
        installed = self.home / "computer.py"
        installed.write_text(re.sub(r"^VERSION = \d+", "VERSION = 2", installed.read_text(encoding="utf-8"), flags=re.M), encoding="utf-8")
        self.assertIn("go ahead", self.gate("g/1", "phone", self.session()).communicate(timeout=10)[0])
        waits = self.gate("g/2", "phone", self.session())
        self.until(lambda: self.state()["waiting"])
        self.assertIn("still runs or waits", setup().stderr)
        self.assertIn("VERSION = 2", installed.read_text(encoding="utf-8"))
        self.call("release", "g/1")
        waits.communicate(timeout=30)
        ticket = self.begin("other", self.session()).communicate(timeout=10)[0].strip()
        self.assertIn("still runs or waits", setup().stderr)
        self.call("end", ticket)
        self.assertEqual(setup().returncode, 0)

    def test_the_installed_command_runs_by_its_own_name(self):
        name = "computer.cmd" if os.name == "nt" else "computer"
        out = subprocess.run([str(self.home / name), "run", "--kind", "other", "--", PY, "-c", "import sys; print(sys.argv[1:]); sys.exit(3)", "two words"], env=self.env, capture_output=True, text=True)
        self.assertEqual((out.stdout.strip(), out.returncode), ("['two words']", 3), out.stderr)


def running(pid):
    try:
        stat = Path(f"/proc/{pid}/stat")
        if stat.exists():
            return stat.read_text().rpartition(")")[2].split()[0] != "Z"
        if os.name == "nt":
            return str(pid) in subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True, text=True).stdout
        os.kill(pid, 0)
        return True
    except OSError:
        return False


if __name__ == "__main__":
    unittest.main()
