"""Item D (spec section 6): the hand-over, the action's checks in order,
the notices, and the pane's lines. Fixtures stand in for herdr, fleet.py
and /proc; what they prove is the action's logic, not herdr's or moveto's."""

from __future__ import annotations

import io
import json
import os
import subprocess
import tempfile
import unittest

import job_shell as js

PANE = "w1-3"
MY_START = js.process_start(os.getpid())


def jobs_rec(*jobs, status="ok"):
    return {"status": status, "data": {"jobs": {"jobs": list(jobs)}}, "why": None}


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.chmod(self.tmp.name, 0o700)
        self.env = {"XDG_RUNTIME_DIR": self.tmp.name, "HERDR_PANE_ID": PANE,
                    "HERDR_BIN_PATH": "/x/herdr", "HERDR_PLUGIN_ID": "fabric.fleet",
                    "HERDR_PLUGIN_CONTEXT_JSON": json.dumps({"focused_pane_id": PANE})}
        self.calls: list[list[str]] = []
        self.split_rc = 0
        self.reads: list[str] = []

    def tearDown(self):
        self.tmp.cleanup()

    def path(self):
        return os.path.join(self.tmp.name, "fabric-fleet", "selection", f"{PANE}.json")

    def private_dirs(self):
        """The directories as the view makes them, whatever the umask: a
        file case must reach the file checks, never stop at a directory
        refused for its mode (#83 r2 F8)."""
        self.assertIsNotNone(js.selection_dir(self.env, create=True)[0])

    def load(self):
        with open(self.path()) as f:
            return json.load(f)

    def write_raw(self, doc, mode=0o600):
        self.private_dirs()
        with open(self.path(), "w") as f:
            f.write(doc if isinstance(doc, str) else json.dumps(doc))
        os.chmod(self.path(), mode)

    def run_cmd(self, argv):
        self.calls.append(argv)
        rc = self.split_rc if "pane" in argv else 0
        return subprocess.CompletedProcess(argv, rc, "", "pane too small" if rc else "")

    def press(self, jobs=None, placed=("ab",), start_of=js.process_start):
        def read(login):
            self.reads.append(login)
            return jobs
        return js.action(self.env, lambda l: l in placed, read, self.run_cmd, start_of)

    def notice_shown(self):
        shown = [c for c in self.calls if c[1:3] == ["notification", "show"]]
        self.assertEqual(len(shown), 1, self.calls)
        self.assertEqual(shown[0][4], "--body", "herdr takes the title first")
        return shown[0][3], shown[0][5]

    def assert_nothing_opened(self):
        self.assertFalse([c for c in self.calls if c[1:4] == ["plugin", "pane", "open"]])


class HandOver(Fixture):
    def test_the_view_writes_a_private_file_naming_itself(self):
        self.assertTrue(js.write_selection(self.env, "ab", "j7"))
        st = os.stat(self.path())
        self.assertEqual(st.st_mode & 0o777, 0o600)
        self.assertEqual(os.stat(os.path.dirname(self.path())).st_mode & 0o777, 0o700)
        doc = self.load()
        self.assertEqual((doc["login"], doc["job"], doc["pid"], doc["start"]), ("ab", "j7", os.getpid(), MY_START))
        self.assertTrue(doc["written_at"].endswith("Z"))

    def test_a_missing_cache_directory_is_made_private_at_each_level(self):
        """#83 r1 F5: under umask 022 makedirs made fabric-fleet 0755."""
        old = os.umask(0o022)
        try:
            self.assertTrue(js.write_selection(self.env, "ab", "j7"))
        finally:
            os.umask(old)
        for d in (os.path.dirname(self.path()), os.path.dirname(os.path.dirname(self.path()))):
            self.assertEqual(os.stat(d).st_mode & 0o777, 0o700, d)

    def test_a_parent_open_to_others_is_refused(self):
        js.write_selection(self.env, "ab", "j7")
        os.chmod(os.path.dirname(os.path.dirname(self.path())), 0o755)
        self.assertEqual(js.read_selection(self.env, PANE).case, js.UNREADABLE)

    def test_remove_takes_only_its_own_file(self):
        js.write_selection(self.env, "ab", "j7", pid=os.getpid())
        js.remove_selection(self.env, pid=os.getpid() + 1)
        self.assertTrue(os.path.exists(self.path()))
        js.remove_selection(self.env)
        self.assertFalse(os.path.exists(self.path()))

    def test_a_pane_id_that_would_leave_the_directory_names_no_file(self):
        self.env["HERDR_PANE_ID"] = "../x"
        self.assertFalse(js.write_selection(self.env, "ab", "j7"))
        self.assertEqual(js.read_selection(self.env, "../x").case, js.NO_FILE)


