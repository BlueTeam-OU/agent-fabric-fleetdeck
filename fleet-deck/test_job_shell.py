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
        self.assertEqual(self.notice_shown(), ("no job open in this pane: not opened",
                                               "open a job's detail, then press again"))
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
                self.assertEqual(self.notice_shown()[0], "this pane's job could not be read: not opened")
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
                self.assertEqual(self.notice_shown(), ("no job view runs in this pane: not opened",
                                                       "open a job's detail, then press again"))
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
        self.assertEqual(title, "jobs of ab not read: not opened")
        self.assertTrue(body.startswith("try again later: "))
        self.assertIn("did not answer", body)

    def test_d5_a_stale_answer_is_not_read_now(self):
        js.write_selection(self.env, "ab", "j7")
        self.assertEqual(self.press(jobs_rec({"id": "j7"}, status="stale")).case, js.NOT_READ)

    def test_d5_a_closed_job_and_an_unplaced_login_are_not_open_jobs(self):
        js.write_selection(self.env, "ab", "j7")
        for jobs in (jobs_rec({"id": "j8"}), jobs_rec({"id": "j7", "state": "done"})):
            with self.subTest(jobs=jobs):
                self.calls.clear()
                self.assertEqual(self.press(jobs).case, js.NOT_LISTED)
                self.assertEqual(self.notice_shown(), ("ab j7 is not an open job: not opened",
                                                       "back to the agent view"))
        self.reads.clear()
        self.calls.clear()
        self.assertEqual(self.press(jobs_rec({"id": "j7"}), placed=()).case, js.NOT_LISTED)
        self.assertEqual(self.reads, [], "no read is attempted for a login no longer placed")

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
        self.assertEqual(self.notice_shown(), ("herdr could not split this pane: not opened",
                                               "make room, then press again: pane too small"))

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
        remedies = {js.NO_FILE: "open a job's detail, then press again",
                    js.UNREADABLE: "open the job again in a fleet view",
                    js.NO_VIEW: "open a job's detail, then press again",
                    js.NOT_READ: "try again later: ",
                    js.NOT_LISTED: "back to the agent view",
                    js.SPLIT_FAILED: "make room, then press again: "}
        for case, remedy in remedies.items():
            title, body = js.notice(js.Outcome(case, login, "j123456789", detail="c" * 300))
            self.assertLessEqual(len(title), js.TITLE_MAX, title)
            # The remedy leads and is whole inside herdr's 240, however long
            # the cause after it.
            self.assertTrue(body.startswith(remedy), (case, body[:60]))
            self.assertLessEqual(len(remedy), js.BODY_MAX)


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
        self.assertEqual((rc, lines), (0, ["job j7 worktree:", "/home/ab/projects/x"]))
        self.assertEqual(called[0][1:], ["ab"])
        self.assertTrue(called[0][0].endswith("moveto"))

    def test_d6_why_there_is_no_path(self):
        _, absent, _ = self.run_pane({"FABRIC_SHELL_ACCOUNT": "ab", "FABRIC_SHELL_JOB": "j7",
                                      "FABRIC_SHELL_NO_WORKTREE": "absent"}, 0)
        self.assertEqual(absent, ["job j7: worktree path not sent yet; `fabric-jobs show j7` gives it"])
        _, none, _ = self.run_pane({"FABRIC_SHELL_ACCOUNT": "ab", "FABRIC_SHELL_JOB": "j7",
                                    "FABRIC_SHELL_NO_WORKTREE": "none"}, 0)
        self.assertEqual(none, ["job j7 has no worktree on record"])

    def test_d7_a_non_zero_end_holds_the_pane_with_its_status(self):
        rc, lines, _ = self.run_pane({"FABRIC_SHELL_ACCOUNT": "ab", "FABRIC_SHELL_JOB": "j7",
                                      "FABRIC_SHELL_WORKTREE": "/w"}, 1)
        self.assertEqual(rc, 1)
        self.assertEqual(lines[-1], "ab's shell ended (status 1); Enter closes this pane")
        rc, lines, _ = self.run_pane({"FABRIC_SHELL_ACCOUNT": "ab", "FABRIC_SHELL_JOB": "j7",
                                      "FABRIC_SHELL_WORKTREE": "/w"}, -9)
        self.assertEqual(lines[-1], "ab's shell ended (status 137); Enter closes this pane")

    def test_d10_escapes_in_the_path_are_neutralised(self):
        _, lines, _ = self.run_pane({"FABRIC_SHELL_ACCOUNT": "ab", "FABRIC_SHELL_JOB": "j7",
                                     "FABRIC_SHELL_WORKTREE": "/w/\x1b]0;pwn\x07a\x01b‮c"}, 0)
        self.assertFalse(any(ord(c) < 32 or c == "‮" for c in lines[1]), repr(lines[1]))

    def test_an_account_that_is_not_a_login_runs_nothing(self):
        rc, lines, called = self.run_pane({"FABRIC_SHELL_ACCOUNT": "-x; rm", "FABRIC_SHELL_JOB": "j7"}, 0)
        self.assertEqual(called, [])
        self.assertNotEqual(rc, 0)


