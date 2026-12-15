"""Clipboard cancellation/data preservation and readiness-before-suspend safety."""

import runpy
import types
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest
from unittest.mock import patch


BIN = Path(__file__).resolve().parents[2] / "config/niri/.local/bin"


def load(name):
    return types.SimpleNamespace(**runpy.run_path(str(BIN / name)))


clipboard = load("dots-niri-clipboard")
menu = load("dots-niri-session-menu")
lock = load("dots-niri-lock")


class ClipboardTests(unittest.TestCase):
    def run_picker(self, selection, content=b"secret\x00binary\n\n", history=b"17\tfirst\n28\tsecond\n"):
        copied = []

        def run(command, **kwargs):
            if command[:2] == ["cliphist", "list"]:
                return subprocess.CompletedProcess(command, 0, stdout=history)
            if command[0] == "fuzzel":
                return subprocess.CompletedProcess(command, selection[0], stdout=selection[1])
            if command[:2] == ["cliphist", "decode"]:
                self.assertEqual(kwargs["input"], b"28\tsecond")
                return subprocess.CompletedProcess(command, 0, stdout=content)
            if command[0] == "wl-copy":
                copied.append(kwargs["input"])
                return subprocess.CompletedProcess(command, 0)
            self.fail(f"Unexpected clipboard side effect: {command}")

        with patch.dict(os.environ, XDG_CURRENT_DESKTOP="niri"), patch.object(clipboard.subprocess, "run", run):
            self.assertEqual(clipboard.main(), 0)
        return copied

    def test_selected_entry_preserves_binary_bytes_and_trailing_newlines(self):
        content = b"secret\x00binary\n\n"
        self.assertEqual(self.run_picker((0, b"1\n"), content), [content])

    def test_cancel_invalid_index_and_empty_history_leave_clipboard_unchanged(self):
        for selection in [(1, b""), (0, b"999\n"), (0, b"not an index")]:
            self.assertEqual(self.run_picker(selection), [])
        self.assertEqual(self.run_picker((0, b"0\n"), history=b""), [])


class SessionSafetyTests(unittest.TestCase):
    def run_menu(self, choices, lock_fails=False, action=None):
        choices = iter(choices)
        power_actions = []
        ready = False
        expected_prompts = ["Session > "] if action is None else []
        labels = {"lock": "Lock", "suspend": "Suspend", "logout": "Log out",
                  "reboot": "Reboot", "poweroff": "Power off"}

        def run(command, **kwargs):
            nonlocal ready
            if command[0] == "fuzzel":
                prompt = command[command.index("--prompt") + 1]
                if action is not None:
                    self.assertEqual(prompt, f"{labels[action]}? > ")
                    self.assertEqual(kwargs["input"],
                                     f"Cancel\nConfirm {labels[action].lower()}\n")
                elif expected_prompts:
                    self.assertEqual(prompt, expected_prompts.pop())
                choice = next(choices)
                return subprocess.CompletedProcess(command, 0 if choice is not None else 1,
                                                   stdout="" if choice is None else f"{choice}\n")
            if command[0].endswith("/dots-niri-lock"):
                if lock_fails:
                    raise subprocess.CalledProcessError(1, command)
                ready = True
                power_actions.append("lock")
            elif command[0] == "systemctl":
                if command[1] == "suspend":
                    self.assertTrue(ready, "suspend must wait for successful lock readiness")
                power_actions.append(command[1])
            elif command[0] == "niri":
                power_actions.append("logout")
            else:
                self.fail(f"Unexpected session action: {command}")
            return subprocess.CompletedProcess(command, 0)

        with patch.dict(os.environ, XDG_CURRENT_DESKTOP="niri"), patch.object(menu.subprocess, "run", run):
            if lock_fails:
                with self.assertRaises(subprocess.CalledProcessError):
                    menu.main([] if action is None else [action])
            else:
                self.assertEqual(menu.main([] if action is None else [action]), 0)
        self.assertIsNone(next(choices, None), "all expected picker choices must be consumed")
        return power_actions

    def test_canceling_each_destructive_action_does_nothing(self):
        self.assertEqual(self.run_menu([None]), [])
        for action in (1, 2, 3, 4):
            self.assertEqual(self.run_menu([action, 0]), [])
            self.assertEqual(self.run_menu([action, None]), [])

    def test_suspend_requires_confirmation_and_ready_lock(self):
        self.assertEqual(self.run_menu([1, 1]), ["lock", "suspend"])
        self.assertEqual(self.run_menu([1, 1], lock_fails=True), [])

    def test_menu_lock_still_needs_no_confirmation(self):
        self.assertEqual(self.run_menu([0]), ["lock"])

    def test_direct_actions_confirm_without_showing_session_menu(self):
        for action in ("lock", "suspend", "logout", "reboot", "poweroff"):
            with self.subTest(action=action):
                expected = ["lock", "suspend"] if action == "suspend" else [action]
                self.assertEqual(self.run_menu([1], action=action), expected)

    def test_canceling_direct_actions_does_nothing(self):
        for action in ("lock", "suspend", "logout", "reboot", "poweroff"):
            for choice in (0, None):
                with self.subTest(action=action, choice=choice):
                    self.assertEqual(self.run_menu([choice], action=action), [])

    def test_direct_suspend_requires_ready_lock(self):
        self.assertEqual(self.run_menu([1], lock_fails=True, action="suspend"), [])

    def test_invalid_direct_action_does_not_open_picker_or_run_commands(self):
        with patch.object(menu.subprocess, "run") as run:
            with patch("sys.stderr"), self.assertRaises(SystemExit) as error:
                menu.main(["shutdown"])
        self.assertEqual(error.exception.code, 2)
        run.assert_not_called()


class LockReadinessTests(unittest.TestCase):
    def readiness(self, signal):
        with tempfile.TemporaryDirectory() as directory:
            address = str(Path(directory) / "notify.sock")
            with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as receiver:
                receiver.bind(address)
                receiver.settimeout(0.05)

                def launch(command, **kwargs):
                    if signal:
                        os.write(int(command[-1]), signal)
                    return subprocess.CompletedProcess(command, 0)

                class Locker:
                    def __init__(self, command, **kwargs):
                        launch(command, **kwargs)

                    def wait(self):
                        return 0

                with patch.dict(os.environ, NOTIFY_SOCKET=address), patch.object(lock.subprocess, "Popen", Locker):
                    result = lock.serve_lock()
                if signal == b"\n":
                    self.assertEqual(receiver.recv(128), b"READY=1")
                    self.assertEqual(result, 0)
                else:
                    with self.assertRaises(TimeoutError):
                        receiver.recv(128)
                    self.assertNotEqual(result, 0)

    def test_lock_is_ready_only_after_compositor_confirmation(self):
        self.readiness(b"\n")

    def test_locker_exit_or_invalid_ready_signal_never_claims_a_lock(self):
        self.readiness(b"")
        self.readiness(b"x")


if __name__ == "__main__":
    unittest.main()