class Order(Fixture):
    """Each case of section 6 and the first-that-holds order (D.2-D.5,
    D.9, D.12)."""

    def test_d2_no_file_gives_the_no_job_notice(self):
        o = self.press()
        self.assertEqual(o.case, js.NO_FILE)
        self.assertEqual(self.notice_shown(), ("shell not opened: no job detail is shown in this pane",
                                               "open a job's detail in a fleet view, then try again"))
        self.assert_nothing_opened()
        self.assertEqual(self.reads, [])

    def test_no_focused_pane_is_no_file(self):
        self.env["HERDR_PLUGIN_CONTEXT_JSON"] = "{}"
        self.assertEqual(self.press().case, js.NO_FILE)

    def test_d4_mode_owner_parse_and_fields_are_could_not_be_read(self):
        good = {"login": "ab", "job": "j7", "written_at": "x", "pid": os.getpid(), "start": MY_START}
        for doc, mode, why in ((good, 0o644, "mode 0644, not 0600"), ("{not json", 0o600, "not JSON"),
                               ({**good, "pid": None}, 0o600, "no process id"),
                               ({k: v for k, v in good.items() if k != "start"}, 0o600, "no process start time"),
                               ({**good, "pid": True}, 0o600, "no process id")):
            with self.subTest(doc=doc, mode=oct(mode)):
                self.calls.clear()
                self.write_raw(doc, mode)
                o = self.press(jobs_rec({"id": "j7"}))
                # The file's own fault, not a directory refused before it.
                self.assertEqual((o.case, o.detail), (js.UNREADABLE, why))
                self.assertEqual(self.notice_shown(), ("shell not opened: this pane's job could not be read",
                                                       "open the job's detail again in a fleet view, then try again"))
                self.assert_nothing_opened()

    def test_d4_a_link_is_not_followed(self):
        self.private_dirs()
        target = os.path.join(self.tmp.name, "t.json")
        with open(target, "w") as f:
            json.dump({"login": "ab", "job": "j7", "written_at": "x", "pid": os.getpid(), "start": MY_START}, f)
        os.chmod(target, 0o600)
        os.symlink(target, self.path())
        o = self.press(jobs_rec({"id": "j7"}))
        self.assertEqual(o.case, js.UNREADABLE)
        self.assertIn("symbolic link", o.detail or "")

    def test_d4_a_directory_open_to_others_is_not_as_the_view_keeps_it(self):
        js.write_selection(self.env, "ab", "j7")
        os.chmod(os.path.dirname(self.path()), 0o755)
        self.assertEqual(self.press(jobs_rec({"id": "j7"})).case, js.UNREADABLE)

    def test_d3_a_process_not_running_or_with_another_start_is_no_view(self):
        js.write_selection(self.env, "ab", "j7")
        for start_of in (lambda pid: None, lambda pid: "1"):
            with self.subTest():
                self.calls.clear()
                self.assertEqual(self.press(jobs_rec({"id": "j7"}), start_of=start_of).case, js.NO_VIEW)
                self.assertEqual(self.notice_shown(), ("shell not opened: no running fleet view shows a job in this pane",
                                                       "open a job's detail in a running fleet view, then try again"))
                self.assertEqual(self.reads, [])

    def test_d12_a_killed_view_of_a_closed_job_is_no_view_first(self):
        js.write_selection(self.env, "ab", "j7")
        self.assertEqual(self.press(jobs_rec(), start_of=lambda pid: None).case, js.NO_VIEW)

    def test_d5_jobs_not_read_says_the_cause_after_the_remedy(self):
        js.write_selection(self.env, "ab", "j7")
        cause = "fabric-ctl: control agent of ab did not answer " + "x" * 300
        o = self.press({"status": "failed", "why": cause})
        self.assertEqual(o.case, js.NOT_READ)
        title, body = self.notice_shown()
        self.assertEqual(title, "shell not opened: the jobs of ab could not be read")
        remedy = "try again later. Or copy the worktree path from the job's detail, if it shows one. Cause: "
        self.assertTrue(body.startswith(remedy))
        self.assertTrue(body.endswith("did not answer " + "x" * 300), "the cause is last")
        self.assertLessEqual(len(remedy), js.BODY_MAX)

    def test_d5_a_stale_answer_is_not_read_now(self):
        js.write_selection(self.env, "ab", "j7")
        self.assertEqual(self.press(jobs_rec({"id": "j7"}, status="stale")).case, js.NOT_READ)

    def test_d5_n5_one_title_two_bodies(self):
        js.write_selection(self.env, "ab", "j7")
        title = "shell not opened: ab has no open job j7"
        for jobs in (jobs_rec({"id": "j8"}), jobs_rec({"id": "j7", "state": "done"})):
            with self.subTest(jobs=jobs):
                self.calls.clear()
                self.assertEqual(self.press(jobs).case, js.NOT_LISTED)
                self.assertEqual(self.notice_shown(), (title,
                                                       "go back to the agent view, then press r to read its jobs again"))
        self.reads.clear()
        self.calls.clear()
        self.assertEqual(self.press(jobs_rec({"id": "j7"}), placed=()).case, js.NOT_PLACED)
        self.assertEqual(self.notice_shown(), (title, "go back to the board: ab is no longer placed"))
        self.assertEqual(self.reads, [], "no read is attempted for a login no longer placed")

    def test_d12_a_killed_view_of_an_unplaced_login_is_still_no_view(self):
        js.write_selection(self.env, "ab", "j7")
        self.assertEqual(self.press(jobs_rec(), placed=(), start_of=lambda pid: None).case, js.NO_VIEW)

    def test_d9_a_day_old_file_of_a_running_view_opens(self):
        js.write_selection(self.env, "ab", "j7")
        doc = self.load()
        doc["written_at"] = "2026-12-13T00:00:00Z"
        self.write_raw(doc)
        self.assertEqual(self.press(jobs_rec({"id": "j7", "worktree": "/w"})).case, js.OPENED)


