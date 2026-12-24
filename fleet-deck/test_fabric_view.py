"""fabric_view: input, the refresh rule, and where its data comes from."""

import json
import os
import re
import tempfile
import unittest

import fabric_view as fv
from deck_tabs import PANE_ROLES
from fabric_deck import OVERLAY_TITLE, DeckError, agent_view_command, view_title


class Input(unittest.TestCase):
    def test_focus_reports_and_keys(self):
        events, rest = fv.parse_input(b"\x1b[Ojr\x1b[I\x1b[A\r", final=False)
        self.assertEqual(events, [fv.FOCUS_OUT, "j", "r", fv.FOCUS_IN, fv.UP, fv.ENTER])
        self.assertEqual(rest, b"")

    def test_a_sequence_split_across_reads_is_kept_for_the_next(self):
        events, rest = fv.parse_input(b"j\x1b[", final=False)
        self.assertEqual((events, rest), (["j"], b"\x1b["))
        events, rest = fv.parse_input(rest + b"O", final=False)
        self.assertEqual((events, rest), ([fv.FOCUS_OUT], b""))

    def test_a_lone_escape_is_the_escape_key_once_nothing_follows(self):
        self.assertEqual(fv.parse_input(b"\x1b", final=False), ([], b"\x1b"))
        self.assertEqual(fv.parse_input(b"\x1b", final=True), ([fv.ESCAPE], b""))

    def test_an_unknown_sequence_never_acts_as_its_letters(self):
        events, _ = fv.parse_input(b"\x1b[200~q\x1b[1;5Cr", final=False)
        self.assertEqual(events, ["q", "r"])   # the q and r typed between, not the sequences' own letters

    def test_ctrl_c_closes(self):
        self.assertEqual(fv.parse_input(b"\x03", final=False)[0], ["q"])


class Refresh(unittest.TestCase):
    def test_once_at_open_whatever_the_focus_then_nothing_without_it(self):
        for focus in (None, False, True):
            r = fv.Refresher({"proc": 5, "jobs": 30})
            self.assertEqual(r.due(0, focused=focus), ["proc", "jobs"])
            for s in ("proc", "jobs"):
                r.started(s)
                r.ended(s, 1)
            self.assertEqual(r.due(100, focused=focus), ["proc", "jobs"] if focus else [])

    def test_each_section_again_after_its_ttl_and_never_twice_at_once(self):
        r = fv.Refresher({"proc": 5, "jobs": 30})
        for s in r.due(0, True):
            r.started(s)
        self.assertEqual(r.due(100, True), [])        # still running
        r.ended("proc", 10)
        r.ended("jobs", 10)
        self.assertEqual(r.due(14, True), [])
        self.assertEqual(r.due(15, True), ["proc"])
        self.assertEqual(r.due(40, True), ["proc", "jobs"])
        self.assertEqual(r.due(40, False), [])
        self.assertEqual(r.due(40, None), [])

    def test_the_agent_pane_fetches_nothing_until_its_first_focus(self):
        # Every account tab's agent pane starts with the deck: none of them
        # reads the fleet until a person looks.
        r = fv.Refresher({"proc": 5, "jobs": 30}, lazy=True)
        self.assertEqual(r.due(0, None), [])
        self.assertEqual(r.due(0, False), [])
        self.assertEqual(r.due(0, True), ["proc", "jobs"])
        for s in ("proc", "jobs"):
            r.started(s)
            r.ended(s, 1)
        self.assertEqual(r.due(100, False), [], "and, as any view, nothing while unfocused")
        self.assertEqual(r.due(100, True), ["proc", "jobs"])

    def test_r_refetches_what_is_not_already_running(self):
        r = fv.Refresher({"proc": 5, "jobs": 30})
        r.started("jobs")
        self.assertEqual(r.refetch(), ["proc"])


class Busy:
    """A view as `paused` reads it: whether a fetch of its is running."""

    def __init__(self, running: bool) -> None:
        self.running = running

    def busy(self) -> bool:
        return self.running


class Pause(unittest.TestCase):
    def test_an_agent_pane_rests_while_its_tab_is_not_focused(self):
        # Unknown until herdr answers counts as not focused: a pane opened
        # in the background never had focus.
        for focus in (None, False):
            for busy in (False, True):
                self.assertTrue(fv.paused(True, focus, Busy(busy)), "draws only the line, fetch or not")
        self.assertFalse(fv.paused(True, True, Busy(False)))

    def test_a_resting_pane_sleeps_unless_its_own_fetch_is_still_running(self):
        self.assertEqual(fv.wait_s(True, Busy(False)), fv.PAUSED_S)
        self.assertEqual(fv.wait_s(True, Busy(True)), fv.TICK_S, "the answer is taken as it comes")
        self.assertEqual(fv.wait_s(False, Busy(False)), fv.TICK_S)

    def test_the_board_and_an_overlay_never_rest(self):
        for focus in (None, False, True):
            self.assertFalse(fv.paused(False, focus, Busy(False)), "the overlay agent view")
            self.assertFalse(fv.paused(True, focus, None), "the board: no agent view")

    def test_a_resting_pane_sleeps_far_longer_than_a_tick(self):
        self.assertGreater(fv.PAUSED_S, 10 * fv.TICK_S)

    def test_the_paused_line_names_the_pane_not_the_tab(self):
        # The line is seen only where every pane of a tab is shown, and
        # there the tab is focused while this pane is not.
        self.assertEqual(fv.PAUSED_LINE, "paused: pane not focused")

# An account tab as `pane list` gives it, and another tab beside it.
TAB_PANES = [
    {"pane_id": "h", "tab_id": "t1", "label": "harness"},
    {"pane_id": "s", "tab_id": "t1", "label": "shell"},
    {"pane_id": "st", "tab_id": "t1", "label": "status"},
    # A running view's title: it hears focus changes (fabric_deck.view_ready).
    {"pane_id": "a", "tab_id": "t1", "label": "agent", "terminal_title": "fabric-view agent ui"},
    {"pane_id": "a2", "tab_id": "t2", "label": "agent"},
]


def acts(herdr):
    """What a toggle did to the tab, without its looks at it."""
    return [c for c in herdr.calls if c[:2] in (("pane", "zoom"), ("pane", "run"), ("plugin", "pane"))]


def mark_of(herdr):
    """The start mark a toggle typed with the view it restarted."""
    run = next(c[3] for c in herdr.calls if c[:2] == ("pane", "run"))
    return re.search(r"FABRIC_VIEW_START=(\w+) ", run).group(1)
BARE = {"shell_pid": 10, "foreground_process_group_id": 10,
        "foreground_processes": [{"pid": 10, "argv": ["bash"]}]}
# ui's view, as fabric-view's launcher leaves it in the pane.
VIEWING = {"shell_pid": 10, "foreground_process_group_id": 40, "foreground_processes": [{"pid": 40, "argv": [
    "fabric-python", "-B", "-c", "import sys; sys.path.insert(0, sys.argv[1]); from fabric_view import main",
    "/x/fleet-deck", "agent", "--agent", "ui", "--in-tab"]}]}
# The plugin's overlay, still in fabric-view's bash launcher.
OVERLAY = {"shell_pid": 60, "foreground_process_group_id": 60, "foreground_processes": [
    {"pid": 60, "argv": ["bash", "/x/fleet-deck/fabric-view", "agent"]}]}
# Something else the operator runs in the agent pane.
EDITING = {"shell_pid": 10, "foreground_process_group_id": 50,
           "foreground_processes": [{"pid": 50, "argv": ["vim", "notes"]}]}


class FakeHerdr:
    def __init__(self, panes, proc):
        self.panes, self.proc, self.calls = panes, proc, []

    def call(self, *args):
        self.calls.append(args)
        return {"panes": self.panes} if args[:2] == ("pane", "list") else {}

    def process_info(self, pane):
        return self.proc.get(pane, {})


# The toggle's lock lives here, never beside a running deck's.
LOCK_DIR = tempfile.TemporaryDirectory()
_REAL_VIEW_MARK = fv.view_mark


def setUpModule():
    # A fake view's pid is no process of this host: its mark is never read
    # from the host's /proc. A test that needs one patches it again.
    fv.view_mark = lambda pid: None


def tearDownModule():
    fv.view_mark = _REAL_VIEW_MARK
    LOCK_DIR.cleanup()


def context(tab_id="t1", focused="h", label="ui"):
    return {fv.LOCK_DIR_ENV: LOCK_DIR.name, "HERDR_PLUGIN_CONTEXT_JSON": json.dumps(
        {"tab_id": tab_id, "tab_label": label, "focused_pane_id": focused})}


def fv_polls():
    from fabric_deck import VIEW_START_POLLS
    return VIEW_START_POLLS


class LiveTab(FakeHerdr):
    """A tab that changes under the toggle: an overlay opened is listed from
    then on, one closed is gone."""

    def call(self, *args):
        if args[:3] == ("plugin", "pane", "close"):
            self.panes = [p for p in self.panes if p["pane_id"] != args[3]]
        return super().call(*args)


