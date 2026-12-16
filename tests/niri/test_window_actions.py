"""Exercise user-visible window behavior against a small niri IPC layout model."""

import copy
import runpy
import types
import json
import os
from pathlib import Path
import socketserver
import subprocess
import tempfile
import threading
import unittest


SCRIPT = Path(__file__).resolve().parents[2] / "config/niri/.local/bin/dots-niri-window"
module = types.SimpleNamespace(**runpy.run_path(str(SCRIPT)))


class Compositor:
    """Model the native split/merge rules, not the helper's command sequence."""

    def __init__(self, columns=(), focused=None, gap=8, struts=0):
        self.columns = {1: [list(column) for column in columns], 2: [], 10: []}
        self.info = {wid: {"workspace_id": 1, "floating": False, "width": 1000,
                           "focus_timestamp": {"secs": wid, "nanos": 0}}
                     for column in columns for wid in column}
        self.focused = focused
        self.active = 1
        self.overview = False
        self.output_width = 1920
        self.gap = gap
        self.struts = struts
        self.after_action = None

    def locate(self, wid):
        ws = self.info[wid]["workspace_id"]
        for column_index, column in enumerate(self.columns[ws]):
            if wid in column:
                return ws, column_index, column.index(wid)
        return ws, None, None

    def detach(self, wid):
        ws, col, tile = self.locate(wid)
        if col is not None:
            self.columns[ws][col].pop(tile)
            if not self.columns[ws][col]:
                self.columns[ws].pop(col)

    def close(self, wid):
        self.detach(wid)
        del self.info[wid]
        if self.focused == wid:
            self.focused = None

    def windows(self):
        windows = []
        for wid, info in self.info.items():
            ws, col, tile = self.locate(wid)
            windows.append({
                "id": wid, "workspace_id": ws, "is_floating": info["floating"],
                "is_focused": wid == self.focused,
                "focus_timestamp": info["focus_timestamp"],
                "layout": {"pos_in_scrolling_layout": [col + 1, tile + 1] if col is not None else None,
                           "tile_size": [info["width"], 600],
                           "window_size": [info["width"], 600]},
            })
        return windows

    def request(self, name):
        if name == "OverviewState":
            return {"is_open": self.overview}
        if name == "Windows":
            return self.windows()
        if name == "FocusedWindow":
            return next((w for w in self.windows() if w["is_focused"]), None)
        if name == "FocusedOutput":
            return {"name": "winit", "logical": {"width": self.output_width}}
        if name == "Workspaces":
            return [{"id": wid, "name": name, "is_focused": wid == self.active}
                    for wid, name in [(1, "1"), (2, "2"), (10, "stash")]]
        raise AssertionError(name)

    def action(self, name, **args):
        wid = args.get("id", args.get("window_id", self.focused))
        if name in ("FocusWorkspaceDown", "FocusWorkspaceUp"):
            workspaces = list(self.columns)
            index = workspaces.index(self.active)
            index = min(index + 1, len(workspaces) - 1) if name.endswith("Down") else max(0, index - 1)
            self.active = workspaces[index]
            self.focused = next((w["id"] for w in self.windows() if w["workspace_id"] == self.active), None)
        elif name in ("FocusWindowDownOrTop", "FocusWindowUpOrBottom"):
            if self.focused is not None and not self.info[self.focused]["floating"]:
                ws, col, tile = self.locate(self.focused)
                column = self.columns[ws][col]
                self.focused = column[(tile + (1 if name == "FocusWindowDownOrTop" else -1)) % len(column)]
        elif name.startswith("ConsumeOrExpelWindow"):
            ws, col, tile = self.locate(wid)
            direction = -1 if name.endswith("Left") else 1
            columns = self.columns[ws]
            source = columns[col]
            if len(source) > 1:
                source.remove(wid)
                columns.insert(col if direction < 0 else col + 1, [wid])
            elif 0 <= col + direction < len(columns):
                columns[col + direction].append(wid)
                columns.pop(col)
        elif name == "SetWindowWidth":
            if "SetFixed" in args["change"]:
                self.info[wid]["width"] = args["change"]["SetFixed"]
            else:
                percent = args["change"]["SetProportion"]
                gap = 0 if self.info[wid]["floating"] else self.gap
                self.info[wid]["width"] = (self.output_width - self.struts - gap) * percent / 100 - gap
            ws, col, _ = self.locate(wid)
            if col is not None:
                for member in self.columns[ws][col]:
                    self.info[member]["width"] = self.info[wid]["width"]
        elif name == "MoveWindowToFloating":
            self.detach(wid)
            self.info[wid]["floating"] = True
        elif name == "MoveWindowToWorkspace":
            reference = args["reference"]
            ws = reference.get("Id") if "Id" in reference else {"stash": 10}[reference["Name"]]
            self.detach(wid)
            self.info[wid]["workspace_id"] = ws
            if not self.info[wid]["floating"]:
                self.columns[ws].append([wid])
            if self.focused == wid:
                self.focused = next((w["id"] for w in self.windows()
                                     if w["workspace_id"] == self.active and w["id"] != wid), None)
            if args["focus"]:
                self.active = ws
                self.focused = wid
        elif name in ("FocusColumnFirst", "FocusColumnLast"):
            self.focused = self.columns[self.active][0 if name == "FocusColumnFirst" else -1][0]
        elif name == "FocusWindow":
            self.focused = wid
            self.active = self.info[wid]["workspace_id"]
        elif name == "CenterWindow":
            self.info[wid]["x"] = (self.output_width - self.info[wid]["width"]) / 2
        else:
            raise AssertionError(name)
        if self.after_action is not None:
            callback, self.after_action = self.after_action, None
            callback()