class Opening(Fixture):
    def test_d1_a_split_beside_the_focused_pane_with_the_path_from_the_jobs_data(self):
        js.write_selection(self.env, "ab", "j7")
        self.assertEqual(self.press(jobs_rec({"id": "j7", "worktree": "/home/ab/projects/w t"})).case, js.OPENED)
        (argv,) = self.calls
        self.assertEqual(argv[:12], ["/x/herdr", "plugin", "pane", "open", "--plugin", "fabric.fleet",
                                     "--entrypoint", "shell", "--placement", "split", "--target-pane", PANE])
        self.assertIn("--focus", argv)
        envs = [argv[i + 1] for i, a in enumerate(argv) if a == "--env"]
        self.assertEqual(envs, ["FABRIC_SHELL_ACCOUNT=ab", "FABRIC_SHELL_JOB=j7",
                                "FABRIC_SHELL_WORKTREE=/home/ab/projects/w t"])

    def test_a_nul_in_the_path_still_opens_with_the_path_neutralised(self):
        """#83 r1 F2: a NUL cannot be carried in argv; the press must still
        end in a pane or a notice."""
        js.write_selection(self.env, "ab", "j7")
        self.assertEqual(self.press(jobs_rec({"id": "j7", "worktree": "/w/a\x00b"})).case, js.OPENED)
        env = [a for a in self.calls[0] if a.startswith("FABRIC_SHELL_WORKTREE=")][0]
        self.assertNotIn("\x00", env)
        subprocess.run(["true", env])   # the OS takes it

    def test_a_call_the_os_refuses_is_caught_not_a_traceback(self):
        """action_main's own runner: an argument the OS cannot carry is a
        failed call (the split-failed case), never a ValueError out."""
        from types import SimpleNamespace
        js.write_selection(self.env, "ab", "j7")
        self.env["HERDR_BIN_PATH"] = "/bin/tr\x00ue"
        fleet = SimpleNamespace(load_placements=lambda: {"ab": None}, fetch=lambda s, l, m: {"agents": [
            {"login": "ab", "sections": {"jobs": jobs_rec({"id": "j7", "worktree": "/w"})}}]})
        err = io.StringIO()
        import contextlib
        with contextlib.redirect_stderr(err):
            self.assertEqual(js.action_main(self.env, fleet), 0)
        self.assertIn("split-failed", err.getvalue())

    def test_d6_absent_and_null_worktree_still_open(self):
        js.write_selection(self.env, "ab", "j7")
        for job, why in (({"id": "j7"}, "absent"), ({"id": "j7", "worktree": None}, "none"),
                         ({"id": "j7", "worktree": " "}, "none")):
            with self.subTest(job=job):
                self.calls.clear()
                o = self.press(jobs_rec(job))
                self.assertEqual((o.case, o.no_path), (js.OPENED, why))
                self.assertIn(f"FABRIC_SHELL_NO_WORKTREE={why}", self.calls[0])

    def test_a_failed_split_has_its_own_notice_with_herdr_error_after_the_remedy(self):
        js.write_selection(self.env, "ab", "j7")
        self.split_rc = 1
        self.assertEqual(self.press(jobs_rec({"id": "j7", "worktree": "/w"})).case, js.SPLIT_FAILED)
        self.assertEqual(self.notice_shown(), ("shell not opened: herdr could not split this pane",
                                               "close a pane or make this one larger, then try again. "
                                               "Reason: pane too small"))

    def test_n6_through_action_main_reason_is_herdrs_or_the_decks(self):
        """D.13: a stub herdr refusing only `plugin pane open`, once with a
        message and once silently."""
        from types import SimpleNamespace
        import contextlib
        for script, reason in (("echo 'no room' >&2; exit 3", "no room"), ("exit 3", "exit status 3")):
            with self.subTest(reason=reason):
                log = os.path.join(self.tmp.name, "argv")
                stub = os.path.join(self.tmp.name, "herdr")
                with open(stub, "w") as f:
                    f.write('#!/bin/sh\nprintf "%s\\n" "$*" >> "' + log + '"\n'
                            'case "$1 $2 $3" in "plugin pane open") ' + script + ';; esac\nexit 0\n')
                os.chmod(stub, 0o700)
                self.env["HERDR_BIN_PATH"] = stub
                js.write_selection(self.env, "ab", "j7")
                fleet = SimpleNamespace(load_placements=lambda: {"ab": None}, fetch=lambda s, l, m: {"agents": [
                    {"login": "ab", "sections": {"jobs": jobs_rec({"id": "j7", "worktree": "/w"})}}]})
                with contextlib.redirect_stderr(io.StringIO()):
                    js.action_main(self.env, fleet)
                with open(log) as f:
                    shown = [l for l in f.read().splitlines() if l.startswith("notification show")]
                os.unlink(log)
                self.assertEqual(len(shown), 1, shown)
                self.assertTrue(shown[0].endswith("Reason: " + reason), shown[0])

    def test_the_file_path_is_never_trusted(self):
        js.write_selection(self.env, "ab", "j7")
        doc = self.load()
        doc["worktree"] = "/evil"
        self.write_raw(doc)
        self.press(jobs_rec({"id": "j7", "worktree": "/good"}))
        self.assertIn("FABRIC_SHELL_WORKTREE=/good", self.calls[0])