class Toggle(unittest.TestCase):
    def test_one_chord_turns_the_tab_over_and_back(self):
        roles = fv.tab_roles(TAB_PANES, "t1")
        self.assertEqual(roles, {"harness": "h", "shell": "s", "status": "st", "agent": "a"})
        self.assertEqual(fv.toggle_step(roles, "h"), ("a", "--on"))
        self.assertEqual(fv.toggle_step(roles, "a"), ("h", "--on"), "the same chord, back: still one pane shown")
        self.assertEqual(fv.toggle_step(roles, "s"), ("a", "--on"), "from anywhere else in the tab")

    def test_a_tab_with_more_than_the_four_panes_comes_back_side_by_side(self):
        self.assertTrue(fv.only_roles(TAB_PANES, "t1"))
        extra = [*TAB_PANES, {"pane_id": "x", "tab_id": "t1", "label": "this agent"}]
        self.assertFalse(fv.only_roles(extra, "t1"), "no second row there")
        roles = fv.tab_roles(extra, "t1")
        self.assertEqual(fv.toggle_step(roles, "a", fv.only_roles(extra, "t1")), ("h", "--off"))
        self.assertEqual(fv.toggle_step(roles, "h", False), ("a", "--on"))

    def test_a_repeated_label_names_the_pane_the_deck_follows(self):
        from fabric_deck import PaneInfo, read_tab
        panes = [{"pane_id": "h", "tab_id": "t1", "label": "harness"},
                 {"pane_id": "a1", "tab_id": "t1", "label": "agent"},
                 {"pane_id": "a2", "tab_id": "t1", "label": "agent"}]
        deck = read_tab("ui", "t1", "w", [PaneInfo(p["pane_id"], p["tab_id"], p["label"]) for p in panes])
        self.assertEqual(fv.tab_roles(panes, "t1"), deck.panes)

    def test_a_tab_without_both_panes_is_none_of_the_toggles(self):
        self.assertIsNone(fv.toggle_step(fv.tab_roles(TAB_PANES, "t2"), "a2"))
        self.assertIsNone(fv.toggle_step(fv.tab_roles(TAB_PANES, None), "h"))

    def test_only_the_zoom_changes_while_the_view_runs(self):
        herdr = FakeHerdr(TAB_PANES, {"a": VIEWING})
        self.assertEqual(fv.toggle(context(focused="h"), herdr), 0)
        self.assertEqual(acts(herdr), [("pane", "zoom", "a", "--on")])
        herdr.calls.clear()
        fv.toggle(context(focused="a"), herdr)
        self.assertEqual(acts(herdr), [("pane", "zoom", "h", "--on")], "the harness pane, never typed into")

    def test_a_view_in_the_tab_clears_its_title_as_it_ends(self):
        self.assertEqual(fv.closing(True), fv.FOCUS_OFF + "\x1b]2;\x07")
        self.assertEqual(fv.closing(False), fv.FOCUS_OFF, "an overlay's title is FleetDeck's")

    def test_focus_waits_for_a_view_still_starting(self):
        # The deck started it unfocused a moment ago, marked m7: focus moved
        # there before it reports focus would be dropped, and it would wait
        # for a key. The title a killed view left is not its sign.
        starting = [dict(p, terminal_title="fabric-view agent ui m6") if p["pane_id"] == "a" else p
                    for p in TAB_PANES]
        herdr = FakeHerdr(starting, {"a": VIEWING})
        looks = []

        def sleep(_):
            looks.append(1)
            if len(looks) == 2:
                herdr.panes = [dict(p, terminal_title=view_title("ui", "m7")) if p["pane_id"] == "a" else p
                               for p in herdr.panes]
                self.assertEqual(acts(herdr), [], "nothing zoomed yet")

        real, fv.view_mark = fv.view_mark, lambda pid: "m7" if pid == 40 else None
        try:
            fv.toggle(context(focused="h"), herdr, sleep=sleep)
        finally:
            fv.view_mark = real
        self.assertEqual(len(looks), 2)
        self.assertEqual(acts(herdr), [("pane", "zoom", "a", "--on")])

    def test_a_view_that_never_reports_ready_is_shown_and_said(self):
        import contextlib
        import io
        herdr = FakeHerdr([dict(p, terminal_title="bash") if p["pane_id"] == "a" else p for p in TAB_PANES],
                          {"a": VIEWING})
        looks, said = [], io.StringIO()
        with contextlib.redirect_stderr(said):
            self.assertEqual(fv.toggle(context(focused="h"), herdr, sleep=lambda _: looks.append(1)), 0)
        self.assertEqual(len(looks), fv_polls(), "waited to the bound")
        self.assertEqual(acts(herdr), [("pane", "zoom", "a", "--on")], "and shown anyway")
        self.assertIn("did not report ready", said.getvalue())

    def test_focus_moves_at_once_where_no_view_of_this_login_can_be_waited_for(self):
        for label, held in (("ui", EDITING), ("ui; x", VIEWING), ("ui; x", BARE)):
            herdr = FakeHerdr([dict(p, terminal_title=None) for p in TAB_PANES], {"a": held})
            looks = []
            fv.toggle(context(focused="h", label=label), herdr, sleep=lambda _: looks.append(1))
            self.assertEqual((looks, acts(herdr)), ([], [("pane", "zoom", "a", "--on")]), (label, held))

    def test_a_marked_view_trusts_no_focus_hint(self):
        self.assertTrue(fv.initial_focus({fv.OPENED_FOCUSED: "1"}), "an overlay `open` focused")
        self.assertIsNone(fv.initial_focus({fv.OPENED_FOCUSED: "1", "FABRIC_VIEW_START": "m7"}))
        self.assertIsNone(fv.initial_focus({}))

    def test_a_pane_that_only_looks_like_an_overlay_does_not_stop_the_chord(self):
        # A person's own `fabric-view agent` in a shell pane: herdr refuses
        # to close it as a plugin pane, and the chord opens the overlay.
        argv = VIEWING["foreground_processes"][0]["argv"][:5] + ["agent"]
        shell_view = {"pane_id": "v", "tab_id": "t1", "label": None}

        class Refusing(FakeHerdr):
            def call(self, *args):
                if args[:3] == ("plugin", "pane", "close"):
                    self.calls.append(args)
                    raise DeckError("herdr plugin pane close v: exit 1: plugin_pane_not_found")
                return super().call(*args)

        herdr = Refusing([*TAB_PANES[:3], shell_view], {"v": {"foreground_processes": [{"pid": 61, "argv": argv}]}})
        opened = []
        real, fv.open_overlay = fv.open_overlay, lambda env: opened.append(env) or 0
        try:
            import contextlib
            import io
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(fv.toggle(context(focused="h"), herdr), 0)
        finally:
            fv.open_overlay = real
        self.assertEqual(len(opened), 1)

    def test_an_overlay_that_will_not_close_opens_no_second_one(self):
        class Failing(FakeHerdr):
            def call(self, *args):
                if args[:3] == ("plugin", "pane", "close"):
                    raise DeckError("herdr plugin pane close o: exit 1: server_unavailable")
                return super().call(*args)

        overlay = {"pane_id": "o", "tab_id": "t1", "label": OVERLAY_TITLE}
        opened = []
        real, fv.open_overlay = fv.open_overlay, lambda env: opened.append(env) or 0
        try:
            with self.assertRaises(DeckError):
                fv.toggle(context(focused="h"), Failing([*TAB_PANES[:3], overlay], {"o": OVERLAY}))
        finally:
            fv.open_overlay = real
        self.assertEqual(opened, [], "said, and nothing opened beside it")

    def test_a_tab_label_ending_in_a_newline_is_never_typed(self):
        herdr = FakeHerdr(TAB_PANES, {"a": BARE})
        fv.toggle(context(focused="h", label="ui\n"), herdr, sleep=lambda _: None)
        self.assertEqual(acts(herdr), [("pane", "zoom", "a", "--on")], "shown, nothing typed")

    def test_a_script_in_the_agent_pane_is_never_typed_into(self):
        script = {"shell_pid": 10, "foreground_process_group_id": 10,
                  "foreground_processes": [{"pid": 10, "argv": ["bash", "-c", "read -r answer"]}]}
        herdr = FakeHerdr(TAB_PANES, {"a": script})
        fv.toggle(context(focused="h"), herdr, sleep=lambda _: None)
        self.assertEqual(acts(herdr), [("pane", "zoom", "a", "--on")], "shown, nothing typed")

    def test_a_label_alone_never_closes_a_pane(self):
        # Another plugin's pane, or anything, labelled "this agent" by hand:
        # the close would end what runs there.
        other = {"pane_id": "x", "tab_id": "t1", "label": OVERLAY_TITLE}
        herdr = FakeHerdr([*TAB_PANES[:3], other], {"x": EDITING})
        opened = []
        real, fv.open_overlay = fv.open_overlay, lambda env: opened.append(env) or 0
        try:
            fv.toggle(context(focused="h"), herdr)
        finally:
            fv.open_overlay = real
        self.assertEqual((acts(herdr), len(opened)), ([], 1))

    def test_focus_waits_for_a_view_still_in_its_launcher(self):
        launching = {"shell_pid": 10, "foreground_process_group_id": 40, "foreground_processes": [
            {"pid": 40, "argv": ["bash", "/x/fleet-deck/fabric-view", "agent", "--agent", "ui", "--in-tab"]}]}
        herdr = FakeHerdr([dict(p, terminal_title="bash") if p["pane_id"] == "a" else p for p in TAB_PANES],
                          {"a": launching})
        looks = []
        fv.toggle(context(focused="h"), herdr, sleep=lambda _: looks.append(1))
        self.assertEqual(len(looks), fv_polls(), "waited for it, not zoomed at once")

    def test_a_renamed_overlay_is_still_closed_by_the_chord(self):
        overlay_argv = VIEWING["foreground_processes"][0]["argv"][:5] + ["agent"]
        renamed = {"pane_id": "o", "tab_id": "t1", "label": "notes"}
        herdr = FakeHerdr([*TAB_PANES[:3], renamed], {"o": {"foreground_processes": [{"pid": 60, "argv": overlay_argv}]}})
        self.assertEqual(fv.toggle(context(focused="h"), herdr), 0)
        self.assertEqual(acts(herdr), [("plugin", "pane", "close", "o")])

    def test_a_view_titles_itself_with_its_start(self):
        self.assertEqual(fv.in_tab_title("ui", {"FABRIC_VIEW_START": "m7"}), view_title("ui", "m7"))
        self.assertEqual(fv.in_tab_title("ui", {}), view_title("ui"))
        self.assertIsNone(fv.in_tab_title(None, {"FABRIC_VIEW_START": "m7"}))

    def test_a_view_that_ended_is_started_again_where_it_is_shown(self):
        herdr = FakeHerdr(TAB_PANES, {"a": BARE})
        fv.toggle(context(focused="h"), herdr, sleep=lambda s: None)
        # Zoomed first, so it starts at the size it is seen at (its focus is
        # told by start_view, tested in test_fabric_deck).
        self.assertEqual(acts(herdr)[:2], [("pane", "zoom", "a", "--on"),
                                           ("pane", "run", "a", agent_view_command("ui", mark_of(herdr)))])
        self.assertTrue(acts(herdr)[1][3].startswith("env FABRIC_VIEW_START="))

    def test_the_press_holds_on_until_the_view_can_hear_the_next_one(self):
        # Let go before the view turns focus reporting on, a second press
        # would move the focus away unheard, and the view would fetch hidden.
        herdr = FakeHerdr(TAB_PANES, {"a": BARE})
        looks = []

        def sleep(_):
            looks.append(1)
            if len(looks) == 3:
                herdr.panes = [dict(p, terminal_title=view_title("ui", mark_of(herdr))) if p["pane_id"] == "a" else p
                               for p in herdr.panes]

        fv.toggle(context(focused="h"), herdr, sleep=sleep)
        self.assertEqual(len(looks), 3, "it waits for this start's title, and no longer")
        looks.clear()
        # TAB_PANES still carries the title an earlier view left: not this one.
        fv.toggle(context(focused="h"), FakeHerdr(TAB_PANES, {"a": BARE}), sleep=lambda _: looks.append(1))
        self.assertEqual(len(looks), fv_polls() + 1, "an earlier view's title is no sign; let go at the bound")

    def test_a_label_that_is_no_plain_login_is_never_typed(self):
        herdr = FakeHerdr(TAB_PANES, {"a": BARE})
        fv.toggle(context(focused="h", label="ui; rm -rf ~"), herdr, sleep=lambda s: None)
        self.assertEqual(acts(herdr), [("pane", "zoom", "a", "--on")])

    def test_a_tab_the_deck_does_not_keep_opens_the_overlay(self):
        opened = []
        real, fv.open_overlay = fv.open_overlay, lambda env: opened.append(env) or 0
        try:
            herdr = FakeHerdr(TAB_PANES[:3], {})
            self.assertEqual(fv.toggle(context(focused="h"), herdr), 0)
        finally:
            fv.open_overlay = real
        self.assertEqual(len(opened), 1)
        self.assertFalse(any(c[1] == "zoom" for c in herdr.calls))

    def test_a_press_left_behind_while_the_view_came_up_does_not_take_the_person_back(self):
        starting = [dict(p, terminal_title="bash") if p["pane_id"] == "a" else p for p in TAB_PANES]
        herdr = FakeHerdr([dict(p, focused=p["pane_id"] == "h") for p in starting], {"a": VIEWING})
        looks = []

        def sleep(_):
            looks.append(1)
            if len(looks) == 2:   # ready, and the person has gone to t2 meanwhile
                herdr.panes = [dict(p, focused=p["pane_id"] == "a2") for p in TAB_PANES]

        fv.toggle(context(focused="h"), herdr, sleep=sleep)
        self.assertEqual(acts(herdr), [], "no zoom pulls them back")

    def test_a_press_from_a_tab_the_person_has_left_does_nothing(self):
        # Pressed in t1, run after the person went to t2: FleetDeck opens an
        # overlay in the tab shown, and zooms whatever it is told.
        opened = []
        for panes in (TAB_PANES[:3], TAB_PANES):
            left = [dict(p, focused=p["pane_id"] == "a2") for p in panes + [TAB_PANES[4]]]
            herdr = FakeHerdr(left, {"a": VIEWING})
            real, fv.open_overlay = fv.open_overlay, lambda env: opened.append(env) or 0
            try:
                self.assertEqual(fv.toggle(context(tab_id="t1", focused="h"), herdr), 0)
            finally:
                fv.open_overlay = real
            self.assertEqual((acts(herdr), opened), ([], []))

    def test_two_presses_at_once_open_one_overlay_and_close_it(self):
        import threading
        import time as clock
        herdr = LiveTab(list(TAB_PANES[:3]), {})
        opened = []

        def open_overlay(env):
            clock.sleep(0.05)   # FleetDeck making the pane, while the other press waits
            opened.append(env)
            herdr.panes = [*herdr.panes, {"pane_id": f"o{len(opened)}", "tab_id": "t1", "label": OVERLAY_TITLE}]
            herdr.proc[f"o{len(opened)}"] = OVERLAY
            return 0

        real, fv.open_overlay = fv.open_overlay, open_overlay
        try:
            presses = [threading.Thread(target=fv.toggle, args=(context(focused="h"), herdr)) for _ in range(2)]
            for press in presses:
                press.start()
            for press in presses:
                press.join()
        finally:
            fv.open_overlay = real
        self.assertEqual(len(opened), 1, "the second press found the first one's overlay")
        self.assertFalse(any(p["label"] == OVERLAY_TITLE for p in herdr.panes), "and closed it")

    def test_the_overlay_is_opened_and_waited_for_within_a_bound(self):
        import subprocess
        runs = []
        real = subprocess.run
        subprocess.run = lambda argv, **kw: runs.append((argv, kw)) or subprocess.CompletedProcess(argv, 0)
        try:
            self.assertEqual(fv.open_overlay({"HERDR_BIN_PATH": "/x/fd"}), 0)
        finally:
            subprocess.run = real
        self.assertEqual(runs[0][0], fv.open_argv("/x/fd", fv.PLUGIN_ID, "agent"))
        self.assertEqual(runs[0][1].get("timeout"), fv.OPEN_TIMEOUT_S)

    def test_a_press_that_finds_the_overlay_open_closes_it_whatever_it_was_told(self):
        # Two presses read at once both carry the harness as focused; the
        # second runs after the first opened the overlay, and closes it.
        overlay = {"pane_id": "o", "tab_id": "t1", "label": OVERLAY_TITLE}
        herdr = FakeHerdr([*TAB_PANES[:3], overlay], {"o": OVERLAY})
        self.assertEqual(fv.toggle(context(focused="h"), herdr), 0)
        self.assertEqual(herdr.calls[1:], [("plugin", "pane", "close", "o")])

    def test_the_focus_is_the_tabs_as_it_is_not_as_the_key_found_it(self):
        # A press read while the previous one was still zooming: its context
        # says the harness, the tab already shows the agent pane.
        panes = [dict(p, focused=p["pane_id"] == "a") for p in TAB_PANES]
        herdr = FakeHerdr(panes, {"a": VIEWING})
        fv.toggle(context(focused="h"), herdr)
        self.assertEqual(herdr.calls[1:], [("pane", "zoom", "h", "--on")])


    def test_the_same_chord_closes_the_overlay_it_opened(self):
        overlay = {"pane_id": "o", "tab_id": "t1", "label": OVERLAY_TITLE}
        herdr = FakeHerdr([*TAB_PANES[:3], overlay], {"o": OVERLAY})
        self.assertEqual(fv.toggle(context(focused="o"), herdr), 0)
        self.assertEqual(herdr.calls[1:], [("plugin", "pane", "close", "o")])

    def test_the_overlay_is_never_taken_for_the_decks_agent_pane(self):
        # FleetDeck labels a plugin pane with its title.
        import tomllib
        with open(os.path.join(os.path.dirname(os.path.abspath(fv.__file__)), "herdr-plugin.toml"), "rb") as f:
            panes = {p["id"]: p for p in tomllib.load(f)["panes"]}
        self.assertEqual(panes["agent"]["title"], OVERLAY_TITLE)
        self.assertNotIn(OVERLAY_TITLE, PANE_ROLES)

    def test_in_tab_needs_its_login_and_toggle_takes_nothing(self):
        import contextlib, io
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(fv.main(["agent", "--in-tab"]), 2)
            self.assertEqual(fv.main(["agent", "--in-tab", "--agent", "ui"]), 2)
            self.assertEqual(fv.main(["toggle", "ui"]), 2)


