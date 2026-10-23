import json
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from history import Events, History, MARKER, Markers, TAB_PADDING


def snapshot(workspace, tab, tabs, labels=None, workspace_labels=None):
    labels = labels or {}
    workspace_labels = workspace_labels or {}
    workspaces = {}
    for w, t in tabs:
        workspaces.setdefault(w, t)
    workspaces[workspace] = tab
    return {
        "focused_workspace_id": workspace,
        "focused_tab_id": tab,
        "workspaces": [
            {
                "workspace_id": w, "active_tab_id": t,
                "label": workspace_labels.get(w, w),
            }
            for w, t in workspaces.items()
        ],
        "tabs": [
            {"workspace_id": w, "tab_id": t, "label": labels.get(t, t)}
            for w, t in tabs
        ],
        "panes": [],
    }


def focus(history, workspace, tab):
    history.event({"event": "workspace_focused", "data": {"workspace_id": workspace}})
    history.event({"event": "tab_focused", "data": {"workspace_id": workspace, "tab_id": tab}})


class HistoryTests(unittest.TestCase):
    def test_empty_session_clears_previous_targets(self):
        history = History()
        focus(history, "a", "a1")
        focus(history, "b", "b1")
        history.reconcile({"workspaces": [], "tabs": []})
        self.assertIsNone(history.target("last-workspace", None))
        self.assertIsNone(history.target("last-tab", "a"))

    def test_new_listener_does_not_invent_previous_targets(self):
        history = History()
        history.reconcile(snapshot("a", "a2", [("a", "a1"), ("a", "a2"), ("b", "b1")]))
        self.assertIsNone(history.target("last-tab", "a"))
        self.assertIsNone(history.target("last-workspace", "a"))

    def test_repeated_focus_does_not_replace_previous_tab(self):
        history = History()
        focus(history, "a", "a1")
        focus(history, "a", "a2")
        focus(history, "a", "a2")
        self.assertEqual(history.target("last-tab", "a"), "a1")
        focus(history, "a", "a1")
        self.assertEqual(history.target("last-tab", "a"), "a2")

    def test_tab_histories_survive_workspace_round_trip(self):
        history = History()
        for w, t in [("a", "a1"), ("a", "a2"), ("b", "b1"), ("b", "b2"), ("a", "a2")]:
            focus(history, w, t)
        self.assertEqual(history.target("last-tab", "a"), "a1")
        self.assertEqual(history.target("last-tab", "b"), "b1")
        self.assertEqual(history.target("last-workspace", "a"), "b")
        focus(history, "b", "b2")
        self.assertEqual(history.target("last-workspace", "b"), "a")

    def test_closed_targets_fall_back_to_last_live_visit(self):
        history = History()
        for w, t in [("a", "a1"), ("a", "a2"), ("b", "b1"), ("c", "c1"), ("a", "a3")]:
            focus(history, w, t)
        history.reconcile(snapshot("a", "a3", [("a", "a1"), ("a", "a3"), ("b", "b1")]))
        self.assertEqual(history.target("last-tab", "a"), "a1")
        self.assertEqual(history.target("last-workspace", "a"), "b")

    def test_moved_tab_cannot_be_a_target_in_old_workspace(self):
        history = History()
        focus(history, "a", "a1")
        focus(history, "a", "a2")
        history.reconcile(snapshot("a", "a2", [("a", "a2"), ("b", "a1")]))
        self.assertIsNone(history.target("last-tab", "a"))
        self.assertIsNone(history.target("last-tab", "b"))


class MarkerTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.endpoint = Path(self.directory.name) / "session.sock"
        self.markers = Markers("/run/herdr.sock", self.endpoint)

    def status(self):
        return json.loads(self.endpoint.with_suffix(".json").read_text())

    def display(self, history, state, restore=False):
        updates = self.markers.prepare(history, state, restore)
        labels = {
            (kind, item[kind + "_id"]): item["label"]
            for kind in ("tab", "workspace") for item in state[kind + "s"]
        }
        for kind, target, label in updates:
            labels[kind, target] = label
        return labels

    def test_tab_marker_slot_keeps_width_on_back_and_forth(self):
        history = History()
        focus(history, "a", "a1")
        focus(history, "a", "a2")
        tabs = [("a", "a1"), ("a", "a2")]
        before = snapshot("a", "a2", tabs, {"a1": "1: fish", "a2": "2: nvim"})
        first = self.display(history, before)
        self.assertEqual(first["tab", "a1"], "1: fish *")
        self.assertEqual(first["tab", "a2"], "2: nvim \u2800")
        observed = snapshot("a", "a2", tabs, {
            t: first["tab", t] for _, t in tabs
        })
        self.assertEqual(self.markers.prepare(history, observed), [])
        focus(history, "a", "a1")
        observed["focused_tab_id"] = "a1"
        second = self.display(history, observed)
        self.assertEqual(second["tab", "a1"], "1: fish \u2800")
        self.assertEqual(second["tab", "a2"], "2: nvim *")
        for _, tab in tabs:
            self.assertEqual(len(first["tab", tab]), len(second["tab", tab]))

    def test_each_workspace_has_its_own_marked_tab(self):
        history = History()
        for w, t in [("a", "a1"), ("a", "a2"), ("b", "b1"), ("b", "b2")]:
            focus(history, w, t)
        state = snapshot("b", "b2", [
            ("a", "a1"), ("a", "a2"), ("b", "b1"), ("b", "b2"),
        ])
        labels = self.display(history, state)
        self.assertEqual(labels["tab", "a1"], "a1 *")
        self.assertEqual(labels["tab", "b1"], "b1 *")
        self.assertEqual(labels["tab", "a2"], "a2" + TAB_PADDING)
        self.assertEqual(labels["tab", "b2"], "b2" + TAB_PADDING)
        self.assertEqual(labels["workspace", "a"], "a *")
        self.assertEqual(labels["workspace", "b"], "b")

    def test_literal_manual_marker_characters_remain_part_of_base(self):
        for base in ("Manual *", "Manual ·", "Manual \u2800"):
            with self.subTest(base=base):
                history = History()
                focus(history, "a", "a1")
                focus(history, "a", "a2")
                tabs = [("a", "a1"), ("a", "a2")]
                first = snapshot("a", "a2", tabs, {"a1": base})
                marked = self.display(history, first)["tab", "a1"]
                self.assertEqual(marked, base + MARKER)
                focus(history, "a", "a1")
                second = snapshot("a", "a1", tabs, {"a1": marked})
                self.assertEqual(self.display(history, second)["tab", "a1"], base + TAB_PADDING)

    def test_new_program_or_manual_name_replaces_old_owned_base(self):
        self.markers.labels["tabs"] = {"a1": {"1: fish *": "1: fish"}}
        history = History()
        focus(history, "a", "a1")
        focus(history, "a", "a2")
        for base in ("1: nvim", "My editor *"):
            state = snapshot("a", "a2", [("a", "a1"), ("a", "a2")], {"a1": base})
            self.assertEqual(self.display(history, state)["tab", "a1"], base + MARKER)

    def test_ownership_does_not_strip_identical_text_from_another_id(self):
        self.markers.labels["tabs"] = {"a1": {"Same *": "Same"}}
        state = snapshot("a", "a2", [("a", "a1"), ("a", "a2")], {
            "a1": "Same *", "a2": "Same *",
        })
        labels = self.display(History(), state)
        self.assertEqual(labels["tab", "a1"], "Same" + TAB_PADDING)
        self.assertEqual(labels["tab", "a2"], "Same *" + TAB_PADDING)

    def test_owned_legacy_dots_migrate_without_removing_manual_dots(self):
        self.endpoint.with_suffix(".json").write_text(json.dumps({
            "socket": "/run/herdr.sock",
            "labels": {
                "tabs": {"a1": {"1: fish ·": "1: fish"}},
                "workspaces": {"b": {"Work ·": "Work"}},
            },
        }))
        recovered = Markers("/run/herdr.sock", self.endpoint)
        state = snapshot("a", "a2", [("a", "a1"), ("a", "a2"), ("b", "b1")], {
            "a1": "1: fish ·", "a2": "2: Manual ·",
        }, {"b": "Work ·"})
        updates = recovered.prepare(History(), state)
        self.assertIn(("tab", "a1", "1: fish" + TAB_PADDING), updates)
        self.assertIn(("tab", "a2", "2: Manual ·" + TAB_PADDING), updates)
        self.assertIn(("workspace", "b", "Work"), updates)

    def test_restart_recovers_star_and_padding_without_restoring_visits(self):
        history = History()
        focus(history, "a", "a1")
        focus(history, "a", "a2")
        tabs = [("a", "a1"), ("a", "a2")]
        self.markers.prepare(history, snapshot("a", "a2", tabs))
        recovered = Markers("/run/herdr.sock", self.endpoint)
        state = snapshot("a", "a2", tabs, {
            "a1": "a1 *", "a2": "a2" + TAB_PADDING,
        })
        fresh = History()
        updates = recovered.prepare(fresh, state)
        self.assertEqual(updates, [("tab", "a1", "a1" + TAB_PADDING)])
        self.assertIsNone(fresh.target("last-tab", "a"))

    def test_other_server_cannot_claim_a_literal_star(self):
        self.endpoint.with_suffix(".json").write_text(json.dumps({
            "socket": "/run/other.sock",
            "labels": {"tabs": {"a1": {"Literal *": "Literal"}}},
        }))
        recovered = Markers("/run/herdr.sock", self.endpoint)
        state = snapshot("a", "a1", [("a", "a1")], {"a1": "Literal *"})
        self.assertEqual(recovered.prepare(History(), state), [
            ("tab", "a1", "Literal *" + TAB_PADDING),
        ])

    def test_moved_tab_loses_marker_but_keeps_reserved_slot(self):
        history = History()
        focus(history, "a", "a1")
        focus(history, "a", "a2")
        self.markers.labels["tabs"] = {"a1": {"Moved *": "Moved"}}
        state = snapshot("a", "a2", [("a", "a2"), ("b", "a1")], {
            "a1": "Moved *", "a2": "a2" + TAB_PADDING,
        })
        self.assertEqual(self.display(history, state)["tab", "a1"], "Moved" + TAB_PADDING)
        self.assertIsNone(history.target("last-tab", "a"))
        self.assertIsNone(history.target("last-tab", "b"))

    def test_historical_ownership_is_retained_only_while_id_is_live(self):
        self.markers.labels["tabs"] = {"a1": {"Old *": "Old"}}
        state = snapshot("a", "a2", [("a", "a1"), ("a", "a2")], {"a1": "New"})
        self.markers.prepare(History(), state)
        self.markers.settle(History(), state)
        self.assertEqual(self.status()["labels"]["tabs"]["a1"]["Old *"], "Old")
        closed = snapshot("a", "a2", [("a", "a2")])
        self.markers.prepare(History(), closed)
        self.assertNotIn("a1", self.status()["labels"]["tabs"])
        reused = snapshot("a", "a2", [("a", "a2"), ("b", "a1")], {"a1": "Old *"})
        self.assertEqual(self.display(History(), reused)["tab", "a1"], "Old *" + TAB_PADDING)

    def test_disable_removes_owned_star_and_padding_but_not_literal_star(self):
        self.markers.labels = {
            "tabs": {"a1": {"fish *": "fish"}, "a2": {"nvim" + TAB_PADDING: "nvim"}},
            "workspaces": {"b": {"Work *": "Work"}},
        }
        state = snapshot("a", "a2", [("a", "a1"), ("a", "a2"), ("b", "b1")], {
            "a1": "fish *", "a2": "nvim" + TAB_PADDING, "b1": "Literal *",
        }, {"b": "Work *"})
        labels = self.display(History(), state, restore=True)
        self.assertEqual(labels["tab", "a1"], "fish")
        self.assertEqual(labels["tab", "a2"], "nvim")
        self.assertEqual(labels["tab", "b1"], "Literal *")
        self.assertEqual(labels["workspace", "b"], "Work")
        self.assertEqual(self.status()["previous_tabs"], [])

    def test_stale_plan_does_not_overwrite_a_new_manual_name(self):
        history = History()
        focus(history, "a", "a1")
        focus(history, "a", "a2")
        tabs = [("a", "a1"), ("a", "a2")]
        self.markers.labels["tabs"]["a2"] = {"a2" + TAB_PADDING: "a2"}
        before = snapshot("a", "a2", tabs, {"a1": "Old", "a2": "a2" + TAB_PADDING})
        observed = snapshot("a", "a2", tabs, {"a1": "New *", "a2": "a2" + TAB_PADDING})
        server_label = "New *"

        def request(server, method, params=None):
            nonlocal server_label
            if method == "tab.get":
                return {"tab": {"label": server_label}}
            if method == "tab.rename":
                server_label = params["label"]
                return {}
            return {"snapshot": observed}

        with patch("history.rpc", side_effect=request):
            self.markers.refresh(history, before)
        self.assertEqual(server_label, "New *")
        self.assertEqual(self.display(history, observed)["tab", "a1"], "New * *")

    def test_disconnection_preserves_prepublication_for_restart(self):
        history = History()
        focus(history, "a", "a1")
        focus(history, "a", "a2")
        tabs = [("a", "a1"), ("a", "a2")]
        self.markers.labels["tabs"]["a2"] = {"a2" + TAB_PADDING: "a2"}
        state = snapshot("a", "a2", tabs, {"a2": "a2" + TAB_PADDING})
        with patch("history.rpc", side_effect=ConnectionError("disconnected")):
            with self.assertRaises(ConnectionError):
                self.markers.refresh(history, state)
        recovered = Markers("/run/herdr.sock", self.endpoint)
        observed = snapshot("a", "a2", tabs, {
            "a1": "a1 *", "a2": "a2" + TAB_PADDING,
        })
        self.assertEqual(recovered.prepare(History(), observed), [
            ("tab", "a1", "a1" + TAB_PADDING),
        ])

    def test_target_removed_before_get_is_pruned_without_losing_live_tab(self):
        history = History()
        focus(history, "a", "a1")
        focus(history, "a", "a2")
        self.markers.labels["tabs"]["a2"] = {"a2" + TAB_PADDING: "a2"}
        before = snapshot("a", "a2", [("a", "a1"), ("a", "a2")], {
            "a2": "a2" + TAB_PADDING,
        })
        closed = snapshot("a", "a2", [("a", "a2")], {"a2": "a2" + TAB_PADDING})

        def request(server, method, params=None):
            if method == "tab.get":
                raise RuntimeError("tab removed")
            return {"snapshot": closed}

        with patch("history.rpc", side_effect=request):
            result = self.markers.refresh(history, before)
        self.assertEqual(result["tabs"], closed["tabs"])
        self.assertIsNone(history.target("last-tab", "a"))
        self.assertNotIn("a1", self.status()["labels"]["tabs"])