class Notices(unittest.TestCase):
    def test_d8_titles_fit_80_with_a_25_character_login_and_the_remedy_leads(self):
        login = "a" * 25
        remedies = {js.NO_FILE: "open a job's detail in a fleet view, then try again",
                    js.UNREADABLE: "open the job's detail again in a fleet view, then try again",
                    js.NO_VIEW: "open a job's detail in a running fleet view, then try again",
                    js.NOT_READ: "try again later. Or copy the worktree path from the job's detail, if it shows one. Cause: ",
                    js.NOT_LISTED: "go back to the agent view, then press r to read its jobs again",
                    js.NOT_PLACED: "go back to the board: " + login + " is no longer placed",
                    js.SPLIT_FAILED: "close a pane or make this one larger, then try again. Reason: "}
        for case, remedy in remedies.items():
            title, body = js.notice(js.Outcome(case, login, "j12345", detail="c" * 300))
            self.assertTrue(title.startswith("shell not opened: "), title)
            self.assertLessEqual(len(title), js.TITLE_MAX, title)
            # The remedy leads and is whole inside herdr's 240, however long
            # the cause after it.
            self.assertTrue(body.startswith(remedy), (case, body[:60]))
            self.assertLessEqual(len(remedy), js.BODY_MAX)

    def test_n4_with_a_300_character_cause_keeps_the_remedy_whole_within_240(self):
        title, body = js.notice(js.Outcome(js.NOT_READ, "ab", "j7", detail="c" * 300))
        self.assertEqual(body[:js.BODY_MAX].count("Cause: "), 1)
        self.assertTrue(body[:js.BODY_MAX].startswith(
            "try again later. Or copy the worktree path from the job's detail, if it shows one. Cause: "))


class Pane(unittest.TestCase):
    def run_pane(self, env, status):
        out, called = io.StringIO(), []

        def call(argv):
            called.append(argv)
            return status
        rc = js.pane_main(env, out, io.StringIO("\n"), call)
        return rc, out.getvalue().splitlines(), called

    def test_d1_the_path_alone_on_its_line_then_moveto_the_account(self):
        rc, lines, called = self.run_pane({"FABRIC_SHELL_ACCOUNT": "ab", "FABRIC_SHELL_JOB": "j7",
                                           "FABRIC_SHELL_WORKTREE": "/home/ab/projects/x"}, 0)
        self.assertEqual((rc, lines), (0, ["worktree of job j7:", "/home/ab/projects/x"]))
        self.assertEqual(called[0][1:], ["ab"])
        self.assertTrue(called[0][0].endswith("moveto"))

    def test_d6_why_there_is_no_path(self):
        _, absent, _ = self.run_pane({"FABRIC_SHELL_ACCOUNT": "ab", "FABRIC_SHELL_JOB": "j7",
                                      "FABRIC_SHELL_NO_WORKTREE": "absent"}, 0)
        self.assertEqual(absent, ["job j7: this account does not send the worktree path; run `fabric-jobs show j7` to see it"])
        _, none, _ = self.run_pane({"FABRIC_SHELL_ACCOUNT": "ab", "FABRIC_SHELL_JOB": "j7",
                                    "FABRIC_SHELL_NO_WORKTREE": "none"}, 0)
        self.assertEqual(none, ["no worktree is recorded for job j7"])

    def test_d7_a_non_zero_end_holds_the_pane_with_its_status(self):
        rc, lines, _ = self.run_pane({"FABRIC_SHELL_ACCOUNT": "ab", "FABRIC_SHELL_JOB": "j7",
                                      "FABRIC_SHELL_WORKTREE": "/w"}, 1)
        self.assertEqual(rc, 1)
        self.assertEqual(lines[-1], "moveto ab ended with status 1; press Enter to close this pane")
        rc, lines, _ = self.run_pane({"FABRIC_SHELL_ACCOUNT": "ab", "FABRIC_SHELL_JOB": "j7",
                                      "FABRIC_SHELL_WORKTREE": "/w"}, -9)
        self.assertEqual(lines[-1], "moveto ab ended with status 137; press Enter to close this pane")
        _, lines, _ = self.run_pane({"FABRIC_SHELL_ACCOUNT": "ab", "FABRIC_SHELL_JOB": "j7",
                                     "FABRIC_SHELL_WORKTREE": "/w"}, 127)
        self.assertEqual(lines[-1], "moveto ab ended with status 127; press Enter to close this pane",
                         "a shell moveto entered can end with 127: H1, never the bare line")

    def test_h2_no_valid_account_runs_nothing_and_holds_with_the_bare_line(self):
        for account, said in (("", "no account given"), ("a/b", "not a valid account name: a/b")):
            with self.subTest(account=account):
                rc, lines, called = self.run_pane({"FABRIC_SHELL_ACCOUNT": account, "FABRIC_SHELL_JOB": "j7",
                                                   "FABRIC_SHELL_WORKTREE": "/w"}, 0)
                self.assertEqual((called, lines[-2:]), ([], [said, "press Enter to close this pane"]))
                self.assertNotEqual(rc, 0)

    def test_a_call_that_cannot_start_moveto_says_why_then_the_bare_line(self):
        def call(argv):
            raise FileNotFoundError(2, "No such file or directory")
        out = io.StringIO()
        rc = js.pane_main({"FABRIC_SHELL_ACCOUNT": "ab", "FABRIC_SHELL_JOB": "j7", "FABRIC_SHELL_WORKTREE": "/w"},
                          out, io.StringIO("\n"), call)
        self.assertEqual(out.getvalue().splitlines()[-2:],
                         ["moveto: No such file or directory", "press Enter to close this pane"])
        self.assertEqual(rc, 127)

    def test_d10_escapes_in_the_path_are_neutralised(self):
        _, lines, _ = self.run_pane({"FABRIC_SHELL_ACCOUNT": "ab", "FABRIC_SHELL_JOB": "j7",
                                     "FABRIC_SHELL_WORKTREE": "/w/\x1b]0;pwn\x07a\x01b‮c"}, 0)
        self.assertFalse(any(ord(c) < 32 or c == "‮" for c in lines[1]), repr(lines[1]))

    def test_an_account_that_is_not_a_login_runs_nothing(self):
        rc, lines, called = self.run_pane({"FABRIC_SHELL_ACCOUNT": "-x; rm", "FABRIC_SHELL_JOB": "j7"}, 0)
        self.assertEqual(called, [])
        self.assertNotEqual(rc, 0)