class FirstWindowTests(unittest.TestCase):
    @staticmethod
    def opened(wid, workspace, floating=False):
        return {"WindowOpenedOrChanged": {"window": {
            "id": wid, "workspace_id": workspace, "is_floating": floating,
        }}}

    def test_only_first_open_on_each_empty_workspace_gets_full_width(self):
        events = [
            {"WindowsChanged": {"windows": []}},
            self.opened(1, 1), self.opened(2, 1), self.opened(3, 2),
            {"WindowClosed": {"id": 1}},
            self.opened(2, 1),  # A title change must not widen the remaining window.
            {"WindowClosed": {"id": 2}},
            self.opened(4, 1),
        ]
        self.assertEqual(list(module.first_windows(events)), [1, 3, 4])

    def test_snapshot_and_moves_only_update_occupancy(self):
        events = [
            {"WindowsChanged": {"windows": [{"id": 1, "workspace_id": 1}]}},
            self.opened(1, 1), self.opened(1, 2), self.opened(2, 2), self.opened(3, 1),
            self.opened(3, 1), self.opened(3, 1, floating=True), self.opened(3, 1),
        ]
        self.assertEqual(list(module.first_windows(events)), [3])

    def test_floating_windows_keep_their_size_but_count_as_occupants(self):
        events = [
            self.opened(1, 1, floating=True), self.opened(2, 1),
            self.opened(3, None), self.opened(4, 2),
        ]
        self.assertEqual(list(module.first_windows(events)), [4])