class KeySetup(unittest.TestCase):
    """D.8's second half: the key is bound only where notices are shown,
    and the toast setting is never changed."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "config.toml")
        self.env = {"HERDR_CONFIG_PATH": self.path}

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
        text = '[ui.toast]\ndelivery = "herdr"\n'
        rc, said, after = self.setup(text)
        self.assertEqual((rc, after), (0, text), "without --write nothing is written")
        rc, said, after = self.setup(text, "--write")
        self.assertEqual(rc, 0)
        self.assertTrue(after.startswith(text) and after.endswith(js.KEY_BLOCK))
        self.assertEqual(js.bound_key(self.env), "prefix+t")
        rc, said, again = self.setup(after, "--write")
        self.assertEqual((rc, again), (0, after))
        self.assertIn("already bound", said)

    def test_a_named_action_on_the_key_takes_it_and_the_footer_names_nothing(self):
        """#83 r1 F6: herdr's [keys] fields win over custom commands."""
        base = '[ui.toast]\ndelivery = "herdr"\n[keys]\nnew_tab = "prefix+t"\n'
        rc, said, after = self.setup(base, "--write")
        self.assertEqual((rc, after), (1, base))
        self.assertIn("keys.new_tab", said)
        bound = base + js.KEY_BLOCK
        self.setup(bound)
        self.assertIsNone(js.bound_key(self.env), "a binding herdr disables is never named")

    def test_list_valued_keys_match_and_report_a_key_not_a_list(self):
        text = ('[ui.toast]\ndelivery = "herdr"\n[[keys.command]]\nkey = ["prefix+y", "prefix+t"]\n'
                'type = "plugin_action"\ncommand = "fabric.fleet.shell"\n')
        self.setup(text)
        self.assertEqual(js.bound_key(self.env), "prefix+y")
        other = ('[ui.toast]\ndelivery = "herdr"\n[[keys.command]]\nkey = ["prefix+t"]\n'
                 'type = "plugin_action"\ncommand = "x.y"\n')
        self.assertEqual(self.setup(other, "--write")[0], 1)

    def test_an_uppercase_letter_is_shift_as_herdr_reads_it(self):
        """#83 r2 F9: prefix+T is shift+t to herdr, never prefix+t."""
        self.assertEqual(js.key_combo("prefix+T"), "prefix+shift+t")
        self.assertEqual(js.key_combo("ctrl+alt+Tab"), js.key_combo("alt+ctrl+tab"))

    def test_keys_herdr_rejects_or_aliases(self):
        """#83 r2b F11: herdr takes `prefix+` only lowercase, and reads its
        modifier and key aliases as one key."""
        self.assertEqual(js.key_combo("Prefix+t"), "")
        self.assertEqual(js.key_combo("prefix+x+t"), "")
        self.assertEqual(js.key_combo("control+t"), js.key_combo("ctrl+t"))
        self.assertEqual(js.key_combo("option+t"), js.key_combo("alt+t"))
        self.assertEqual(js.key_combo("cmd+t"), js.key_combo("super+t"))
        self.assertEqual(js.key_combo("prefix+Return"), js.key_combo("prefix+enter"))
        self.assertNotEqual(js.key_combo("prefix+t"), js.key_combo("t"))
        bad = ('[ui.toast]\ndelivery = "herdr"\n[[keys.command]]\nkey = "Prefix+t"\n'
               'type = "plugin_action"\ncommand = "fabric.fleet.shell"\n')
        self.setup(bad)
        self.assertIsNone(js.bound_key(self.env), "a binding herdr disables is never named")
        for named in ('new_tab = "Prefix+t"', 'navigate_pane_left = "prefix+t"'):
            with self.subTest(named=named):
                rc, said, _ = self.setup(f'[ui.toast]\ndelivery = "herdr"\n[keys]\n{named}\n', "--write")
                self.assertEqual(rc, 0, said)
        mine = ('[ui.toast]\ndelivery = "herdr"\n[[keys.command]]\nkey = "prefix+T"\n'
                'type = "plugin_action"\ncommand = "fabric.fleet.shell"\n')
        self.setup(mine)
        self.assertEqual(js.bound_key(self.env), "prefix+T", "the footer names the key as it is bound")
        other = '[ui.toast]\ndelivery = "herdr"\n[keys]\nnew_tab = "prefix+T"\n'
        rc, said, after = self.setup(other, "--write")
        self.assertEqual(rc, 0, said)
        self.assertEqual(js.bound_key(self.env), "prefix+t")

    def test_herdr_reads_a_modifier_anywhere_and_f_keys_as_numbers(self):
        """#83 r3 F12."""
        self.assertEqual(js.key_combo("t+ctrl"), js.key_combo("ctrl+t"))
        self.assertEqual(js.key_combo("prefix+t+ctrl"), js.key_combo("prefix+ctrl+t"))
        self.assertEqual(js.key_combo("prefix+f05"), js.key_combo("prefix+f5"))
        for bad in ("prefix+foo", "prefix+f256", "prefix+f\u0665", "prefix+t+u", "prefix++t", "ctrl++x"):
            with self.subTest(bad=bad):
                self.assertEqual(js.key_combo(bad), "")
        mine = ('[ui.toast]\ndelivery = "herdr"\n[[keys.command]]\nkey = "prefix+t+ctrl"\n'
                'type = "plugin_action"\ncommand = "fabric.fleet.shell"\n')
        rc, said, _ = self.setup(mine)
        self.assertEqual((rc, js.bound_key(self.env)), (0, "prefix+t+ctrl"), said)

    def test_keys_herdr_disables_are_never_named_and_say_why(self):
        """#83 r3 pre-existing: a direct unmodified key takes typing, and
        prefix+<the prefix key> is reserved; herdr disables both."""
        for key, prefix in (("t", ""), ("T", ""), ("prefix+ctrl+6", ""), ("prefix+f12", 'prefix = "f12"\n')):
            with self.subTest(key=key):
                text = (f'[ui.toast]\ndelivery = "herdr"\n[keys]\n{prefix}[[keys.command]]\nkey = "{key}"\n'
                        'type = "plugin_action"\ncommand = "fabric.fleet.shell"\n')
                rc, said, _ = self.setup(text)
                self.assertIsNone(js.bound_key(self.env))
                self.assertEqual(rc, 1)
        rc, said, _ = self.setup('[ui.toast]\ndelivery = "herdr"\n[[keys.command]]\nkey = "Prefix+t"\n'
                                 'type = "plugin_action"\ncommand = "fabric.fleet.shell"\n')
        self.assertIn("which herdr cannot bind", said)
        self.assertNotIn("prefix+t is bound to", said)

    def test_an_inline_command_array_is_not_appended_to(self):
        text = '[ui.toast]\ndelivery = "herdr"\n[keys]\ncommand = []\n'
        rc, said, after = self.setup(text, "--write")
        self.assertEqual((rc, after), (1, text))

    def test_a_key_taken_by_another_command_is_left_alone(self):
        text = ('[ui.toast]\ndelivery = "herdr"\n[[keys.command]]\nkey = "prefix+t"\n'
                'type = "plugin_action"\ncommand = "x.y"\n')
        rc, said, after = self.setup(text, "--write")
        self.assertEqual((rc, after), (1, text))
        self.assertIn("x.y", said)


if __name__ == "__main__":
    unittest.main()