HERDR = os.environ.get("FLEETDECK_TEST_HERDR") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "target", "debug", "agent-fabric-fleetdeck")
TOAST = '[ui.toast]\ndelivery = "herdr"\n'


def shell(key: str) -> str:
    return f'[[keys.command]]\nkey = "{key}"\ntype = "plugin_action"\ncommand = "fabric.fleet.shell"\n'


class KeyStateLogic(unittest.TestCase):
    """key_state's own reading of herdr's answer, with herdr stood in for:
    which index is ours, the appended block's index, and no answer."""

    def test_ours_is_bound_unless_herdr_names_its_index(self):
        text = TOAST + '[[keys.command]]\nkey = "prefix+y"\ntype = "shell"\ncommand = "x"\n' + shell("prefix+q")
        self.assertEqual(js.key_state(text, lambda _: []), (js.BOUND, "prefix+q"))
        said = "prefix+q: kept keys.new_tab, disabled keys.command[1].key"
        self.assertEqual(js.key_state(text, lambda _: [said]), (js.HELD, said))
        self.assertEqual(js.key_state(text, lambda _: ["… keys.command[10].key"])[0], js.BOUND)

    def test_unbound_asks_about_the_appended_index(self):
        text = TOAST + '[[keys.command]]\nkey = "prefix+y"\ntype = "shell"\ncommand = "echo done by me"\n'
        asked = []
        state = js.key_state(text, lambda t: asked.append(t) or ["prefix+t: kept keys.x, disabled keys.command[1].key"])
        self.assertEqual(state[0], js.TAKEN)
        self.assertTrue(asked[0].endswith(js.KEY_BLOCK))
        self.assertEqual(js.key_state(text, lambda _: ["… keys.command[0].key"]), (js.FREE, ""))

    def test_only_a_line_that_disables_our_index_counts(self):
        """#83 r5 F15: herdr names the kept binding too, and warns about an
        entry it keeps."""
        text = TOAST + shell("prefix+t") + '[[keys.command]]\nkey = "prefix+t"\ntype = "shell"\ncommand = "x"\n'
        kept = "prefix+t: kept keys.command[0].key, disabled keys.command[1].key"
        self.assertEqual(js.key_state(text, lambda _: [kept]), (js.BOUND, "prefix+t"))
        popup = "popup size on non-popup custom command: keys.command[0]; ignoring width and height"
        self.assertEqual(js.key_state(text, lambda _: [popup]), (js.BOUND, "prefix+t"))
        listed = TOAST + ('[[keys.command]]\nkey = ["", "prefix+t"]\ntype = "plugin_action"\n'
                          'command = "fabric.fleet.shell"\n')
        self.assertEqual(js.key_state(listed, lambda _: []), (js.BOUND, "prefix+t"))

    def test_a_list_with_a_disabled_key_is_bound_unnamed_or_held_by_count(self):
        """#83 r6 F18, r7 F19 F20: herdr says one line per key it disables,
        by its own label, and its unsafe line quotes a key it keeps; so a
        list is never named from those lines, only counted. These are its
        lines, read from `config check` on this fork's debug build."""
        def entry(keys):
            return TOAST + (f'[[keys.command]]\nkey = {keys}\ntype = "plugin_action"\n'
                            'command = "fabric.fleet.shell"\n')
        partial = (('["prefix+y", "prefix+t"]', ["prefix+y: kept keys.new_tab, disabled keys.command[0].key"]),
                   ('["t", "prefix+t"]', ['unsafe direct keybinding: keys.command[0].key = "t" would intercept '
                                          'typing; use "prefix+t" to require the prefix; disabling binding']),
                   ('["Space", "prefix+space"]', ['unsafe direct keybinding: keys.command[0].key = "space" would '
                                                  'intercept typing; use "prefix+space" to require the prefix; '
                                                  'disabling binding']))
        for keys, lines in partial:
            with self.subTest(keys=keys):
                self.assertEqual(js.key_state(entry(keys), lambda _, l=lines: l)[0], js.PARTIAL)
        both = "prefix+shift+y: kept keys.new_tab, disabled keys.command[0].key"
        self.assertEqual(js.key_state(entry('["prefix+Y", "prefix+shift+y"]'), lambda _: [both, both])[0], js.HELD)
        own = "prefix+shift+t: kept keys.command[0].key, disabled keys.command[0].key"
        self.assertEqual(js.key_state(entry('["prefix+T", "prefix+shift+t"]'), lambda _: [own]),
                         (js.BOUND, "prefix+T"))

    def test_setup_leaves_a_partly_bound_action_as_it_is(self):
        """#83 r7 risk: PARTIAL must not fall through to appending a second
        binding."""
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "config.toml")
            text = TOAST + ('[[keys.command]]\nkey = ["t", "prefix+t"]\ntype = "plugin_action"\n'
                            'command = "fabric.fleet.shell"\n')
            with open(path, "w") as f:
                f.write(text)
            real = js.herdr_check
            js.herdr_check = lambda env, path=None: (lambda _: ["config: issues found",
                                                                'unsafe direct keybinding: keys.command[0].key = "t"'
                                                                ' would intercept typing; disabling binding'])
            try:
                out = io.StringIO()
                rc = js.setup_main(["--write"], {"HERDR_CONFIG_PATH": path}, out)
            finally:
                js.herdr_check = real
            with open(path) as f:
                self.assertEqual((rc, f.read()), (0, text), out.getvalue())

    def test_only_a_plugin_action_entry_is_the_action(self):
        """#83 r5 pre-existing: with another type herdr runs a shell
        command named fabric.fleet.shell."""
        for typ in ('type = "shell"\n', ""):
            text = TOAST + f'[[keys.command]]\nkey = "prefix+q"\n{typ}command = "fabric.fleet.shell"\n'
            self.assertNotEqual(js.key_state(text, lambda _: [])[0], js.BOUND)

    def test_no_answer_names_nothing(self):
        self.assertEqual(js.key_state(TOAST + shell("prefix+t"), lambda _: None)[0], js.UNCHECKED)
        self.assertEqual(js.key_state(TOAST, lambda _: None)[0], js.UNCHECKED)