class EventsTests(unittest.TestCase):
    def setUp(self):
        sender, receiver = socket.socketpair()
        self.addCleanup(sender.close)
        self.events = Events.__new__(Events)
        self.events.connection = receiver
        self.events.stream = receiver.makefile("rb", buffering=0)
        self.events.pending = b""
        self.addCleanup(self.events.close)
        self.sender = sender

    def test_focus_and_lifecycle_batch_is_dirty_but_does_not_invent_focus(self):
        history = History()
        for message in (
            {"event": "workspace_focused", "data": {"workspace_id": "a"}},
            {"event": "tab_focused", "data": {"workspace_id": "a", "tab_id": "a1"}},
            {"event": "tab_focused", "data": {"workspace_id": "a", "tab_id": "a2"}},
            {"event": "tab_renamed", "data": {"tab_id": "a1"}},
            {"event": "pane_exited", "data": {"pane_id": "p1"}},
            {"event": "tab_moved", "data": {"tab_id": "a1", "workspace_id": "b"}},
            {"event": "tab_closed", "data": {"tab_id": "a1"}},
            {"event": "workspace_closed", "data": {"workspace_id": "b"}},
        ):
            self.sender.sendall((json.dumps(message) + "\n").encode())
        self.assertTrue(self.events.drain(history))
        self.assertEqual(history.target("last-tab", "a"), "a1")
        self.assertIsNone(history.target("last-workspace", "a"))
        self.assertFalse(self.events.drain(history))
        history.reconcile(snapshot("a", "a2", [("a", "a2")]))
        self.assertIsNone(history.target("last-tab", "a"))

    def test_partial_event_is_dirty_only_when_complete(self):
        history = History()
        self.sender.sendall(b'{"event":"pane_exited","data":')
        self.assertFalse(self.events.drain(history))
        self.sender.sendall(b'{"pane_id":"p1"}}\n')
        self.assertTrue(self.events.drain(history))
        self.assertFalse(self.events.drain(history))


if __name__ == "__main__":
    unittest.main()