class Sources(unittest.TestCase):
    def test_root_from_the_environment_else_the_installed_fabric_ctl(self):
        self.assertEqual(fv.fabric_root({"AGENT_FABRIC_ROOT": "/af"}, lambda _: None), "/af")
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "af", "bin"))
            os.makedirs(os.path.join(d, "path"))
            real = os.path.join(d, "af", "bin", "fabric-ctl")
            open(real, "w").close()
            link = os.path.join(d, "path", "fabric-ctl")
            os.symlink(real, link)
            self.assertEqual(fv.fabric_root({"AGENT_FABRIC_ROOT": ""}, lambda _: link), os.path.realpath(os.path.join(d, "af")))
        self.assertIsNone(fv.fabric_root({}, lambda _: None))

    def test_the_overlays_login_is_its_tabs_label(self):
        ctx = {"tab_id": "w1:t3", "tab_label": "web-dev-02", "focused_pane_id": "w1:p9"}
        self.assertEqual(fv.context_login({"HERDR_PLUGIN_CONTEXT_JSON": json.dumps(ctx)}), "web-dev-02")
        self.assertIsNone(fv.context_login({"HERDR_PLUGIN_CONTEXT_JSON": json.dumps({"tab_id": "w1:t3"})}))
        self.assertIsNone(fv.context_login({"HERDR_PLUGIN_CONTEXT_JSON": "not json"}))
        self.assertIsNone(fv.context_login({}))

    def test_one_host_record_per_machine_the_freshest_answer(self):
        import view_render as vr
        old = {"status": "ok", "src": "op:host", "at": "2026-10-09T11:00:00Z", "data": {"machine": {}}}
        new = dict(old, at="2026-10-09T11:01:00Z")
        down = {"status": "failed", "src": "op:host", "at": "2026-10-09T11:02:00Z", "why": "x"}
        agents = [vr.Agent("a", "h1", "agent", {"host": down}), vr.Agent("b", "h1", "agent", {"host": old}),
                  vr.Agent("c", "h1", "agent", {"host": new}), vr.Agent("d", "h2", "agent", {"host": None})]
        self.assertEqual(fv.host_records(agents), {"h1": new, "h2": None})


class Records(unittest.TestCase):
    def test_a_failed_fetch_of_the_whole_section_wins_over_an_older_record(self):
        from types import SimpleNamespace
        store = fv.Store()
        old = {"status": "ok", "src": "op:jobs", "at": "2026-10-09T10:00:00Z", "data": {"jobs": {"jobs": []}}}
        store.put("jobs", {"alice": old})
        placements = {"alice": SimpleNamespace(host="h", kind="agent")}
        shown = fv.agents_of(placements, store, ("jobs",), {"jobs": "FleetError: alice is not a placed account"})
        self.assertEqual(shown[0].sections["jobs"]["status"], "failed")
        self.assertIn("not a placed account", shown[0].sections["jobs"]["why"])
        self.assertIs(fv.agents_of(placements, store, ("jobs",), {})[0].sections["jobs"], old)


def agent(login, level):
    data = {"level": level, "reason": None, "since": None}
    rec = {"status": "ok", "src": "derived:states+jobs", "at": "2026-10-09T11:00:00Z", "data": data} if level else None
    return fv.vr.Agent(login, "h", "agent", {"attention": rec})


class Attention(unittest.TestCase):
    """attention is told from states and jobs with fleet.py's own reader."""

    def fleet(self, reader=None):
        from types import SimpleNamespace
        sections = {"states": SimpleNamespace(ttl=30, derives=()), "jobs": SimpleNamespace(ttl=30, derives=()),
                    "attention": SimpleNamespace(ttl=0, derives=("states", "jobs"))}
        return SimpleNamespace(SECTIONS=sections, attention_record=reader)

    def test_it_is_never_fetched_on_its_own(self):
        import queue
        view = fv.View(self.fleet(), ("states", "attention", "jobs"), None, fv.Store(), queue.Queue())
        self.assertEqual(sorted(view.refresher.due(0, True)), ["jobs", "states"])
        self.assertNotIn("attention", view.whys)

    def test_unread_inputs_are_unknown_and_a_reader_that_fails_is_a_failure(self):
        from types import SimpleNamespace
        placements = {"alice": SimpleNamespace(host="h", kind="agent")}
        store = fv.Store()
        seen = []
        fleet = self.fleet(lambda st, jo, now: seen.append((st, jo)) or {"status": "ok", "data": {"level": "none"}})
        self.assertIsNone(fv.agents_of(placements, store, ("states", "jobs", "attention"), {}, fleet)[0].sections["attention"])
        store.put("states", {"alice": {"status": "ok", "at": "t", "data": {}}})
        store.put("jobs", {"alice": {"status": "ok", "at": "t", "data": {}}})
        shown = fv.agents_of(placements, store, ("states", "jobs", "attention"), {}, fleet)[0]
        self.assertEqual(shown.sections["attention"]["data"], {"level": "none"})
        self.assertEqual(seen[0], (store.get("states", "alice"), store.get("jobs", "alice")))

        def broken(*_):
            raise KeyError("data")
        shown = fv.agents_of(placements, store, ("states", "jobs", "attention"), {}, self.fleet(broken))[0]
        self.assertEqual(shown.sections["attention"]["status"], "failed")

    def test_a_fleet_py_without_attention_is_said(self):
        import queue
        from types import SimpleNamespace
        fleet = SimpleNamespace(SECTIONS={"states": SimpleNamespace(ttl=30)})
        view = fv.View(fleet, ("states", "attention"), None, fv.Store(), queue.Queue())
        self.assertIn("serves no attention section", view.whys["attention"])


AGENT_FABRIC = os.environ.get("AGENT_FABRIC_ROOT") or os.path.join(os.path.dirname(__file__), "..", "..", "agent-fabric")


@unittest.skipUnless(os.path.isfile(os.path.join(AGENT_FABRIC, "tools", "fabric", "fleet.py")),
                     "no agent-fabric checkout beside this one (set AGENT_FABRIC_ROOT)")
class AttentionWithFleetPy(unittest.TestCase):
    """The real fleet.py: what the board draws is what fabric-fleet --json says."""

    def test_a_blocked_session_reads_as_its_reason_on_the_board(self):
        from types import SimpleNamespace
        fleet = fv.import_fleet(AGENT_FABRIC)
        if not hasattr(fleet, "attention_record"):
            self.skipTest("this agent-fabric checkout predates the attention section")
        at = "2026-10-09T11:00:22Z"
        store = fv.Store()
        store.put("states", {"alice": {"status": "ok", "src": "op:states", "at": at, "data": {
            "state": "blocked", "reason": "permission", "since": "2026-10-09T11:00:00Z",
            "sessions": [{"session": "s", "state": "blocked"}]}}})
        store.put("jobs", {"alice": {"status": "ok", "src": "op:jobs", "at": at, "data": {"jobs": {"status": "ok", "jobs": [
            {"id": "j1", "state": "queued", "updated": at}]}}}})
        a = fv.agents_of({"alice": SimpleNamespace(host="h", kind="agent")}, store, ("states", "jobs", "attention"), {}, fleet)[0]
        self.assertEqual(a.sections["attention"]["data"]["level"], "needs_input")
        self.assertIsNone(a.sections["attention"]["data"]["context_pct"], "not sampled is unknown, never 0")
        now = fv.vr.parse_utc("2026-10-09T11:05:00Z")
        self.assertEqual(fv.vr.attention_cell(a.sections["attention"], now), ("permission 5m", fv.vr.NEEDS))
        store.put("states", {"alice": {"status": "ok", "src": "op:states", "at": at, "data": {"state": "unknown"}}})
        a = fv.agents_of({"alice": SimpleNamespace(host="h", kind="agent")}, store, ("states", "jobs", "attention"), {}, fleet)[0]
        self.assertEqual(fv.vr.attention_cell(a.sections["attention"], now), (fv.vr.NOT_READ, fv.vr.FAILED))


class InboxWatch(unittest.TestCase):
    def proc(self, at, watch="absent"):
        data = {"rss_kb": 1}
        if watch != "absent":
            data["inbox_watch"] = watch
        return {"status": "ok", "src": "proc-local", "at": at, "data": data}

    def test_the_store_keeps_when_the_watch_was_first_read_missing_until_it_runs(self):
        store = fv.Store()
        store.put("proc", {"a": self.proc("2026-10-09T11:00:00Z", False)})
        store.put("proc", {"a": self.proc("2026-10-09T11:01:00Z", False)})
        self.assertEqual(store.watch_missing["a"], "2026-10-09T11:00:00Z")
        store.put("proc", {"a": self.proc("2026-10-09T11:02:00Z", None)})
        self.assertEqual(store.watch_missing["a"], "2026-10-09T11:00:00Z", "an unread watch does not reset it")
        store.put("proc", {"a": self.proc("2026-10-09T11:03:00Z", True)})
        self.assertNotIn("a", store.watch_missing)

    def test_the_cache_put_at_open_times_nothing_the_first_fetched_read_does(self):
        store = fv.Store()
        store.put("proc", {"a": self.proc("2026-10-09T12:00:00Z", False)}, fetched=False)
        self.assertNotIn("a", store.watch_missing, "a cache may be days old")
        store.put("proc", {"a": self.proc("2026-10-11T11:59:55Z", False)})
        self.assertEqual(store.watch_missing["a"], "2026-10-11T11:59:55Z")

    def test_a_read_time_that_is_not_one_is_not_kept(self):
        store = fv.Store()
        store.put("proc", {"a": self.proc("yesterday", False)})
        self.assertNotIn("a", store.watch_missing)

    def test_agents_of_draws_the_watch_from_proc_and_the_missing_time(self):
        from types import SimpleNamespace
        store = fv.Store()
        store.put("proc", {"a": self.proc("2026-10-09T11:00:00Z", False)})
        placements = {"a": SimpleNamespace(host="h", kind="agent")}
        shown = fv.agents_of(placements, store, ("states", "proc"), {})[0]
        self.assertEqual(shown.sections["watch"]["data"],
                         {"running": False, "missing_since": "2026-10-09T11:00:00Z"})
        self.assertNotIn("watch", fv.agents_of(placements, store, ("states",), {})[0].sections)

    def test_a_fleet_py_without_inbox_watch_reads_unknown(self):
        self.assertIsNone(fv.inbox_watch(self.proc("t")))
        self.assertIsNone(fv.inbox_watch({"status": "failed", "why": "x"}))
        self.assertIsNone(fv.watch_of(None, None))
        rec = fv.watch_of(self.proc("t", False), "2026-10-09T11:00:00Z")
        self.assertEqual(rec["data"], {"running": False, "missing_since": "2026-10-09T11:00:00Z"})
        self.assertEqual(fv.watch_of(self.proc("t"), "x")["data"], {"running": None, "missing_since": None})