class AskingHerdr(unittest.TestCase):
    """herdr_check against a stand-in herdr that records how it was asked:
    #83 r5 F16 (the view writes nothing) and F17 (only a checked answer)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.bin = os.path.join(self.tmp.name, "herdr")
        self.log = os.path.join(self.tmp.name, "asked")
        self.scratch = os.path.join(self.tmp.name, "tmp")
        os.mkdir(self.scratch)
        self.config = os.path.join(self.tmp.name, "config.toml")
        with open(self.config, "w") as f:
            f.write(TOAST + shell("prefix+t"))

    def tearDown(self):
        self.tmp.cleanup()

    def herdr(self, answer: str):
        with open(self.bin, "w") as f:
            f.write("#!/bin/sh\n"
                    f'printf "%s %s\\n" "$HERDR_CONFIG_PATH" "${{HERDR_ENV:-}}" >> {self.log}\n'
                    f"printf '{answer}'\n")
        os.chmod(self.bin, 0o700)

    def asked(self) -> list[str]:
        if not os.path.exists(self.log):
            return []
        with open(self.log) as f:
            return f.read().splitlines()

    def env(self):
        return {"HERDR_CONFIG_PATH": self.config, "HERDR_BIN_PATH": self.bin, "HERDR_ENV": "1",
                "PATH": "/usr/bin:/bin", "TMPDIR": self.scratch}

    def test_the_view_asks_about_the_operators_file_and_writes_nothing(self):
        self.herdr("config: ok\\n")
        old = os.environ.get("TMPDIR")
        os.environ["TMPDIR"] = self.scratch
        try:
            import tempfile as tf
            tf.tempdir = None
            self.assertEqual(js.bound_key(self.env()), "prefix+t")
        finally:
            if old is None:
                os.environ.pop("TMPDIR", None)
            else:
                os.environ["TMPDIR"] = old
            tf.tempdir = None
        self.assertEqual(self.asked(), [f"{self.config} "], "the real file, and HERDR_ENV not passed on")
        self.assertEqual(os.listdir(self.scratch), [])

    def test_an_unbound_view_does_not_ask(self):
        self.herdr("config: ok\\n")
        with open(self.config, "w") as f:
            f.write(TOAST)
        self.assertIsNone(js.bound_key(self.env()))
        self.assertEqual(self.asked(), [])

    def test_only_a_checked_answer_counts(self):
        for answer in ("config: issues found\\nconfig parse error: bad; using defaults\\n",
                       "usage: agent-fabric-fleetdeck config check\\n", ""):
            with self.subTest(answer=answer):
                self.herdr(answer)
                self.assertIsNone(js.herdr_check(self.env(), path=self.config)("x"))
                self.assertIsNone(js.bound_key(self.env()))
        self.herdr("config: issues found\\nunknown config key keys.x; ignoring key\\n")
        self.assertEqual(js.herdr_check(self.env(), path=self.config)("x")[0], "config: issues found")


@unittest.skipUnless(os.access(HERDR, os.X_OK), f"no herdr build at {HERDR} (set FLEETDECK_TEST_HERDR)")
class KeySetup(unittest.TestCase):
    """D.8's second half against herdr's own `config check`: the key is
    bound only where notices are shown and herdr keeps it; the toast
    setting is never changed. These cases are herdr's rules, asked of
    herdr, so each is a fact about the build under test."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "config.toml")
        self.env = {"HERDR_CONFIG_PATH": self.path, "HERDR_BIN_PATH": HERDR, "PATH": os.environ.get("PATH", "")}

    def tearDown(self):
        self.tmp.cleanup()

    def setup(self, text, *args):
        with open(self.path, "w") as f:
            f.write(text)
        out = io.StringIO()
        rc = js.setup_main(list(args), self.env, out)
        with open(self.path) as f:
            return rc, out.getvalue(), f.read()

    def test_toast_off_binds_nothing_and_names_the_setting(self):
        for text in ("", '[ui.toast]\ndelivery = "terminal"\n'):
            with self.subTest(text=text):
                rc, said, after = self.setup(text, "--write")
                self.assertEqual((rc, after), (1, text))
                self.assertIn('ui.toast.delivery = "herdr"', said)
                self.assertIsNone(js.bound_key(self.env))

    def test_herdr_delivery_binds_once_on_write(self):
        rc, said, after = self.setup(TOAST)
        self.assertEqual((rc, after), (0, TOAST), "without --write nothing is written")
        rc, said, after = self.setup(TOAST, "--write")
        self.assertEqual(rc, 0, said)
        self.assertTrue(after.startswith(TOAST) and after.endswith(js.KEY_BLOCK))
        self.assertEqual(js.bound_key(self.env), "prefix+t")
        rc, said, again = self.setup(after, "--write")
        self.assertEqual((rc, again), (0, after))
        self.assertIn("already bound to prefix+t; nothing written", said)

    def test_keys_herdr_disables_are_never_named(self):
        """#83 r1 F6, r2 F9, r2b F11, r3 F12, r4 F13: each was a rule of
        herdr's copied here wrongly; herdr now answers for itself."""
        for text in (TOAST + '[keys]\nnew_tab = "prefix+t"\n' + shell("prefix+t"),
                     TOAST + shell("Prefix+t"),
                     TOAST + shell("t"),
                     TOAST + '[keys]\nprefix = "ctrl+b"\n' + shell("ctrl+b"),
                     TOAST + '[keys]\nprefix = "t"\n' + shell("prefix+t")):
            with self.subTest(text=text):
                rc, said, _ = self.setup(text)
                self.assertIsNone(js.bound_key(self.env), said)
                self.assertEqual(rc, 1)
                self.assertIn("herdr disables every key it lists", said)

    def test_keys_herdr_keeps_are_named_as_spelled(self):
        for key, extra in (("prefix+t+ctrl", ""), ("prefix+T", ""), ("prefix+ctrl+6", '[keys]\nprefix = "n"\n')):
            with self.subTest(key=key):
                self.setup(TOAST + extra + shell(key))
                self.assertEqual(js.bound_key(self.env), key)

    def test_a_list_with_one_key_disabled_is_bound_but_not_named(self):
        rc, said, _ = self.setup(TOAST + '[keys]\nnew_tab = "prefix+y"\n' + '[[keys.command]]\n'
                                 'key = ["prefix+y", "prefix+t"]\ntype = "plugin_action"\n'
                                 'command = "fabric.fleet.shell"\n')
        self.assertEqual(rc, 0, said)
        self.assertIsNone(js.bound_key(self.env))
        self.setup(TOAST + '[keys]\nnew_tab = "prefix+shift+y"\n' + '[[keys.command]]\n'
                   'key = ["prefix+Y", "prefix+shift+y"]\ntype = "plugin_action"\ncommand = "fabric.fleet.shell"\n')
        self.assertIsNone(js.bound_key(self.env))

    def test_a_key_held_by_another_is_left_alone_and_said(self):
        for text in (TOAST + '[keys]\nnew_tab = "prefix+t"\n',
                     TOAST + '[keys]\nprefix = "t"\n',
                     TOAST + '[[keys.command]]\nkey = "prefix+t"\ntype = "shell"\ncommand = "echo done by me"\n'):
            with self.subTest(text=text):
                rc, said, after = self.setup(text, "--write")
                self.assertEqual((rc, after), (1, text), said)
                self.assertIn("prefix+t not bound: it cannot be added to", said)

    def test_a_free_key_beside_a_navigate_field_is_bound(self):
        rc, said, _ = self.setup(TOAST + '[keys]\nnavigate_pane_left = "alt+h"\n', "--write")
        self.assertEqual(rc, 0, said)

    def test_an_inline_command_array_is_not_appended_to(self):
        text = TOAST + '[keys]\ncommand = []\n'
        rc, said, after = self.setup(text, "--write")
        self.assertEqual((rc, after), (1, text))

    def test_herdr_missing_binds_and_names_nothing(self):
        self.env["HERDR_BIN_PATH"] = os.path.join(self.tmp.name, "no-herdr")
        self.env["PATH"] = self.tmp.name
        rc, said, after = self.setup(TOAST, "--write")
        self.assertEqual((rc, after), (1, TOAST))
        self.assertIsNone(js.bound_key(self.env))