class WindowBehaviorTests(unittest.TestCase):
    def test_equalize_counts_columns_not_tabs_and_ignores_floating_and_other_workspaces(self):
        compositor = Compositor([[1, 2], [3], [4], [5], [6]], focused=4)
        compositor.action("MoveWindowToFloating", id=5)
        compositor.action("MoveWindowToWorkspace", window_id=6, reference={"Id": 2}, focus=False)
        module.WindowActions(compositor).equalize()
        for wid in (1, 2, 3, 4):
            self.assertAlmostEqual(compositor.info[wid]["width"], (1920 - 8) / 3 - 8)
        self.assertEqual(compositor.info[5]["width"], 1000)
        self.assertEqual(compositor.info[6]["width"], 1000)
        self.assertEqual(compositor.focused, 4)
        self.assertEqual(compositor.columns[1], [[1, 2], [3], [4]])

    def test_equalize_single_column_and_empty_workspace(self):
        compositor = Compositor([[1]], focused=1)
        actions = module.WindowActions(compositor)
        actions.equalize()
        self.assertEqual(compositor.info[1]["width"], 1904)
        compositor.active = 2
        actions.equalize()
        self.assertEqual(compositor.columns[2], [])
        self.assertEqual(compositor.info[1]["width"], 1904)

    def test_overview_navigation_changes_workspaces_and_keeps_overview_open(self):
        compositor = Compositor([[1, 2]], focused=2)
        compositor.overview = True
        actions = module.WindowActions(compositor)
        actions.navigate("down")
        self.assertEqual(compositor.active, 2)
        self.assertIsNone(compositor.focused)
        self.assertTrue(compositor.overview)
        actions.navigate("up")
        self.assertEqual(compositor.active, 1)
        self.assertEqual(compositor.focused, 1)
        self.assertTrue(compositor.overview)
        actions.navigate("up")
        self.assertEqual(compositor.active, 1)

    def test_navigation_outside_overview_cycles_tabs_in_both_directions(self):
        compositor = Compositor([[1, 2]], focused=1)
        actions = module.WindowActions(compositor)
        for direction, expected in (("down", 2), ("down", 1), ("up", 2), ("up", 1)):
            actions.navigate(direction)
            self.assertEqual(compositor.focused, expected)
            self.assertEqual(compositor.active, 1)
            self.assertFalse(compositor.overview)
        compositor.close(2)
        actions.navigate("down")
        self.assertEqual(compositor.focused, 1)

    def test_navigation_in_empty_overview_still_switches_workspace(self):
        compositor = Compositor()
        compositor.overview = True
        module.WindowActions(compositor).navigate("down")
        self.assertEqual(compositor.active, 2)
        self.assertTrue(compositor.overview)

    def test_consumes_from_both_sides_without_focus_changes_or_stealing_other_tiles(self):
        for side in ("left", "right"):
            for source_size in (1, 2, 3):
                for target_size in (1, 2):
                    with self.subTest(side=side, source_size=source_size, target_size=target_size):
                        source = list(range(10, 10 + source_size))
                        target = list(range(20, 20 + target_size))
                        cols = [source, target] if side == "left" else [target, source]
                        compositor = Compositor(cols, focused=target[-1])
                        module.WindowActions(compositor).consume(side)
                        destination = next(c for c in compositor.columns[1] if target[0] in c)
                        self.assertEqual(destination, target + [10])
                        if source_size > 1:
                            self.assertIn(source[1:], compositor.columns[1])
                        self.assertEqual(compositor.focused, target[-1])

    def test_consume_boundary_and_floating_focus_leave_layout_alone(self):
        for side in ("left", "right"):
            compositor = Compositor([[1]], focused=1)
            module.WindowActions(compositor).consume(side)
            self.assertEqual(compositor.columns[1], [[1]])
        compositor.action("MoveWindowToFloating", id=1)
        module.WindowActions(compositor).consume("left")
        self.assertTrue(compositor.info[1]["floating"])
        self.assertEqual(compositor.columns[1], [])

    def test_expels_focused_middle_tile_to_either_side(self):
        for side in ("left", "right"):
            compositor = Compositor([[1, 2, 3], [4]], focused=2)
            module.WindowActions(compositor).expel(side)
            expected = [[2], [1, 3], [4]] if side == "left" else [[1, 3], [2], [4]]
            self.assertEqual(compositor.columns[1], expected)
            self.assertEqual(compositor.focused, 2)

    def test_singleton_expel_never_merges_with_neighbor(self):
        for side in ("left", "right"):
            compositor = Compositor([[1], [2]], focused=1)
            module.WindowActions(compositor).expel(side)
            self.assertEqual(compositor.columns[1], [[1], [2]])

    def test_closed_target_between_split_and_merge_does_not_consume_wrong_column(self):
        compositor = Compositor([[1, 2], [3], [4]], focused=3)
        compositor.after_action = lambda: compositor.close(3)
        module.WindowActions(compositor).consume("left")
        self.assertEqual(compositor.columns[1], [[2], [1], [4]])

    def test_presets_increase_decrease_and_clamp_at_both_ends(self):
        for floating in (False, True):
            compositor = Compositor([[1]], focused=1)
            if floating:
                compositor.action("MoveWindowToFloating", id=1)
            gap = 0 if floating else 8
            widths = [(1920 - gap) * proportion - gap for proportion in (1 / 3, 0.5, 2 / 3, 1)]
            compositor.info[1]["width"] = widths[0]
            actions = module.WindowActions(compositor, sizing=(8, 0, (
                ("proportion", 1 / 3), ("proportion", 0.5), ("proportion", 2 / 3), ("proportion", 1))))
            actions.width("decrease")
            self.assertAlmostEqual(compositor.info[1]["width"], widths[0])
            for expected in widths[1:] + [widths[-1]]:
                actions.width("increase")
                self.assertAlmostEqual(compositor.info[1]["width"], expected)
            for expected in list(reversed(widths[:-1])) + [widths[0]]:
                actions.width("decrease")
                self.assertAlmostEqual(compositor.info[1]["width"], expected)

    def test_arbitrary_width_and_fractional_rounding_choose_next_preset(self):
        compositor = Compositor([[1]], focused=1)
        actions = module.WindowActions(compositor, sizing=(8, 0, (
            ("proportion", 1 / 3), ("proportion", 0.5), ("proportion", 2 / 3), ("proportion", 1))))
        compositor.info[1]["width"] = 800
        actions.width("increase")
        self.assertAlmostEqual(compositor.info[1]["width"], 948)
        compositor.info[1]["width"] = 948.5
        actions.width("decrease")
        self.assertAlmostEqual(compositor.info[1]["width"], (1912 / 3) - 8)

    def test_gui_sizing_changes_and_mixed_presets_keep_correct_clamps(self):
        def node(name, *args, children=()):
            return types.SimpleNamespace(name=name, args=args, children=children)
        nodes = [
            node("layout", children=[node("gaps", 8)]),
            node("output", "winit", children=[node("layout", children=[
                node("gaps", 20), node("struts", children=[node("right", 40)])])]),
            node("workspace", "1", children=[node("layout", children=[
                node("struts", children=[node("left", 80)]),
                node("preset-column-widths", children=[
                    node("proportion", 0.25), node("fixed", 1000), node("proportion", 1)])])]),
        ]
        sizing = module.sizing_from_nodes(nodes, "winit", "1")
        compositor = Compositor([[1]], focused=1, gap=20, struts=120)
        compositor.info[1]["width"] = 500
        actions = module.WindowActions(compositor, sizing=sizing)
        for expected in (1000, 1760, 1760):
            actions.width("increase")
            self.assertAlmostEqual(compositor.info[1]["width"], expected)
        for expected in (1000, 425, 425):
            actions.width("decrease")
            self.assertAlmostEqual(compositor.info[1]["width"], expected)

    def test_empty_focus_is_a_noop(self):
        compositor = Compositor()
        actions = module.WindowActions(compositor)
        for command, args in [("width", ["increase"]), ("consume", ["left"]),
                              ("expel", ["right"]), ("center", [])]:
            getattr(actions, command)(*args)
        self.assertEqual(compositor.columns, {1: [], 2: [], 10: []})

    def test_stash_lifo_restores_floating_on_current_workspace_and_rehides(self):
        compositor = Compositor([[1], [2]], focused=1)
        actions = module.WindowActions(compositor)
        stack = actions.scratchpad("stash", [])
        compositor.focused = 2
        stack = actions.scratchpad("stash", stack)
        self.assertEqual(compositor.active, 1)
        self.assertEqual(compositor.columns[10], [[1], [2]])
        compositor.active = 2
        stack = actions.scratchpad("toggle-stash", stack)
        self.assertEqual(compositor.focused, 2)
        self.assertEqual(compositor.info[2]["workspace_id"], 2)
        self.assertTrue(compositor.info[2]["floating"])
        self.assertGreater(compositor.info[2]["x"], 0)
        stack = actions.scratchpad("toggle-stash", stack)
        self.assertEqual(compositor.info[2]["workspace_id"], 10)
        self.assertEqual(compositor.active, 2)
        compositor.close(2)
        stack = actions.scratchpad("toggle-stash", stack)
        self.assertEqual(compositor.focused, 1)
        self.assertEqual(stack, [1])

    def test_orphaned_stash_is_recovered_and_closed_ids_are_removed(self):
        compositor = Compositor([[1], [2]], focused=1)
        compositor.action("MoveWindowToWorkspace", window_id=1, reference={"Name": "stash"}, focus=False)
        compositor.action("MoveWindowToWorkspace", window_id=2, reference={"Name": "stash"}, focus=False)
        compositor.info[2]["focus_timestamp"] = {"nanos": 0, "secs": 50}
        stack = module.WindowActions(compositor).scratchpad("toggle-stash", [999])
        self.assertEqual(stack, [1, 2])
        self.assertEqual(compositor.focused, 2)

    def test_stash_workspace_and_empty_stack_do_not_move_unrelated_windows(self):
        compositor = Compositor([[1]], focused=1)
        actions = module.WindowActions(compositor)
        self.assertEqual(actions.scratchpad("toggle-stash", []), [])
        self.assertEqual(compositor.columns[1], [[1]])
        compositor.active = 10
        self.assertEqual(actions.scratchpad("stash", []), [])
        self.assertEqual(compositor.columns[1], [[1]])


class CommandIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.model = Compositor([[1], [2]], focused=1)
        self.error = None
        owner = self

        class Handler(socketserver.StreamRequestHandler):
            def handle(self):
                for line in self.rfile:
                    request = json.loads(line)
                    if owner.error is not None:
                        reply = {"Err": owner.error}
                    elif isinstance(request, str):
                        reply = {"Ok": {request: owner.model.request(request)}}
                    else:
                        name, arguments = next(iter(request["Action"].items()))
                        owner.model.action(name, **arguments)
                        reply = {"Ok": "Handled"}
                    self.wfile.write(json.dumps(reply).encode() + b"\n")
                    self.wfile.flush()

        self.socket = self.root / "niri.sock"
        self.server = socketserver.UnixStreamServer(str(self.socket), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01})
        self.thread.start()
        self.addCleanup(self.stop_server)
        self.env = dict(os.environ, NIRI_SOCKET=str(self.socket), XDG_RUNTIME_DIR=str(self.root))

    def stop_server(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()

    def run_command(self, *args):
        return subprocess.run([str(SCRIPT), *args], env=self.env, text=True,
                              capture_output=True, timeout=3)

    def test_stash_survives_helper_processes_and_does_not_follow_workspace(self):
        self.assertEqual(self.run_command("stash").returncode, 0)
        self.assertEqual(self.model.active, 1)
        self.model.active = 2
        self.assertEqual(self.run_command("toggle-stash").returncode, 0)
        self.assertEqual(self.model.info[1]["workspace_id"], 2)
        self.assertEqual(self.model.focused, 1)
        state = next(self.root.glob("dots-niri-*/stash.json"))
        self.assertEqual(state.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.run_command("toggle-stash").returncode, 0)
        self.assertEqual(self.model.info[1]["workspace_id"], 10)

    def test_compositor_error_is_reported_without_mutating_layout(self):
        self.error = "window disappeared"
        before = copy.deepcopy(self.model.columns)
        result = self.run_command("consume", "right")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("window disappeared", result.stderr)
        self.assertEqual(self.model.columns, before)


if __name__ == "__main__":
    unittest.main()