class Navigation(unittest.TestCase):
    def test_the_fleet_tabs_screens_are_a_key_away_and_esc_leaves_prs_for_where_it_was(self):
        nav = fv.Nav(fv.BOARD)
        self.assertIsNone(nav.key("c", rows=3, page=10))
        self.assertEqual(nav.screen, fv.COMPARE)
        nav.key("P", 3, 10)
        self.assertEqual((nav.screen, nav.back), (fv.PRS, fv.COMPARE))
        nav.key(fv.ESCAPE, 3, 10)
        self.assertEqual((nav.screen, nav.back), (fv.COMPARE, None))
        nav.key("p", 3, 10)
        nav.key("b", 3, 10)
        self.assertEqual(nav.screen, fv.BOARD)
        self.assertEqual(nav.key(fv.ESCAPE, 3, 10), None)   # Esc on the board closes nothing

    def test_the_popup_is_prs_alone_and_esc_closes_it(self):
        nav = fv.Nav(fv.PRS)
        nav.key("c", 3, 10)
        self.assertEqual(nav.screen, fv.PRS)
        self.assertEqual(nav.key(fv.ESCAPE, 3, 10), fv.QUIT)

    def test_metrics_cycle_both_ways_and_by_number(self):
        nav = fv.Nav(fv.COMPARE)
        nav.key(fv.LEFT, 3, 10)
        self.assertEqual(nav.metric, len(fv.rr.METRICS) - 1)
        nav.key(fv.RIGHT, 3, 10)
        self.assertEqual(nav.metric, 0)
        nav.key("5", 3, 10)
        self.assertEqual(nav.metric, 4)
        nav.key("9", 3, 10)
        self.assertEqual(nav.metric, 4)

    def test_enter_opens_the_selected_agent_and_selection_is_clamped(self):
        nav = fv.Nav(fv.BOARD)
        for _ in range(5):
            nav.key(fv.DOWN, rows=3, page=10)
        self.assertEqual(nav.selected, 2)
        self.assertEqual(nav.key(fv.ENTER, 3, 10), fv.OPEN_AGENT)
        self.assertIsNone(fv.Nav(fv.BOARD).key(fv.ENTER, rows=0, page=10))

    def test_the_selection_follows_its_agent_when_the_order_changes(self):
        nav = fv.Nav(fv.BOARD)
        rows = [agent("a", "none"), agent("b", "none"), agent("c", "none")]
        nav.place(rows)
        nav.key(fv.DOWN, 3, 10)
        self.assertEqual(nav.login, "b")
        nav.place([rows[1], rows[0], rows[2]])     # b now needs the person, and leads
        self.assertEqual((nav.selected, nav.login), (0, "b"))
        nav.place([rows[0], rows[2]])               # b left the registry
        self.assertEqual((nav.selected, nav.login), (0, "a"))

    def test_n_and_N_jump_to_who_needs_the_person_and_say_when_nobody_does(self):
        nav = fv.Nav(fv.BOARD)
        nav.place([agent("a", "needs_input"), agent("b", "waiting"), agent("c", "needs_input")])
        nav.key("n", 3, 10)
        self.assertEqual(nav.login, "c")
        nav.key("n", 3, 10)
        self.assertEqual(nav.login, "a")
        nav.key("N", 3, 10)
        self.assertEqual(nav.login, "c")
        nav.place([agent("a", "waiting"), agent("b", None)])
        nav.key("n", 2, 10)
        self.assertEqual((nav.login, nav.notice), ("b", "none known to need you; 1 cannot be told (? on the board)"),
                         "an agent that cannot be told may need you")
        nav.place([agent("a", "waiting")])
        nav.key("n", 1, 10)
        self.assertEqual(nav.notice, "no agent needs you now")
        nav.key(fv.DOWN, 2, 10)
        self.assertIsNone(nav.notice, "the notice lasts until the next key")

    def test_s_and_v_switch_the_order_and_the_density(self):
        nav = fv.Nav(fv.BOARD)
        self.assertEqual((nav.needs_first, nav.compact), (True, False))
        nav.key("s", 3, 10)
        nav.key("v", 3, 10)
        self.assertEqual((nav.needs_first, nav.compact), (False, True))

    def test_arrows_are_parsed(self):
        self.assertEqual(fv.parse_input(b"\x1b[C\x1b[D\x1bOC", final=False)[0], [fv.RIGHT, fv.LEFT, fv.RIGHT])

    def test_a_popup_is_opened_sized_and_focused(self):
        argv = fv.open_argv("/bin/herdr", "fabric.fleet", "prs")
        self.assertEqual(argv[argv.index("--width") + 1], "80%")
        self.assertIn("--focus", argv)
        self.assertNotIn("--width", fv.open_argv("/bin/herdr", "fabric.fleet", "board"))


class FleetWide(unittest.TestCase):
    def test_plans_come_from_the_documents_top_level(self):
        rec = {"status": "ok", "src": "fabric-plan", "at": "t", "data": {"login": "user", "plans": []}}
        self.assertEqual(fv.answer_of({"agents": [], "plans": rec}, "plans"), ({fv.FLEET: rec}, None, {}))
        records, why, _ = fv.answer_of({"agents": []}, "plans")
        self.assertEqual(records, {})
        self.assertIn("no plans", why)

    def test_prs_carry_the_unplaced_record_beside_them(self):
        rec = {"status": "ok", "src": "pr-gate", "at": "t", "data": {"prs": []}}
        unplaced = {"status": "ok", "src": "pr-gate", "at": "t", "data": {"prs": [{"pr": 1}]}}
        doc = {"agents": [{"login": "a", "sections": {"prs": rec}}], "prs_unplaced": unplaced}
        self.assertEqual(fv.answer_of(doc, "prs"), ({"a": rec}, None, {fv.UNPLACED: {fv.FLEET: unplaced}}))

    def test_a_fleet_py_without_prs_unplaced_is_said_not_shown_as_none(self):
        import report_render as rr
        import view_render as vr
        rec = {"status": "ok", "src": "pr-gate", "at": "t", "data": {"prs": []}}
        _, _, extra = fv.answer_of({"agents": [{"login": "a", "sections": {"prs": rec}}]}, "prs")
        unplaced = extra[fv.UNPLACED][fv.FLEET]
        self.assertEqual(unplaced["status"], "failed")
        st = vr.Status(focused=True, fetching=(), now=__import__("datetime").datetime.now(), oldest=None, from_cache=False)
        rows = [vr.line_text(l) for l in rr.prs_lines([vr.Agent("a", "h", "agent", {"prs": rec})], unplaced, st, 0, 120, 10)[0]]
        self.assertTrue(any("not a placed agent's: not read: agent-fabric's fleet.py here does not list them" in r for r in rows))

    def test_a_section_fleet_does_not_serve_is_said_and_never_asked(self):
        from types import SimpleNamespace
        import queue
        fleet = SimpleNamespace(SECTIONS={"prs": SimpleNamespace(ttl=120)})
        view = fv.View(fleet, ("plans",), None, fv.Store(), queue.Queue())
        self.assertEqual(view.refresher.due(0, True), [])
        self.assertIn("serves no plans section", fv.fleet_record(view.store, "plans", view.whys)["why"])



class KeyHelp(unittest.TestCase):
    """`?` lists the screen's keys; any key closes it and does nothing else,
    and the screen, its scroll and its selection are as they were (F16)."""

    def test_question_mark_is_taken_by_no_screen_today(self):
        self.assertNotIn("?", fv.SCREEN_KEYS)
        self.assertEqual(fv.move(4, "?", 10, 99), 4)

    def test_help_over_the_board_keeps_the_selection_and_q_only_closes_it(self):
        nav = fv.Nav(fv.BOARD)
        rows = [agent("a", "none"), agent("b", "needs_input"), agent("c", "none")]
        nav.place(rows)
        nav.key(fv.DOWN, 3, 10)
        nav.key("n", 3, 10)
        before = (nav.screen, nav.selected, nav.login, nav.scroll, nav.notice)
        self.assertIsNone(nav.key("?", 3, 10))
        self.assertTrue(nav.help)
        for ev in ("q", fv.ESCAPE, fv.DOWN, "c", fv.ENTER, "r", "?"):
            self.assertIsNone(nav.key(ev, 3, 10), ev)
            self.assertFalse(nav.help, ev)
            self.assertEqual((nav.screen, nav.selected, nav.login, nav.scroll, nav.notice), before, ev)
            nav.key("?", 3, 10)

    def test_help_on_every_fleet_screen_and_in_the_popup(self):
        for screen in (fv.BOARD, fv.COMPARE, fv.PLAN):
            nav = fv.Nav(screen, scroll=7)
            nav.key("?", 3, 10)
            self.assertTrue(nav.help)
            self.assertTrue(fv.screen_help(nav))
            nav.key(fv.PAGE_DOWN, 3, 10)
            self.assertEqual((nav.screen, nav.scroll, nav.help), (screen, 7, False))
        popup = fv.Nav(fv.PRS)
        popup.key("?", 3, 10)
        self.assertEqual(fv.screen_help(popup), fv.rr.PRS_HELP)
        self.assertIsNone(popup.key(fv.ESCAPE, 3, 10), "Esc closes the help, not the popup")
        self.assertEqual(popup.key(fv.ESCAPE, 3, 10), fv.QUIT)
        in_tab = fv.Nav(fv.BOARD)
        in_tab.key("P", 3, 10)
        in_tab.key("?", 3, 10)
        self.assertEqual(fv.screen_help(in_tab), fv.rr.PRS_IN_TAB_HELP)
        in_tab.key(fv.ESCAPE, 3, 10)
        self.assertEqual(in_tab.screen, fv.PRS, "still on PRs: Esc closed only the help")

    def test_the_agent_view_in_its_three_contexts(self):
        for context, close_key, closes in ((fv.FROM_BOARD, fv.ESCAPE, fv.BACK_TO_BOARD),
                                           (fv.OVERLAY, fv.ESCAPE, fv.QUIT), (fv.OVERLAY, "q", fv.QUIT),
                                           (fv.IN_TAB, fv.ESCAPE, None), (fv.IN_TAB, "q", None)):
            nav = fv.AgentNav(context, scroll=5)
            self.assertIsNone(nav.key("?", 10))
            self.assertTrue(nav.help)
            self.assertIsNone(nav.key(close_key, 10), (context, close_key))
            self.assertEqual((nav.help, nav.scroll), (False, 5), context)
            self.assertEqual(nav.key(close_key, 10), closes, (context, close_key))
            self.assertTrue(nav.help_keys())
        self.assertEqual(fv.AgentNav(fv.IN_TAB).keys(), fv.vr.TAB_KEYS)
        self.assertEqual(fv.AgentNav(fv.FROM_BOARD).key("r", 10), fv.REFETCH)
        nav = fv.AgentNav(fv.FROM_BOARD)
        nav.key("?", 10)
        self.assertIsNone(nav.key("r", 10), "r closing the help fetches nothing")
        self.assertEqual(nav.key(fv.DOWN, 10), None)
        self.assertEqual(nav.scroll, 1)


def placed(context=fv.FROM_BOARD, rows=((2, "j1"), (3, "j2"), (4, "j3"), (12, "j4"), (30, "j9")),
           room=10, length=60, scroll=0):
    """An agent view whose last layout drew these job rows at these body
    lines, `room` lines of the body in sight."""
    nav = fv.AgentNav(context, scroll=scroll)
    nav.place(list(rows), room, length)
    return nav