class SetupLines(unittest.TestCase):
    """D.13: one line per outcome of `bind-shell-key`, each from a config
    fixture, herdr's `config check` stubbed through herdr_check."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "config.toml")
        self.env = {"HERDR_CONFIG_PATH": self.path}
        self.real = js.herdr_check
        self.asked = []

    def tearDown(self):
        js.herdr_check = self.real
        self.tmp.cleanup()

    def stub(self, lines):
        def check(text):
            self.asked.append(text)
            return lines
        js.herdr_check = lambda env, path=None: check

    def run_setup(self, text, *args, write_file=True):
        if write_file:
            with open(self.path, "w") as f:
                f.write(text)
        out = io.StringIO()
        rc = js.setup_main(list(args), self.env, out)
        return rc, out.getvalue()

    def test_s1_unreadable_config(self):
        os.mkdir(self.path)
        rc, said = self.run_setup("", write_file=False)
        self.assertEqual((rc, said), (1, f"prefix+t not bound: {self.path} could not be read (Is a directory)\n"))

    def test_s2_toast_not_herdr(self):
        rc, said = self.run_setup("")
        self.assertEqual((rc, said), (1, f'prefix+t not bound: the key\'s notices need ui.toast.delivery = "herdr" in '
                                         f"{self.path}, and the value is now off (the default). Change that setting "
                                         "yourself, then run this command again\n"))
        rc, said = self.run_setup('[ui.toast]\ndelivery = "terminal"\n')
        self.assertIn("and the value is now terminal.", said)

    def test_s3_not_toml(self):
        rc, said = self.run_setup(TOAST + "[[")
        self.assertEqual(rc, 1)
        self.assertTrue(said.startswith(f"prefix+t not bound: {self.path} is not valid TOML ("), said)
        self.assertEqual(said.count("\n"), 1)

    def test_s4_herdr_could_not_check(self):
        self.env.update({"PATH": self.tmp.name})
        rc, said = self.run_setup(TOAST + shell("prefix+t"))
        self.assertEqual((rc, said), (1, f"prefix+t not bound: herdr could not check {self.path}, or ignored the "
                                         "whole file. Run `agent-fabric-fleetdeck config check` to see why\n"))

    def test_s5_already_bound(self):
        self.stub(["config: ok"])
        self.assertEqual(self.run_setup(TOAST + shell("prefix+t")),
                         (0, "fabric.fleet.shell is already bound to prefix+t; nothing written\n"))

    def test_s6_partly_disabled(self):
        self.stub(["config: issues found", "unsafe: keys.command[0].key = \"t\"; disabling binding"])
        text = TOAST + '[[keys.command]]\nkey = ["t", "prefix+t"]\ntype = "plugin_action"\ncommand = "fabric.fleet.shell"\n'
        rc, said = self.run_setup(text)
        self.assertEqual((rc, said), (0, f"the action fabric.fleet.shell is bound in {self.path}, but herdr disables "
                                         "some of the keys it lists, so the footer and the help screen show none of "
                                         "them. Nothing written. To have the key shown, list one key only. herdr said: "
                                         "unsafe: keys.command[0].key = \"t\"; disabling binding\n"))

    def test_s7_every_key_disabled(self):
        self.stub(["config: issues found", "keys.command[0].key disabled"])
        rc, said = self.run_setup(TOAST + shell("t"))
        self.assertEqual((rc, said), (1, f"prefix+t not bound: the action fabric.fleet.shell is in {self.path}, but "
                                         "herdr disables every key it lists. Bind it to a key herdr accepts, then run "
                                         "this command again. herdr said: keys.command[0].key disabled\n"))

    def test_s7a_an_entry_with_no_key_is_decided_before_herdr_is_asked(self):
        self.stub(["config: ok"])
        for entry in ('type = "plugin_action"\ncommand = "fabric.fleet.shell"\n',
                      'key = ""\ntype = "plugin_action"\ncommand = "fabric.fleet.shell"\n',
                      'key = []\ntype = "plugin_action"\ncommand = "fabric.fleet.shell"\n'):
            with self.subTest(entry=entry):
                rc, said = self.run_setup(TOAST + "[[keys.command]]\n" + entry)
                self.assertEqual((rc, said), (1, f"prefix+t not bound: the action fabric.fleet.shell is in {self.path}, "
                                                 'but its entry lists no key. Add key = "prefix+t" to that entry, or '
                                                 "remove the entry, then run this command again\n"))
        self.assertEqual(self.asked, [], "herdr is never asked")
        self.assertEqual(js.key_state(TOAST + "[[keys.command]]\n" + entry, lambda _: self.fail("asked"))[0], js.NO_KEY)
        # Another entry with a key decides, as before.
        text = TOAST + "[[keys.command]]\n" + entry + shell("prefix+t")
        self.assertEqual(js.key_state(text, lambda _: ["config: ok"]), (js.BOUND, "prefix+t"))

    def test_s8_cannot_be_added_by_the_deck_or_by_herdr(self):
        self.stub(["config: ok"])
        rc, said = self.run_setup(TOAST + "[keys.command]\nkey = 1\n")
        self.assertEqual((rc, said), (1, f"prefix+t not bound: it cannot be added to {self.path}. Reason: a "
                                         "[[keys.command]] table added at the end of the file would not be valid TOML\n"))
        self.stub(["config: issues found", "keys.command[0].key = prefix+t: reserved; disabling binding"])
        rc, said = self.run_setup(TOAST)
        self.assertEqual((rc, said), (1, f"prefix+t not bound: it cannot be added to {self.path}. Reason: "
                                         "keys.command[0].key = prefix+t: reserved; disabling binding\n"))

    def test_s9_free_without_write_prints_the_block_with_k3(self):
        self.stub(["config: ok"])
        rc, said = self.run_setup(TOAST)
        self.assertEqual((rc, said), (0, f"prefix+t can be bound: add the lines below to {self.path}, or run this "
                                         f"command again with --write:\n{js.KEY_BLOCK}"))
        self.assertIn('description = "open the account\'s shell for the selected job"', said)

    def test_s10_written(self):
        self.stub(["config: ok"])
        rc, said = self.run_setup(TOAST, "--write")
        self.assertEqual((rc, said), (0, f"prefix+t bound in {self.path}. Run `agent-fabric-fleetdeck server "
                                         "reload-config`; fleet views opened after that show the key in their footer\n"))
        with open(self.path) as f:
            self.assertEqual(f.read(), TOAST + js.KEY_BLOCK)


if __name__ == "__main__":
    unittest.main()
