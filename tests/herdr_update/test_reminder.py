"""No Herdr session, package manager, network, or real terminal is used here."""

from datetime import date
import importlib.util
import io
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "config/herdr/.config/herdr/plugins/arch-update-reminder/reminder.py"
FUNCTION = ROOT / "config/fish/.config/fish/functions/herdr.fish"
SPEC = importlib.util.spec_from_file_location("arch_update_reminder", PLUGIN)
reminder = importlib.util.module_from_spec(SPEC)
# Read/compile directly: do not create bytecode in managed configuration.
exec(compile(PLUGIN.read_bytes(), str(PLUGIN), "exec"), reminder.__dict__)


def upgrade(day, completed=True):
    lines = [
        f"[{day}T08:00:00+0000] [PACMAN] Running 'pacman -Syu'",
        f"[{day}T08:00:01+0000] [PACMAN] starting full system upgrade",
        f"[{day}T08:00:02+0000] [ALPM] transaction started",
        f"[{day}T08:00:03+0000] [ALPM] upgraded linux (1 -> 2)",
    ]
    if completed:
        lines.append(f"[{day}T08:00:04+0000] [ALPM] transaction completed")
    return "\n".join(lines) + "\n"


class FakeTerminal(io.StringIO):
    def __init__(self):
        super().__init__()
        self.buffer = io.BytesIO(b"\x1b")

    def isatty(self):
        return True

    def fileno(self):
        return 101


class ReminderTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.history = self.root / "pacman.log"
        self.state = self.root / "state"
        self.today = date(2026, 12, 15)

    def parse(self, text):
        self.history.write_text(text)
        return reminder.last_full_upgrade(self.history)

    def remind(self):
        return reminder.remind("/unused/herdr", [], self.state, self.today, self.history)

    def show(self, output=None, input_data=b"\x1b"):
        output = output or FakeTerminal()
        terminal_input = FakeTerminal()
        terminal_input.buffer = io.BytesIO(input_data)
        environment = {
            "ARCH_UPDATE_REMINDER_AUTOMATIC": "1",
            "ARCH_UPDATE_REMINDER_STATE_DIR": str(self.state),
            "ARCH_UPDATE_REMINDER_LAST_UPGRADE": "unknown",
        }
        with (
            mock.patch.dict(os.environ, environment, clear=True),
            mock.patch.object(reminder, "is_arch", return_value=True),
            mock.patch.object(reminder.sys, "stdin", terminal_input),
            mock.patch.object(reminder.sys, "stdout", output),
            mock.patch.object(reminder.termios, "tcgetattr", return_value=[]),
            mock.patch.object(reminder.termios, "tcsetattr"),
            mock.patch.object(reminder.tty, "setraw"),
            mock.patch.object(reminder.shutil, "which", return_value=None),
        ):
            reminder.popup()
        return output.getvalue()

    def test_completed_full_upgrade_date(self):
        self.assertEqual(self.parse(upgrade("2026-12-01")), date(2026, 12, 1))

    def test_single_package_transaction_is_not_a_full_upgrade(self):
        text = upgrade("2026-12-01") + (
            "[2026-12-14T08:00:00+0000] [PACMAN] Running 'pacman -S kitty'\n"
            "[2026-12-14T08:00:01+0000] [ALPM] transaction started\n"
            "[2026-12-14T08:00:02+0000] [ALPM] upgraded kitty (1 -> 2)\n"
            "[2026-12-14T08:00:03+0000] [ALPM] transaction completed\n"
        )
        self.assertEqual(self.parse(text), date(2026, 12, 1))

    def test_interrupted_upgrade_does_not_replace_last_success(self):
        self.assertEqual(
            self.parse(upgrade("2026-12-01") + upgrade("2026-12-14", completed=False)),
            date(2026, 12, 1),
        )

    def test_later_install_cannot_complete_interrupted_upgrade(self):
        text = upgrade("2026-12-14", completed=False) + (
            "[2026-12-15T08:00:00+0000] [PACMAN] Running 'pacman -S kitty'\n"
            "[2026-12-15T08:00:01+0000] [ALPM] transaction started\n"
            "[2026-12-15T08:00:03+0000] [ALPM] transaction completed\n"
        )
        self.assertIsNone(self.parse(text))

    def test_transaction_start_and_completion_are_both_required(self):
        for suffix in (
            "", "[2026-12-14T08:00:03+0000] [ALPM] transaction completed\n",
            "[2026-12-14T08:00:02+0000] [ALPM] transaction started\n"
            "[2026-12-14T08:00:03+0000] [ALPM] transaction interrupted\n"
            "[2026-12-14T08:00:04+0000] [ALPM] transaction completed\n",
        ):
            with self.subTest(suffix=suffix):
                self.assertIsNone(self.parse(
                    "[2026-12-14T08:00:01+0000] [PACMAN] starting full system upgrade\n" + suffix
                ))

    def test_missing_empty_and_unrecognizable_history_are_unknown(self):
        self.assertIsNone(reminder.last_full_upgrade(self.history))
        for text in ("", "old unrecognized log\n", upgrade("bad-date")):
            with self.subTest(text=text):
                self.assertIsNone(self.parse(text))

    def test_bounded_tail_keeps_latest_completed_upgrade(self):
        with mock.patch.object(reminder, "MAX_LOG_BYTES", 512):
            text = "unrelated old history\n" * 1000 + upgrade("2026-12-14")
            self.assertEqual(self.parse(text), date(2026, 12, 14))

    def test_unknown_or_stale_history_opens_but_launch_does_not_stamp(self):
        for history in (None, "2026-12-01", "2026-12-08"):
            with self.subTest(history=history), mock.patch.object(reminder, "open_popup", return_value=True) as launch:
                self.history.write_text(upgrade(history) if history else "")
                self.assertTrue(self.remind())
                launch.assert_called_once()
                self.assertFalse((self.state / "last-shown").exists())

    def test_recent_completed_upgrade_skips_popup(self):
        self.history.write_text(upgrade("2026-12-09"))
        with mock.patch.object(reminder, "open_popup") as launch:
            self.assertFalse(self.remind())
            launch.assert_not_called()

    def test_failed_or_busy_open_does_not_mark_day(self):
        with mock.patch.object(reminder, "open_popup", return_value=False):
            self.assertFalse(self.remind())
        self.assertFalse((self.state / "last-shown").exists())

    def test_rendered_popup_records_day_and_accepts_escape(self):
        text = self.show()
        self.assertIn("sudo pacman -Syu", text)
        self.assertIn("Nothing runs automatically", text)
        self.assertTrue(reminder.already_shown(self.state, date.today()))

    def test_failed_screen_write_does_not_record_success(self):
        output = FakeTerminal()
        output.flush = mock.Mock(side_effect=OSError("closed output"))
        with self.assertRaises(OSError):
            self.show(output)
        self.assertFalse((self.state / "last-shown").exists())

    def test_second_popup_does_not_render_while_first_is_active(self):
        with reminder.daily_lock(self.state):
            self.assertEqual(self.show(), "")
        self.assertFalse((self.state / "last-shown").exists())

    def test_unseen_popup_eof_does_not_stamp(self):
        self.show(input_data=b"")
        self.assertFalse((self.state / "last-shown").exists())

    def test_once_per_calendar_day_with_retry_next_day(self):
        self.show()
        with mock.patch.object(reminder, "open_popup", return_value=True) as launch:
            self.assertFalse(reminder.remind("unused", [], self.state, date.today(), self.history))
            launch.assert_not_called()
            tomorrow = date.fromordinal(date.today().toordinal() + 1)
            self.assertTrue(reminder.remind("unused", [], self.state, tomorrow, self.history))
            launch.assert_called_once()

    def test_concurrent_startup_skips_instead_of_waiting(self):
        with reminder.daily_lock(self.state), mock.patch.object(reminder, "open_popup") as launch:
            self.assertFalse(self.remind())
            launch.assert_not_called()

    def test_help_api_subcommands_and_remote_modes_never_trigger(self):
        arguments = [
            ["--help"], ["--version"], ["api", "snapshot"], ["status"],
            ["plugin", "list"], ["server"], ["session", "list"],
            ["session", "attach", "--help"], ["session", "attach", "help"],
            ["--session", "--help"], ["--session="], ["--session=--help"],
            ["--session", "work", "status"], ["--remote", "host"],
            ["--machine", "host"], ["--session", "work", "--remote", "host"],
        ]
        for args in arguments:
            with self.subTest(args=args), mock.patch.object(reminder, "remind") as check:
                reminder.launch("unused", args)
                check.assert_not_called()

    def test_local_entrypoints_preserve_named_session_target(self):
        for args, target in (
            ([], []), (["--handoff"], []),
            (["--session=daily"], ["--session", "daily"]),
            (["--session=daily", "--handoff"], ["--session", "daily"]),
            (["--handoff", "--session=daily"], ["--session", "daily"]),
            (["--session", "daily work"], ["--session", "daily work"]),
            (["session", "attach", "daily"], ["--session", "daily"]),
            (["--session", "daily", "--handoff"], ["--session", "daily"]),
            (["--handoff", "--session", "daily"], ["--session", "daily"]),
        ):
            with self.subTest(args=args):
                self.assertEqual(reminder.attach_target(args), target)

    def test_other_os_and_wsl_skip(self):
        for platform, release, kernel, environment, expected in (
            ("linux", 'ID=arch\n', "7.0-arch", {}, True),
            ("linux", 'ID=debian\nID_LIKE=arch\n', "7.0", {}, False),
            ("darwin", 'ID=arch\n', "7.0", {}, False),
            ("linux", 'ID=arch\n', "microsoft-standard-WSL2", {}, False),
            ("linux", 'ID=arch\n', "7.0", {"WSL_INTEROP": "socket"}, False),
        ):
            with (
                self.subTest(platform=platform, release=release, kernel=kernel),
                mock.patch.object(reminder.sys, "platform", platform),
                mock.patch.dict(os.environ, environment, clear=True),
                mock.patch.object(Path, "read_text", autospec=True,
                                  side_effect=lambda path: release if str(path) == "/etc/os-release" else kernel),
            ):
                self.assertEqual(reminder.is_arch(), expected)
        with mock.patch.object(reminder, "is_arch", return_value=False), mock.patch.object(reminder, "remind") as check:
            reminder.launch("unused", [])
            check.assert_not_called()

    def test_popup_nonterminal_use_does_not_stamp(self):
        with (
            mock.patch.object(reminder, "is_arch", return_value=True),
            mock.patch.object(reminder.sys, "stdin", io.StringIO()),
            mock.patch.object(reminder, "daily_lock") as lock,
        ):
            reminder.popup()
            lock.assert_not_called()

    @unittest.skipUnless(shutil.which("fish"), "Fish is not installed")
    def test_fish_noninteractive_passthrough_preserves_arguments_and_status(self):
        binary = self.root / "herdr"
        arguments = self.root / "arguments"
        binary.write_text('#!/bin/sh\nprintf "%s\\n" "$@" > "$ARGUMENTS"\nexit 17\n')
        binary.chmod(0o755)
        environment = {**os.environ, "PATH": f"{self.root}:{os.environ['PATH']}", "ARGUMENTS": str(arguments)}
        result = subprocess.run(
            [shutil.which("fish"), "--no-config", "-c",
             'source "$argv[1]"; herdr --session "daily work"', str(FUNCTION)],
            env=environment, capture_output=True, text=True, timeout=3,
        )
        self.assertEqual(result.returncode, 17, result.stderr)
        self.assertEqual(arguments.read_text(), "--session\ndaily work\n")
        self.assertFalse(self.state.exists())


if __name__ == "__main__":
    unittest.main()