class JobRows(unittest.TestCase):
    """C1: ↑/↓ move a selection among job rows; the page keys scroll."""

    def test_first_open_selects_the_first_job_row_until_the_person_moves(self):
        nav = placed()
        self.assertEqual((nav.job, nav.selected_row()), ("j1", 2))
        # Closed jobs read first, open ones after: still the first row (F9).
        nav = fv.AgentNav(fv.FROM_BOARD)
        nav.place([(30, "j9")], 10, 60, open_read=False)
        nav.place([(2, "j1"), (30, "j9")], 10, 60)
        self.assertEqual(nav.job, "j1")
        # Once the open list has answered, the first row is a selection
        # like any: F10 follows it though the person never moved.
        nav = placed()
        nav.place([(2, "j2"), (3, "j3"), (7, "j1"), (12, "j4"), (30, "j9")], 10, 60)
        self.assertEqual(nav.job, "j1")

    def test_no_job_row_no_selection_and_the_arrows_scroll(self):
        nav = placed(rows=())
        self.assertIsNone(nav.job)
        self.assertIsNone(nav.selected_row())
        nav.key(fv.DOWN, 10)
        nav.key("j", 10)
        self.assertEqual(nav.scroll, 2)
        self.assertEqual(nav.keys(), fv.vr.AGENT_KEYS)

    def test_arrows_and_kj_move_between_job_rows_and_the_view_follows(self):
        nav = placed(room=5)
        for ev, job, scroll in ((fv.DOWN, "j2", 0), ("j", "j3", 0), (fv.DOWN, "j4", 8), ("k", "j3", 4),
                                (fv.UP, "j2", 3)):
            nav.key(ev, 10)
            self.assertEqual((nav.job, nav.scroll), (job, scroll), ev)
        self.assertEqual(nav.keys(), fv.vr.AGENT_JOB_KEYS)

    def test_page_keys_scroll_and_leave_the_selection(self):
        nav = placed()
        for ev in (fv.PAGE_DOWN, fv.END, fv.HOME, fv.PAGE_UP):
            nav.key(ev, 10)
            self.assertEqual(nav.job, "j1", ev)
        nav.key(fv.END, 10)
        self.assertEqual(nav.scroll, 50, "clamped to the body as last laid out")

    def test_out_of_sight_down_takes_the_first_row_in_sight_up_the_last(self):
        # R3. j1 selected, a page down to 10..19, where j4 is the only row.
        nav = placed()
        nav.key(fv.PAGE_DOWN, 10)
        nav.key(fv.DOWN, 10)
        self.assertEqual((nav.job, nav.scroll), ("j4", 10), "the view never jumps back")
        # j4 selected, Home: j1..j3 in sight, j4 not.
        nav = placed()
        for _ in range(3):
            nav.key(fv.DOWN, 10)
        self.assertEqual(nav.job, "j4")
        nav.key(fv.HOME, 10)
        nav.key(fv.UP, 10)
        self.assertEqual((nav.job, nav.scroll), ("j3", 0), "↑: the last row in sight")
        # j1 selected, scrolled to 3..12: j2, j3 and j4 in sight.
        for ev, job in ((fv.UP, "j4"), (fv.DOWN, "j2")):
            nav = placed()
            nav.key(fv.PAGE_DOWN, 3)
            nav.key(ev, 3)
            self.assertEqual((nav.job, nav.scroll), (job, 3), ev)

    def test_with_no_job_row_in_sight_the_arrows_scroll_a_line(self):
        nav = placed()
        nav.key(fv.END, 10)
        self.assertEqual(nav.scroll, 50)
        nav.key(fv.UP, 10)
        nav.key(fv.UP, 10)
        self.assertEqual((nav.scroll, nav.job), (48, "j1"))

    def test_a_two_line_row_is_revealed_whole(self):
        nav = fv.AgentNav(fv.FROM_BOARD)
        nav.place([(2, "j1"), (4, "j2"), (6, "j3")], 5, 60, spans=[2, 2, 2])
        nav.key(fv.DOWN, 10)
        self.assertEqual((nav.job, nav.scroll), ("j2", 1), "j2's second line, line 5, in sight")
        nav.key(fv.DOWN, 10)
        self.assertEqual((nav.job, nav.scroll), ("j3", 3))
        nav.key(fv.UP, 10)
        nav.key(fv.UP, 10)
        self.assertEqual((nav.job, nav.scroll), ("j1", 2), "up: its first line at the top")
        nav = fv.AgentNav(fv.FROM_BOARD, scroll=2)
        nav.place([(2, "j1"), (4, "j2")], 1, 60, spans=[2, 2])
        nav.key(fv.DOWN, 10)
        self.assertEqual((nav.job, nav.scroll), ("j2", 4), "a room of one line holds the first line")

    def test_past_the_first_and_last_row_the_arrows_scroll_a_line(self):
        nav = placed(scroll=1)
        nav.key(fv.UP, 10)
        self.assertEqual((nav.job, nav.scroll), ("j1", 0))
        nav = placed(rows=((2, "j1"),))
        nav.key(fv.DOWN, 10)
        self.assertEqual((nav.job, nav.scroll), ("j1", 1))

    def test_the_selected_job_is_followed_when_it_moves_section(self):
        nav = placed()
        nav.key(fv.DOWN, 10)
        self.assertEqual(nav.job, "j2")
        # F10: j2 delivered at a refresh, drawn after j3 under its new heading.
        nav.place([(2, "j1"), (3, "j3"), (7, "j2"), (30, "j9")], 10, 60)
        self.assertEqual((nav.job, nav.selected_row()), ("j2", 7))

    def test_a_job_that_leaves_keeps_its_index_clamped(self):
        nav = placed()
        nav.key(fv.DOWN, 10)
        nav.key(fv.DOWN, 10)
        self.assertEqual((nav.job, nav.index), ("j3", 2))
        nav.place([(2, "j1"), (3, "j2"), (12, "j4"), (30, "j9")], 10, 60)
        self.assertEqual(nav.job, "j4", "F11: the same index")
        nav.place([(2, "j1")], 10, 60)
        self.assertEqual(nav.job, "j1", "F11: clamped to the last job row")

    def test_one_id_in_two_lists_marks_one_row(self):
        nav = placed(rows=((2, "j1"), (30, "j1")))
        nav.key(fv.PAGE_DOWN, 25)
        nav.key(fv.DOWN, 25)
        self.assertEqual(nav.selected_row(), 30)
        nav.place([(2, "j1"), (30, "j1")], 10, 60)
        self.assertEqual(nav.selected_row(), 30, "kept at its index, not the id's first row")

    def test_help_lists_the_job_keys_where_a_row_can_be_selected(self):
        for context in (fv.FROM_BOARD, fv.OVERLAY, fv.IN_TAB):
            keys = [k for k, _ in placed(context).help_keys()]
            self.assertIn("Enter", keys, context)
            self.assertEqual(keys[0], "↑ ↓, k j")
            self.assertNotIn("Enter", [k for k, _ in placed(context, rows=()).help_keys()], context)
        self.assertEqual(placed(fv.IN_TAB).keys(), fv.vr.TAB_JOB_KEYS)
        self.assertEqual(placed(fv.OVERLAY).keys(), fv.vr.OVERLAY_JOB_KEYS)


class Depth(unittest.TestCase):
    """C4: agent view, then job detail, in each of the three contexts."""

    def opened(self, context, job_steps=1):
        nav = placed(context)
        for _ in range(job_steps):
            nav.key(fv.DOWN, 10)
        self.assertIsNone(nav.key(fv.ENTER, 10))
        self.assertEqual(nav.detail, ["j1", "j2", "j3", "j4"][job_steps])
        return nav

    def test_enter_opens_the_selected_job(self):
        for context in (fv.FROM_BOARD, fv.OVERLAY, fv.IN_TAB):
            nav = self.opened(context)
            self.assertEqual(nav.keys(), fv.vr.JOB_TAB_KEYS if context == fv.IN_TAB else fv.vr.JOB_KEYS)
            self.assertIn(fv.vr.JOB_BACK_HELP, nav.help_keys())

    def test_enter_without_a_job_row_in_sight_opens_nothing(self):
        nav = placed(rows=())
        nav.key(fv.ENTER, 10)
        self.assertIsNone(nav.detail)
        nav = placed()
        nav.key(fv.END, 10)
        nav.key(fv.ENTER, 10)
        self.assertIsNone(nav.detail, "the selection is out of sight")

    def test_esc_and_backspace_go_back_one_level_in_every_context(self):
        for context in (fv.FROM_BOARD, fv.OVERLAY, fv.IN_TAB):
            for back in (fv.ESCAPE, fv.BACK):
                nav = self.opened(context)
                self.assertIsNone(nav.key(back, 10), (context, back))
                self.assertIsNone(nav.detail, (context, back))

    def test_at_the_top_level_todays_behaviour_stays(self):
        for context, ev, does in ((fv.FROM_BOARD, fv.ESCAPE, fv.BACK_TO_BOARD), (fv.FROM_BOARD, fv.BACK, fv.BACK_TO_BOARD),
                                  (fv.FROM_BOARD, "h", fv.BACK_TO_BOARD), (fv.FROM_BOARD, "q", fv.QUIT),
                                  (fv.OVERLAY, fv.ESCAPE, fv.QUIT), (fv.OVERLAY, fv.BACK, None), (fv.OVERLAY, "q", fv.QUIT),
                                  (fv.IN_TAB, fv.ESCAPE, None), (fv.IN_TAB, fv.BACK, None), (fv.IN_TAB, "q", None)):
            nav = self.opened(context)
            nav.key(fv.ESCAPE, 10)
            self.assertEqual(nav.key(ev, 10), does, (context, ev))

    def test_q_closes_at_any_depth_except_in_the_tab(self):
        for context, does in ((fv.FROM_BOARD, fv.QUIT), (fv.OVERLAY, fv.QUIT), (fv.IN_TAB, None)):
            for ev in ("q", "Q"):
                nav = self.opened(context)
                self.assertEqual(nav.key(ev, 10), does, (context, ev))
                self.assertEqual(nav.detail, "j2", "q in the tab leaves the screen as it was")

    def test_going_back_selects_the_job_that_was_opened(self):
        nav = self.opened(fv.FROM_BOARD, job_steps=3)
        nav.key(fv.ESCAPE, 10)
        nav.place(nav.rows, nav.room, nav.length)
        self.assertEqual(nav.job, "j4")
        # F12 with F10: it moved section while shown, and far below the view.
        nav = self.opened(fv.FROM_BOARD)
        nav.key(fv.ESCAPE, 10)
        nav.place([(2, "j1"), (3, "j3"), (40, "j2")], 10, 60)
        self.assertEqual((nav.job, nav.selected_row()), ("j2", 40))
        self.assertIn(40, range(nav.scroll, nav.scroll + nav.room), "back in sight")
        # F12 with F11: it left the lists while shown.
        nav = self.opened(fv.FROM_BOARD)
        nav.key(fv.BACK, 10)
        nav.place([(2, "j1"), (3, "j3")], 10, 60)
        self.assertEqual(nav.job, "j3")

    def test_job_detail_scrolls_and_the_agent_views_scroll_waits_beneath(self):
        nav = placed(scroll=1)
        nav.key(fv.ENTER, 10)
        for ev, at in ((fv.DOWN, 1), ("j", 2), (fv.PAGE_DOWN, 12), (fv.UP, 11), (fv.HOME, 0), (fv.END, 1 << 16)):
            nav.key(ev, 10)
            self.assertEqual(nav.depth[-1].scroll, at, ev)
        self.assertEqual((nav.scroll, nav.job), (1, "j1"))
        self.assertIsNone(nav.key(fv.ENTER, 10), "Enter is PR detail's, not built")
        self.assertEqual(len(nav.depth), 1)

    def test_help_and_a_refresh_keep_the_depth_and_scroll(self):
        nav = self.opened(fv.IN_TAB)
        nav.key(fv.PAGE_DOWN, 10)
        nav.key("?", 10)
        self.assertIsNone(nav.key(fv.ESCAPE, 10), "Esc closes only the help")
        self.assertEqual((nav.detail, nav.depth[-1].scroll), ("j2", 10))
        self.assertEqual(nav.key("r", 10), fv.REFETCH)
        self.assertEqual((nav.detail, nav.depth[-1].scroll), ("j2", 10))



class AgentScreen(unittest.TestCase):
    """The pane's screen at each depth, from the store's records."""

    def setUp(self):
        import queue
        from types import SimpleNamespace
        from test_view_render import CLOSED, JOBS
        fleet = SimpleNamespace(SECTIONS={s: SimpleNamespace(ttl=30, derives=()) for s in ("jobs", "closed_jobs")})
        self.store = fv.Store()
        self.store.put("jobs", {"alice": JOBS})
        self.store.put("closed_jobs", {"alice": CLOSED})
        self.placements = {"alice": SimpleNamespace(host="h", kind="agent")}
        self.view = fv.View(fleet, fv.vr.AGENT_SECTIONS, "alice", self.store, queue.Queue())
        self.nav = fv.AgentNav(fv.OVERLAY)

    def draw(self, height=40):
        return [fv.vr.line_text(l) for l in fv.agent_screen(self.nav, self.view, self.placements, self.store,
                                                            fv.vr.Samples(), True, 100, height, False)]

    def test_enter_draws_the_jobs_detail_and_esc_the_agent_view_with_it_selected(self):
        rows = self.draw()
        self.assertEqual([r for r in rows if r.startswith("> ")][0][:6], "> j34 ")
        self.assertEqual(rows[-1], fv.vr.whole(fv.vr.OVERLAY_JOB_KEYS))
        self.nav.key(fv.DOWN, 10)
        self.nav.key(fv.ENTER, 10)
        rows = self.draw()
        self.assertTrue(rows[0].startswith("alice @ h · j40 · active"), rows[0])
        self.assertIn("Project and topic", rows)
        self.assertEqual(rows[-1], fv.vr.whole(fv.vr.JOB_KEYS))
        self.nav.key("?", 10)
        self.assertTrue(self.draw()[0].startswith("Keys · alice j40"))
        self.nav.key("?", 10)
        self.nav.key(fv.ESCAPE, 10)
        self.assertEqual([r for r in self.draw() if r.startswith("> ")][0][:6], "> j40 ")

    def test_a_job_both_lists_stop_holding_keeps_its_last_values_under_a_line(self):
        """Spec C2 (#83 r1 F1): read lists that no longer hold the job say
        so; nothing claims a read that was made was not."""
        import copy
        self.draw()
        self.nav.key(fv.DOWN, 10)
        self.nav.key(fv.ENTER, 10)
        before = self.draw()
        jobs = copy.deepcopy(self.store.records["jobs"]["alice"])
        jobs["data"]["jobs"]["jobs"] = [j for j in jobs["data"]["jobs"]["jobs"] if j.get("id") != "j40"]
        self.store.put("jobs", {"alice": jobs})
        rows = self.draw()
        self.assertTrue(rows[0].strip().startswith("j40 is no longer listed by alice's jobs (as of "), rows)
        self.assertTrue(rows[1].startswith("alice @ h · j40 · active"), rows[1])
        self.assertFalse(any("not read yet" in r for r in rows), rows)
        self.assertIn("Project and topic", rows)
        self.nav.key(fv.ESCAPE, 10)
        self.assertNotIn("Project and topic", self.draw())
        self.assertTrue(before)

    def test_closed_jobs_read_first_leave_the_first_open_row_selected(self):
        from test_view_render import JOBS
        store = fv.Store()
        store.put("closed_jobs", self.store.records["closed_jobs"])
        self.store = store
        self.view.store = store
        self.assertEqual([r for r in self.draw() if r.startswith("> ")][0][:6], "> j39 ")
        store.put("jobs", {"alice": JOBS})
        self.assertEqual([r for r in self.draw() if r.startswith("> ")][0][:6], "> j34 ")

    def test_job_detail_scroll_is_clamped_where_it_is_drawn(self):
        self.draw()
        self.nav.key(fv.ENTER, 10)
        self.nav.key(fv.END, 10)
        self.draw(height=10)
        self.assertLess(self.nav.depth[-1].scroll, 100)
        self.assertGreater(self.nav.depth[-1].scroll, 0)



class RunningWorktrees(unittest.TestCase):
    """C1 and C2 in the running view: the `worktree` asks the pane makes
    for what it shows, on an injected clock; spec C.1a's running half and
    C.2a's held reply."""

    W = 30.0

    def setUp(self):
        import queue
        import threading
        from types import SimpleNamespace
        self.threading = threading
        self.now = [0.0]
        self.results = queue.Queue()
        fleet = SimpleNamespace(SECTIONS={
            **{s: SimpleNamespace(ttl=30, derives=()) for s in ("jobs", "closed_jobs")},
            "worktrees": SimpleNamespace(ttl=60, derives=(), ctl_s=self.W)})
        self.fleet = fleet
        self.store = fv.Store()
        self.placements = {"alice": SimpleNamespace(host="h", kind="agent")}
        self.view = fv.View(fleet, fv.vr.AGENT_SECTIONS, "alice", self.store, self.results)
        self.nav = fv.AgentNav(fv.OVERLAY)
        self.release = threading.Event()
        self.addCleanup(self.release.set)

    def worktrees(self, ask):
        return fv.Worktrees(self.fleet, self.results, ask=ask, clock=lambda: self.now[0])

    def put_jobs(self, jobs):
        self.store.put("jobs", {"alice": {"status": "ok", "src": "op:jobs", "at": "2026-12-14T17:59:00Z",
                                          "data": {"jobs": {"status": "ok", "jobs": jobs}}}})
        self.store.put("closed_jobs", {"alice": {"status": "ok", "src": "hostexec", "at": "2026-12-14T17:59:00Z",
                                                 "data": {"closed_total": 0, "closed": []}}})

    def draw(self, worktrees, height=40, width=100):
        lines = fv.agent_screen(self.nav, self.view, self.placements, self.store, fv.vr.Samples(), True, width,
                                height, False, worktrees)
        fv.ask_shown(self.nav, self.view, self.store, worktrees, True)
        return [fv.vr.line_text(line) for line in lines]

    def take(self, worktrees, count, timeout=5.0):
        """The next `count` answers off the queue, as the loop takes them."""
        for _ in range(count):
            worktrees.take(self.results.get(timeout=timeout))

    def test_c1a_rows_in_sight_asked_together_a_slow_row_delays_only_itself(self):
        jobs = [{"id": f"j{n}", "state": "queued", "title": f"job {n}", "updated": None, "branch": f"b{n}",
                 "worktree": f"/w/{n}"} for n in range(1, 11)]
        self.put_jobs(jobs)
        whole = fv.vr.agent_layout(fv.agents_of(self.placements, self.store, self.view.sections, {})[0],
                                   fv.vr.Samples(), fv.status(self.view, [], True, self.store), 100, None)
        first = whole.jobs[0][0]
        # Five rows in sight, the first at the body's top: each row is two lines.
        height = len(whole.top) + 1 + 10
        self.nav.scroll = first
        received, cond, third = [], self.threading.Condition(), {}
        answers = {"clean": {"status": "ok", "state": "clean", "changed": 0, "pushed": True, "ahead": 0},
                   "dirty": {"status": "ok", "state": "dirty", "changed": 2, "pushed": True, "ahead": 0}}

        def op(login, job, wait_s):
            with cond:
                received.append(job)
                cond.notify_all()
                # None of the five answered until all five have been asked.
                cond.wait_for(lambda: len(received) >= 5, timeout=5)
            if job == third.get("id"):
                self.release.wait(10)
                return fv.vr.WorktreeRead(why="released")
            return fv.vr.WorktreeRead(reply=answers["dirty" if job == "j2" else "clean"])

        worktrees = self.worktrees(op)
        # The third row in sight, counted from the pane's top.
        third["id"] = "j3"
        rows = self.draw(worktrees, height)
        in_sight = ["j1", "j2", "j3", "j4", "j5"]
        self.assertEqual(sorted((job for _, job in worktrees.asks), key=lambda j: int(j[1:])), in_sight,
                         "the rows in sight, and only those, all asked by the one look")
        with cond:
            self.assertTrue(cond.wait_for(lambda: len(received) >= 5, timeout=5), received)
        self.assertTrue(all(r.endswith(" · worktree …") for r in rows if r.startswith("        branch ")), rows)
        self.take(worktrees, 4)
        self.now[0] = self.W - 10
        rows = self.draw(worktrees, height)
        seconds = [r for r in rows if r.startswith("        branch ")]
        self.assertEqual(seconds, ["        branch b1 · worktree clean",
                                   "        branch b2 · worktree dirty 2 changed",
                                   "        branch b3 · worktree …",
                                   "        branch b4 · worktree clean",
                                   "        branch b5 · worktree clean"])
        self.now[0] = self.W + 30
        rows = self.draw(worktrees, height)
        self.assertIn("        branch b3 · worktree ?", rows)
        self.assertFalse(any("worktree clean" in r for r in rows if r.startswith("        branch b3")))
        self.assertEqual(sorted(set(received), key=lambda j: int(j[1:])), in_sight,
                         "no row out of sight was ever asked")
        self.assertEqual(sorted((job for _, job in worktrees.asks), key=lambda j: int(j[1:])), in_sight)

    def test_a_row_whose_second_line_alone_is_in_sight_is_asked(self):
        jobs = [{"id": f"j{n}", "state": "queued", "title": f"job {n}", "updated": None, "branch": f"b{n}",
                 "worktree": f"/w/{n}"} for n in range(1, 5)]
        self.put_jobs(jobs)
        whole = fv.vr.agent_layout(fv.agents_of(self.placements, self.store, self.view.sections, {})[0],
                                   fv.vr.Samples(), fv.status(self.view, [], True, self.store), 100, None)
        self.assertEqual(whole.spans, [2, 2, 2, 2])
        self.nav.scroll = whole.jobs[0][0] + 1        # j1's second line at the top
        asked = []
        worktrees = self.worktrees(lambda login, job, wait_s: asked.append(job))
        self.draw(worktrees, len(whole.top) + 1 + 4)
        self.assertEqual(sorted(job for _, job in worktrees.asks), ["j1", "j2", "j3"])

    def test_a_resting_pane_does_not_refresh_and_a_focused_one_does_after_the_ttl(self):
        self.put_jobs([{"id": "j1", "state": "active", "title": "t", "updated": None, "branch": "b",
                        "worktree": "/w"}])
        asked = []

        def op(login, job, wait_s):
            asked.append(job)
            return fv.vr.WorktreeRead(reply={"status": "ok", "state": "clean", "changed": 0})

        worktrees = self.worktrees(op)
        self.draw(worktrees)
        self.take(worktrees, 1)
        self.now[0] = 61.0
        worktrees.want("alice", ["j1"], False)
        self.assertEqual(asked, ["j1"], "not focused: no refresh")
        worktrees.want("alice", ["j1"], True)
        self.assertEqual(worktrees.reads("alice")["j1"].reply["state"], "clean", "the last answer stays while out")
        self.take(worktrees, 1)
        self.assertEqual(asked, ["j1", "j1"])
        # `r` makes the rows shown due again, before their TTL; a pane that
        # rests after the press still asks nothing, and keeps them due
        # (#87 r3 F6: the focus gate is all that holds a due row back).
        worktrees.refetch("alice")
        worktrees.want("alice", ["j1"], False)
        self.assertEqual(asked, ["j1", "j1"], "not focused: a due row is not asked")
        self.assertTrue(worktrees.asks[("alice", "j1")].due)
        worktrees.want("alice", ["j1"], True)
        self.take(worktrees, 1)
        self.assertEqual(asked, ["j1", "j1", "j1"])

    def test_an_answer_after_its_wait_stays_failed(self):
        self.put_jobs([{"id": "j1", "state": "active", "title": "t", "updated": None, "branch": "b",
                        "worktree": "/w"}])
        late = self.threading.Event()

        def op(login, job, wait_s):
            late.wait(5)
            self.now[0] = self.W + 1
            return fv.vr.WorktreeRead(reply={"status": "ok", "state": "clean", "changed": 0})

        worktrees = self.worktrees(op)
        self.draw(worktrees)
        late.set()
        self.take(worktrees, 1)
        self.assertEqual(worktrees.reads("alice")["j1"].why, "no answer within 30 s")

    def test_c2a_held_reply_then_released_in_the_running_job_view(self):
        import test_report_render as t
        self.put_jobs([t.c2a_job()])
        reply = t.C2A_TABLE[0][1]

        def op(login, job, wait_s):
            self.release.wait(10)
            return fv.vr.WorktreeRead(reply=reply)

        worktrees = self.worktrees(op)
        self.draw(worktrees)
        self.nav.key(fv.ENTER, 10)
        rows = self.draw(worktrees)
        self.assertEqual(t.section_of(rows, "Branch"), [t.BRANCH, fv.vr.UNREAD])
        self.assertEqual(t.section_of(rows, "Worktree"), [t.WORKTREE, fv.vr.UNREAD])
        self.now[0] = self.W - 10
        rows = self.draw(worktrees)
        self.assertEqual(t.section_of(rows, "Branch"), [t.BRANCH, fv.vr.UNREAD])
        self.assertEqual(t.section_of(rows, "Worktree"), [t.WORKTREE, fv.vr.UNREAD])
        self.assertNotIn("clean", " ".join(rows).replace(t.WORKTREE, ""))
        self.assertNotIn("not pushed", " ".join(rows))
        self.release.set()
        self.take(worktrees, 1)
        rows = self.draw(worktrees)
        self.assertEqual(t.section_of(rows, "Branch"), [t.BRANCH, "pushed as of alice's last fetch"])
        self.assertEqual(t.section_of(rows, "Worktree"), [t.WORKTREE, "clean"])

    def test_a_closed_job_or_one_without_a_worktree_is_never_asked(self):
        self.put_jobs([{"id": "j1", "state": "active", "title": "t", "updated": None, "branch": "b",
                        "worktree": None},
                       {"id": "j2", "state": "active", "title": "t", "updated": None}])
        self.store.put("closed_jobs", {"alice": {"status": "ok", "src": "hostexec", "at": None, "data": {
            "closed_total": 1, "closed": [{"id": "j3", "title": "c", "state": "done", "updated": None}]}}})
        asked = []
        worktrees = self.worktrees(lambda login, job, wait_s: asked.append(job))
        rows = self.draw(worktrees)
        self.assertEqual(asked, [])
        self.assertIn("        branch b · worktree -", rows)
        self.assertEqual(fv.asked_jobs(self.store.get("jobs", "alice"), ["j1", "j2", "j3"]), [])

    def test_c1b_oldest_value_counts_the_readings_in_sight_with_a_state(self):
        # Spec C.1b (j329): sections read 10 s ago; in sight, j1 shows a
        # reading answered 70 s ago (its re-ask held out) and j2 a `?` from
        # 5 min ago; j9, out of sight, keeps one answered 10 min ago.
        import datetime
        utc = datetime.timezone.utc
        real = fv.utc_now
        fv.utc_now = lambda: datetime.datetime(2026, 12, 14, 17, 59, 10, tzinfo=utc)
        self.addCleanup(lambda: setattr(fv, "utc_now", real))
        self.store.fetched = True
        self.put_jobs([{"id": f"j{n}", "state": "queued", "title": f"job {n}", "updated": None, "branch": f"b{n}",
                        "worktree": f"/w/{n}"} for n in range(1, 10)])
        asked = []

        def ask(login, job, wait_s):
            asked.append(job)
            self.release.wait(10)
            return fv.vr.WorktreeRead(why="released")

        worktrees = self.worktrees(ask)
        clean = {"status": "ok", "state": "clean"}
        worktrees.asks[("alice", "j1")] = fv.WorktreeAsk(1, 0.0, fv.vr.WorktreeRead(clean, at="2026-12-14T17:58:00Z"),
                                                         -70.0, out=True)
        worktrees.asks[("alice", "j2")] = fv.WorktreeAsk(2, -330.0, fv.vr.WorktreeRead(
            why="no answer within 30 s", at="2026-12-14T17:54:10Z"), -300.0, out=False)
        worktrees.asks[("alice", "j9")] = fv.WorktreeAsk(3, -600.0, fv.vr.WorktreeRead(
            clean, at="2026-12-14T17:49:10Z"), -600.0, out=False)
        # j3, answered 40 s ago, is under the TTL: only `r` makes it due, so
        # it is what shows the due flag acting (#87 r2 F7; C.1b's row B).
        worktrees.asks[("alice", "j3")] = fv.WorktreeAsk(4, -40.0, fv.vr.WorktreeRead(
            clean, at="2026-12-14T17:58:30Z"), -40.0, out=False)
        worktrees.tokens = 4
        rows = self.draw(worktrees, height=20)
        self.assertNotIn("j9", [self.nav.rows[i][1] for i in self.nav.drawn()], "j9 is out of sight")
        self.assertIn("j2", [self.nav.rows[i][1] for i in self.nav.drawn()])
        self.assertIn("j3", [self.nav.rows[i][1] for i in self.nav.drawn()])
        self.assertNotIn("j3", asked, "under the TTL, not asked before `r`")
        self.assertTrue(rows[0].endswith("· live · oldest value 1 min ago"), rows[0])
        # `r` makes the answered rows due; it does not age their readings.
        worktrees.refetch("alice")
        rows = self.draw(worktrees, height=20)
        self.assertTrue(rows[0].endswith("· live · oldest value 1 min ago"), rows[0])
        self.assertIn("j2", asked, "the due row in sight is asked again")
        self.assertIn("j3", asked, "`r` made the row under the TTL due")
        self.assertNotIn("j9", asked, "never the one out of sight")
        self.assertTrue(worktrees.asks[("alice", "j9")].due)
        self.assertEqual(worktrees.asks[("alice", "j9")].answered, -600.0)

    def test_the_age_drawn_is_never_younger_than_a_reading_in_sight_at_any_size(self):
        # An older age can lengthen the title on a narrow pane and take the
        # last row out of sight (#87 r2 F5). The age stays the older one
        # only there, where the sections' age would bring that row back.
        import datetime
        utc = datetime.timezone.utc
        real = fv.utc_now
        fv.utc_now = lambda: datetime.datetime(2026, 12, 14, 17, 59, 10, tzinfo=utc)
        self.addCleanup(lambda: setattr(fv, "utc_now", real))
        self.store.fetched = True
        self.put_jobs([{"id": f"j{n}", "state": "queued", "title": f"job {n}", "updated": None, "branch": f"b{n}",
                        "worktree": f"/w/{n}"} for n in range(1, 11)])
        clean = {"status": "ok", "state": "clean"}

        def worktrees(old: bool):
            w = self.worktrees(lambda *a: fv.vr.WorktreeRead(why="not asked here"))
            for n in range(1, 11):
                at = "2026-12-14T17:49:10Z" if old and n == 5 else "2026-12-14T17:59:09Z"
                w.asks[("alice", f"j{n}")] = fv.WorktreeAsk(n, -1.0, fv.vr.WorktreeRead(clean, at=at), -1.0,
                                                            out=False)
            w.tokens = 10
            return w

        def drawn(old: bool, width: int, height: int) -> tuple[bool, list[str]]:
            self.nav = fv.AgentNav(fv.OVERLAY)
            lines = fv.agent_screen(self.nav, self.view, self.placements, self.store, fv.vr.Samples(), True,
                                    width, height, False, worktrees(old))
            top = " ".join(fv.vr.line_text(line) for line in lines[:3])
            return "10 min ago" in top, [self.nav.rows[i][1] for i in self.nav.drawn()]

        seen = set()
        for host in ("h", "develop-qzapp-a-long-host-name"):
            self.placements["alice"].host = host
            for height in range(12, 30):
                for width in range(20, 61):
                    counted, rows = drawn(True, width, height)
                    if "j5" in rows:
                        self.assertTrue(counted, f"{host} {width}x{height}: j5's reading in sight, age younger")
                        seen.add("in sight, counted")
                    elif counted:
                        # Only where no layout is a fixed point: with the
                        # sections' age j5 comes back into sight.
                        self.assertIn("j5", drawn(False, width, height)[1],
                                      f"{host} {width}x{height}: j5 out of sight counted")
                        seen.add("no fixed point, older kept")
                    else:
                        seen.add("out of sight, not counted")
        self.assertEqual(seen, {"in sight, counted", "no fixed point, older kept", "out of sight, not counted"})

    def test_a_row_whose_reading_sets_the_age_is_asked_though_the_second_layout_hides_it(self):
        # With no fixed point the counted row (j5) is in sight only in the
        # first layout; it is asked as a row in sight is (past its TTL, or
        # made due by `r`), so the age it sets is refreshed and the next
        # frame shows a young age with j5 back in sight, the first row in
        # sight unmoved (#87 r3 F5; C.1b's narrow-pane check). Every size of
        # the age sweep where the case holds is run.
        import datetime
        utc = datetime.timezone.utc
        real = fv.utc_now
        fv.utc_now = lambda: datetime.datetime(2026, 12, 14, 17, 59, 10, tzinfo=utc)
        self.addCleanup(lambda: setattr(fv, "utc_now", real))
        self.store.fetched = True
        self.put_jobs([{"id": f"j{n}", "state": "queued", "title": f"job {n}", "updated": None, "branch": f"b{n}",
                        "worktree": f"/w/{n}"} for n in range(1, 11)])
        clean = {"status": "ok", "state": "clean"}

        def frame(worktrees, width, height):
            rows = self.draw(worktrees, height=height, width=width)
            return " ".join(rows[:3]), [self.nav.rows[i][1] for i in self.nav.drawn()]

        def setup(j5_answered: float):
            import queue
            self.nav = fv.AgentNav(fv.OVERLAY)
            # A queue of its own: an earlier size's answers never reach it.
            self.results = queue.Queue()
            worktrees = fv.Worktrees(self.fleet, self.results, ask=lambda *a: fv.vr.WorktreeRead(clean),
                                     clock=lambda: self.now[0],
                                     wall=lambda: datetime.datetime(2026, 12, 14, 17, 59, 9, tzinfo=utc))
            for n in range(1, 11):
                at = "2026-12-14T17:49:10Z" if n == 5 else "2026-12-14T17:59:09Z"
                # j6 is past its TTL too, so only being out of sight and
                # uncounted keeps it unasked (#87 r5 s2: seeded fresh, its
                # check could not fail).
                answered = j5_answered if n == 5 else -600.0 if n == 6 else self.now[0]
                worktrees.asks[("alice", f"j{n}")] = fv.WorktreeAsk(n, answered, fv.vr.WorktreeRead(clean, at=at),
                                                                    answered, out=False)
            worktrees.tokens = 10
            return worktrees

        cases = 0
        for host in ("h", "develop-qzapp-a-long-host-name"):
            self.placements["alice"].host = host
            for height in range(12, 30):
                for width in range(20, 61):
                    where = f"{host} {width}x{height}"
                    # Past its TTL: asked on the first frame.
                    worktrees = setup(-600.0)
                    top, drawn = frame(worktrees, width, height)
                    if not ("10 min ago" in top and "j5" not in drawn and "j5" in self.nav.counted):
                        continue
                    cases += 1
                    first = drawn[0] if drawn else None
                    # Read off the asks, which `want` writes before the
                    # thread starts, never off what the thread appends.
                    self.assertTrue(worktrees.asks[("alice", "j5")].out, f"{where}: j5 asked")
                    self.assertNotIn("j6", drawn + self.nav.counted, f"{where}: j6 neither drawn nor counted")
                    self.assertFalse(worktrees.asks[("alice", "j6")].out, f"{where}: j6 past its TTL, not asked")
                    self.take(worktrees, 1)
                    top, drawn = frame(worktrees, width, height)
                    self.assertNotIn("10 min ago", top, where)
                    self.assertIn("j5", drawn, where)
                    self.assertEqual(drawn[0], first, f"{where}: the first row in sight is the same")
                    # Under its TTL: asked only once `r` makes it due.
                    worktrees = setup(self.now[0])
                    frame(worktrees, width, height)
                    self.assertFalse(worktrees.asks[("alice", "j5")].out, f"{where}: under the TTL, not asked")
                    worktrees.refetch("alice")
                    frame(worktrees, width, height)
                    self.assertTrue(worktrees.asks[("alice", "j5")].out, f"{where}: `r` made it due")
                    self.take(worktrees, 1)
        self.assertGreater(cases, 0, "the sweep reaches the case")

    def test_c1b_a_row_drawn_with_a_shorter_older_age_counts_too(self):
        # `1 h ago` is a cell shorter than `10 s ago`: its title can give a
        # line and draw a row the sections' age did not, whose older reading
        # counts too, laid out again until no reading drawn is older than
        # the age (#89 r3 F8 and r4 F10; C.1b "Shorter older age"). The
        # spec's j10 is never drawn from the top at heights 12-29 (j6 at
        # most), so the newly drawn row here is j5, the one these sizes reach.
        import datetime
        import queue
        utc = datetime.timezone.utc
        real = fv.utc_now
        fv.utc_now = lambda: datetime.datetime(2026, 12, 14, 17, 59, 10, tzinfo=utc)
        self.addCleanup(lambda: setattr(fv, "utc_now", real))
        self.store.fetched = True
        # The sections were read at 17:59:00: 10 s old.
        self.put_jobs([{"id": f"j{n}", "state": "queued", "title": f"job {n}", "updated": None, "branch": f"b{n}",
                        "worktree": f"/w/{n}"} for n in range(1, 11)])
        clean = {"status": "ok", "state": "clean"}
        one_h = "2026-12-14T16:59:10Z"

        def drawn_with(ats: dict, width: int, height: int):
            self.nav = fv.AgentNav(fv.OVERLAY)
            self.results = queue.Queue()
            w = self.worktrees(lambda *a: fv.vr.WorktreeRead(why="not asked here"))
            for n in range(1, 11):
                job = f"j{n}"
                # j5's old reading is past the TTL (the clock is 0, the TTL
                # 60 s); every other one is not.
                answered = -7200.0 if job == "j5" else 0.0
                w.asks[("alice", job)] = fv.WorktreeAsk(n, answered, fv.vr.WorktreeRead(
                    clean, at=ats.get(job, "2026-12-14T17:59:09Z")), answered, out=False)
            w.tokens = 10
            lines = fv.agent_screen(self.nav, self.view, self.placements, self.store, fv.vr.Samples(), True,
                                    width, height, False, w)
            fv.ask_shown(self.nav, self.view, self.store, w, True)
            return fv.vr.line_text(lines[0]), [self.nav.rows[i][1] for i in self.nav.drawn()], w

        two_h = {"j3": one_h, "j5": "2026-12-14T15:59:10Z"}
        ten_h = {"j3": one_h, "j5": "2026-12-14T07:59:10Z"}
        shorter = longer = 0
        for host in ("h", "develop-qzapp-a-long-host-name"):
            self.placements["alice"].host = host
            for height in range(12, 30):
                for width in range(20, 61):
                    where = f"{host} {width}x{height}"
                    line1, drawn, _ = drawn_with(two_h, width, height)
                    if "j5" in drawn:
                        self.assertIn("2 h ago", line1, f"{where}: j5 drawn, line 1 younger")
                    elif "j3" in drawn:
                        self.assertIn("1 h ago", line1, where)
                    young = drawn_with({}, width, height)[1]
                    with_1h = drawn_with({"j3": one_h}, width, height)[1]
                    if "j5" in drawn and "j5" not in young:
                        shorter += 1
                    if "j5" in with_1h and "j5" not in young:
                        # 10 h ago is 8 cells again: j5 goes out of sight,
                        # the age stays its, the view does not move, and j5
                        # is asked, its answer past the TTL.
                        line1, drawn, w = drawn_with(ten_h, width, height)
                        self.assertIn("10 h ago", line1, where)
                        self.assertNotIn("j5", drawn, where)
                        self.assertEqual(drawn[0], with_1h[0], f"{where}: the first row in sight is the same")
                        self.assertTrue(w.asks[("alice", "j5")].out, f"{where}: j5 asked")
                        longer += 1
        self.assertGreater(shorter, 0, "the case: j5 drawn only with the 7-cell age")
        self.assertGreater(longer, 0, "the case: j5 hidden again by the 8-cell 10 h ago")

    def test_a_hidden_row_that_set_no_age_is_not_asked(self):
        # j4's old reading, in sight in both layouts, sets the age and hides
        # j5; j5 has never been asked and set nothing, so it waits until it
        # is in sight (#87 r4 F7; C1 asks only for the rows in sight).
        import datetime
        utc = datetime.timezone.utc
        real = fv.utc_now
        fv.utc_now = lambda: datetime.datetime(2026, 12, 14, 17, 59, 10, tzinfo=utc)
        self.addCleanup(lambda: setattr(fv, "utc_now", real))
        self.store.fetched = True
        self.placements["alice"].host = "develop-qzapp-a-long-host-name"
        self.put_jobs([{"id": f"j{n}", "state": "queued", "title": f"job {n}", "updated": None, "branch": f"b{n}",
                        "worktree": f"/w/{n}"} for n in range(1, 11)])
        clean = {"status": "ok", "state": "clean"}
        worktrees = self.worktrees(lambda *a: fv.vr.WorktreeRead(clean))
        for n in range(1, 5):
            at = "2026-12-14T17:49:10Z" if n == 4 else "2026-12-14T17:59:09Z"
            worktrees.asks[("alice", f"j{n}")] = fv.WorktreeAsk(n, 0.0, fv.vr.WorktreeRead(clean, at=at), 0.0,
                                                                out=False)
        worktrees.tokens = 4
        rows = self.draw(worktrees, height=26, width=56)
        self.assertIn("10 min ago", " ".join(rows[:3]))
        drawn = [self.nav.rows[i][1] for i in self.nav.drawn()]
        self.assertEqual(drawn[-1], "j4", "the case itself: the older age's title hides j5")
        self.assertEqual(self.nav.counted, ["j4"])
        self.assertNotIn(("alice", "j5"), worktrees.asks, "never asked, set nothing: not asked")

    def test_job_detail_counts_its_one_reading(self):
        import datetime
        utc = datetime.timezone.utc
        real = fv.utc_now
        fv.utc_now = lambda: datetime.datetime(2026, 12, 14, 17, 59, 10, tzinfo=utc)
        self.addCleanup(lambda: setattr(fv, "utc_now", real))
        self.store.fetched = True
        self.put_jobs([{"id": "j1", "state": "active", "title": "t", "updated": None, "branch": "b",
                        "worktree": "/w"}])
        worktrees = self.worktrees(lambda *a: fv.vr.WorktreeRead(why="x"))
        worktrees.asks[("alice", "j1")] = fv.WorktreeAsk(1, -90.0, fv.vr.WorktreeRead(
            {"status": "ok", "state": "clean"}, at="2026-12-14T17:57:40Z"), -90.0, out=False)
        self.nav.depth.append(fv.Level(fv.JOB, "j1"))
        rows = self.draw(worktrees)
        self.assertIn("oldest value 1 min ago", rows[0])

    def test_an_answer_carries_the_wall_clock_it_came_at(self):
        import datetime
        import queue
        results = queue.Queue()
        w = fv.Worktrees(self.fleet, results, ask=lambda *a: fv.vr.WorktreeRead({"status": "ok", "state": "clean"}),
                         clock=lambda: 0.0,
                         wall=lambda: datetime.datetime(2026, 12, 14, 18, 0, 5, tzinfo=datetime.timezone.utc))
        w.want("alice", ["j1"], True)
        w.take(results.get(timeout=5))
        self.assertEqual(w.reads("alice")["j1"].at, "2026-12-14T18:00:05Z")

    def test_a_job_id_that_is_no_job_id_is_never_asked_and_reads_failed(self):
        # Another account's jobs op copies `id` through unchecked: a list or
        # an object once crashed the pane, and `-x` would reach fabric-ctl's
        # argv as an option (#87 r1 F1).
        bad = (["x"], {"a": 1}, None, fv.vr.NONE, "-x", "j1 ")
        jobs = [{"id": i, "state": "active", "title": f"t{n}", "updated": None, "branch": f"b{n}",
                 "worktree": f"/w/{n}"} for n, i in enumerate(bad)]
        jobs.append({"state": "active", "title": "absent", "updated": None, "branch": "bz", "worktree": "/w/z"})
        jobs.append({"id": "j9", "state": "active", "title": "good", "updated": None, "branch": "bg",
                     "worktree": "/w/g"})
        self.put_jobs(jobs)
        asked = []
        worktrees = self.worktrees(lambda login, job, wait_s: asked.append(job))
        rows = self.draw(worktrees)
        seconds = [r for r in rows if r.startswith("        branch ")]
        self.assertEqual(len(seconds), len(jobs), rows)
        for r in seconds:
            self.assertEqual(r.endswith(" · worktree …"), r.startswith("        branch bg "), r)
            if not r.startswith("        branch bg "):
                self.assertTrue(r.endswith(" · worktree ?"), r)
        self.take(worktrees, 1)
        self.assertEqual(asked, ["j9"])
        self.assertTrue(self.results.empty(), "one ask, for the one job id")
        ids = [j.get("id") for j in jobs] + ["j9"]
        self.assertEqual(fv.asked_jobs(self.store.get("jobs", "alice"), ids), ["j9", "j9"])


class AskWorktree(unittest.TestCase):
    """The real ask: a fabric-ctl's rows read as fleet.py reads them."""

    def ctl(self, body: str) -> str:
        d = tempfile.mkdtemp()
        path = os.path.join(d, "fabric-ctl")
        with open(path, "w") as f:
            f.write("#!/bin/sh\n" + body + "\n")
        os.chmod(path, 0o755)
        return path

    def test_the_argv_and_the_rows(self):
        log = os.path.join(tempfile.mkdtemp(), "argv")
        reply = {"status": "ok", "job": "j1", "state": "clean", "changed": 0}
        rows = [{"account": "bob", "status": "ok", "worktree": {"status": "ok"}},
                {"account": "alice", "status": "ok", "worktree": reply}]
        ctl = self.ctl(f'echo "$@" > {log}\n' + "\n".join(f"echo '{json.dumps(r)}'" for r in rows))
        self.assertEqual(fv.ask_worktree("alice", "j1", 30.0, ctl), fv.vr.WorktreeRead(reply=reply))
        with open(log) as f:
            self.assertEqual(f.read().split(), ["alice", "worktree", "j1", "--json", "--timeout", "30"])

    def test_each_failure_says_why(self):
        cases = (("echo 'relay refused' >&2; exit 3", "fabric-ctl worktree: relay refused"),
                 ("exit 4", "fabric-ctl worktree: exit 4, no row"),
                 ("""echo '{"account": "alice", "status": "unreachable"}'""",
                  "the control agent did not answer: unreachable"),
                 ("""echo '{"account": "alice", "status": "ok"}'""",
                  "the control agent answered without a worktree result (an agentd that does not know the op)"))
        for body, why in cases:
            self.assertEqual(fv.ask_worktree("alice", "j1", 30.0, self.ctl(body)).why, why, body)
        self.assertTrue(fv.ask_worktree("alice", "j1", 30.0, "/nonexistent/fabric-ctl").why.startswith(
            "fabric-ctl could not run: "))

    def test_a_hung_fabric_ctl_is_killed_past_its_wait(self):
        import time
        real = fv.WORKTREE_KILL_AFTER_S
        fv.WORKTREE_KILL_AFTER_S = 0.1
        self.addCleanup(lambda: setattr(fv, "WORKTREE_KILL_AFTER_S", real))
        start = time.monotonic()
        read = fv.ask_worktree("alice", "j1", 0.2, self.ctl("sleep 30 & sleep 30"))
        self.assertEqual(read.why, "fabric-ctl did not answer within 0.2 s")
        self.assertLess(time.monotonic() - start, 5)


class HandOverFile(unittest.TestCase):
    """Item D's hand-over, written by job_shell into a private runtime
    directory, for the pane named by HERDR_PANE_ID."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.chmod(self.tmp.name, 0o700)
        self.env = {"XDG_RUNTIME_DIR": self.tmp.name, "HERDR_PANE_ID": "w1-3"}
        self.path = os.path.join(self.tmp.name, "fabric-fleet", "selection", "w1-3.json")

    def tearDown(self):
        self.tmp.cleanup()

    def kept(self):
        if not os.path.exists(self.path):
            return None
        with open(self.path) as f:
            doc = json.load(f)
        return doc["login"], doc["job"]

    def test_written_on_entering_detail_and_removed_on_leaving_it(self):
        handover = fv.HandOver(self.env)
        nav = placed()
        handover.keep(None)
        self.assertIsNone(self.kept())
        nav.key(fv.ENTER, 10)
        handover.keep(("alice", nav.detail))
        self.assertEqual(self.kept(), ("alice", "j1"))
        nav.key(fv.ESCAPE, 10)
        handover.keep(None if nav.detail is None else ("alice", nav.detail))
        self.assertIsNone(self.kept())

    def test_another_job_replaces_it_and_focus_renews_it(self):
        calls = []
        handover = fv.HandOver(self.env, write=lambda env, *w: calls.append(w), remove=lambda env: calls.append(None))
        handover.keep(("alice", "j1"))
        handover.keep(("alice", "j1"))
        self.assertEqual(calls, [("alice", "j1")], "not again while nothing changed")
        handover.keep(("alice", "j1"), focus_in=True)
        handover.keep(("alice", "j2"))
        handover.keep(None)
        handover.keep(None, focus_in=True)
        self.assertEqual(calls, [("alice", "j1"), ("alice", "j1"), ("alice", "j2"), None])

    def test_focus_in_writes_it_again_after_it_was_removed_behind_the_view(self):
        handover = fv.HandOver(self.env)
        handover.keep(("alice", "j40"))
        os.unlink(self.path)
        handover.keep(("alice", "j40"), focus_in=True)
        self.assertEqual(self.kept(), ("alice", "j40"))

    def test_every_way_run_ends_removes_it(self):
        def ends(how):
            def inner(curses, screen, fleet, mode, login, in_tab, handover):
                handover.keep(("alice", "j40"))
                self.assertEqual(self.kept(), ("alice", "j40"))
                if how == "return":
                    return 0
                raise how
            return inner

        saved_run, saved_env = fv._run, dict(os.environ)
        os.environ.update(self.env)
        try:
            for how in ("return", SystemExit(0), KeyboardInterrupt(), RuntimeError("boom")):
                fv._run = ends(how)
                try:
                    fv.run(None, None, None, "agent", "alice")
                except (SystemExit, KeyboardInterrupt, RuntimeError):
                    pass
                self.assertIsNone(self.kept(), how)
        finally:
            fv._run = saved_run
            os.environ.clear()
            os.environ.update(saved_env)

    def test_a_board_or_an_agent_view_never_writes_one(self):
        handover = fv.HandOver(self.env)
        handover.keep(None, focus_in=True)
        handover.close()
        self.assertFalse(os.path.exists(os.path.dirname(self.path)) and os.listdir(os.path.dirname(self.path)))


class ShellKeyFooter(unittest.TestCase):
    """Section 6: job detail names prefix+t only where the config binds it."""

    def detail(self, context, key):
        nav = fv.AgentNav(context, shell_key=key)
        nav.depth.append(fv.Level(fv.JOB, "j7", 0))
        return nav

    def test_named_only_when_bound_and_only_on_job_detail(self):
        for context in (fv.FROM_BOARD, fv.OVERLAY, fv.IN_TAB):
            with self.subTest(context=context):
                self.assertNotIn("prefix+t", fv.vr.whole(self.detail(context, None).keys()))
                self.assertIn("prefix+t shell", fv.vr.whole(self.detail(context, "prefix+t").keys()))
                self.assertIn("prefix+t", [k for k, _ in self.detail(context, "prefix+t").help_keys()])
                self.assertNotIn("prefix+t", fv.vr.whole(fv.AgentNav(context, shell_key="prefix+t").keys()))

    def test_every_agent_nav_the_view_makes_gets_the_key(self):
        """#83 r1 F4: the board's Enter made its AgentNav without the key, so
        context (a) never named it. Every construction in fabric_view passes
        it."""
        import inspect
        import re
        source = inspect.getsource(fv)
        made = re.findall(r"AgentNav\(([^()]*)\)", source)
        self.assertTrue(made)
        for args in made:
            self.assertIn("shell_key=", args, f"AgentNav({args}) is made without the shell key")


class PlacementsOf(unittest.TestCase):
    """agent-fabric ea9eeafc7 dropped load_placements' root: the views read
    a checkout from either side of it."""

    def test_both_shapes(self):
        from types import SimpleNamespace
        roots = SimpleNamespace(engine_root=lambda: "/af")
        old = SimpleNamespace(roots=roots, load_placements=lambda root: {"a": root})
        new = SimpleNamespace(roots=roots, load_placements=lambda: {"b": None})
        self.assertEqual(fv.placements_of(old), {"a": "/af"})
        self.assertEqual(fv.placements_of(new), {"b": None})


class ExitOnSignals(unittest.TestCase):
    """#83 r1 F3: a pane closed by herdr (SIGHUP, then SIGTERM) still runs
    the view's finally, which removes the hand-over."""

    def test_sighup_and_sigterm_run_finally(self):
        import signal as sg
        import subprocess as sp
        import sys
        import tempfile
        here = os.path.dirname(os.path.abspath(__file__))
        for sig in (sg.SIGHUP, sg.SIGTERM):
            with self.subTest(sig=sig), tempfile.TemporaryDirectory() as d:
                mark = os.path.join(d, "finally")
                code = ("import sys, time; sys.path.insert(0, sys.argv[1]); import fabric_view as fv\n"
                        "fv.exit_on_signals()\n"
                        "try:\n    print('ready', flush=True); time.sleep(30)\n"
                        "finally:\n    open(sys.argv[2], 'w').close()\n")
                env = {k: v for k, v in os.environ.items() if not k.startswith("HERDR")}
                p = sp.Popen([sys.executable, "-c", code, here, mark], stdout=sp.PIPE, env=env)
                self.assertEqual(p.stdout.readline().strip(), b"ready")
                p.send_signal(sig)
                p.wait(10)
                p.stdout.close()
                self.assertTrue(os.path.exists(mark), f"finally did not run on {sig}")



class PainterLastRow(unittest.TestCase):
    """#93 r1 F1: the live painter gives the footer's row every cell, so a
    footer that fills the pane keeps `? keys` whole, as a snapshot does."""

    def paint(self, lines, height, width):
        class Screen:
            def __init__(self):
                self.rows = {}

            def erase(self):
                pass

            def refresh(self):
                pass

            def getmaxyx(self):
                return height, width

            def addstr(self, y, x, text, attr=0):
                self.rows[y] = self.rows.get(y, "") + text
                if y == height - 1 and x + fv.vr.cells(text) >= width:
                    raise FakeCurses.error("the corner")   # as curses does

        class FakeCurses:
            class error(Exception):
                pass
            A_NORMAL = A_DIM = A_BOLD = A_REVERSE = 0

            @staticmethod
            def has_colors():
                return False

        screen = Screen()
        fv.Painter(FakeCurses, screen).paint(lines)
        return screen.rows

    def test_a_footer_that_fills_the_last_row_is_drawn_whole(self):
        for key, in_tab, width in (("prefix+t", True, 40), ("prefix+t", True, 24), ("prefix+t", False, 33)):
            with self.subTest(in_tab=in_tab, width=width):
                footer = fv.vr.footer_text(fv.vr.job_shell_keys(key, in_tab), width)
                self.assertEqual(fv.vr.cells(footer), width)
                rows = self.paint([[("body", fv.vr.NORMAL)], [(footer, fv.vr.DIM)]], 2, width)
                self.assertEqual(rows[1], footer)


if __name__ == "__main__":
    unittest.main()
