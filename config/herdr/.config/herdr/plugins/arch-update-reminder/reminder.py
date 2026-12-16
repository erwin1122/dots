#!/usr/bin/env python3
"""Informational native Herdr popup; never checks repositories or runs updates."""

import contextlib
from datetime import date, datetime
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import termios
import time
import tty


PLUGIN_ID = "arch-update-reminder"
PACMAN_LOG = Path("/var/log/pacman.log")
MAX_LOG_BYTES = 2 * 1024 * 1024
STALE_DAYS = 7
LOG_LINE = re.compile(r"^\[([^]]+)\] \[(PACMAN|ALPM)\] (.*)$")


def is_arch():
    if sys.platform != "linux" or any(
        name in os.environ for name in ("WSL_INTEROP", "WSL_DISTRO_NAME")
    ):
        return False
    try:
        if "microsoft" in Path("/proc/sys/kernel/osrelease").read_text().lower():
            return False
        release = Path("/etc/os-release").read_text()
    except OSError:
        return False
    return any(line.strip() in ('ID=arch', 'ID="arch"', "ID='arch'") for line in release.splitlines())


def attach_target(arguments):
    """Return API global arguments only for documented local TUI entrypoints."""
    if not arguments or arguments == ["--handoff"]:
        return []
    if len(arguments) == 1 and arguments[0].startswith("--session="):
        name = arguments[0].removeprefix("--session=")
    elif len(arguments) == 2 and arguments[0] == "--session":
        name = arguments[1]
    elif len(arguments) == 2 and "--handoff" in arguments:
        option = arguments[1] if arguments[0] == "--handoff" else arguments[0]
        if not option.startswith("--session="):
            return None
        name = option.removeprefix("--session=")
    elif len(arguments) == 3 and arguments[:2] == ["session", "attach"]:
        name = arguments[2]
        if name == "help":
            return None
    elif len(arguments) == 3 and arguments[0] == "--session" and arguments[2] == "--handoff":
        name = arguments[1]
    elif len(arguments) == 3 and arguments[:2] == ["--handoff", "--session"]:
        name = arguments[2]
    else:
        return None
    return ["--session", name] if name and not name.startswith("-") else None


def last_full_upgrade(path=PACMAN_LOG):
    """Read at most the tail of the log, retaining only completed full upgrades.

    Pacman's full-upgrade marker must be followed by an ALPM transaction start
    and completion within the same invocation. A later single-package command
    cannot complete an earlier interrupted full upgrade. Missing/rotated history
    is unknown, not an assertion that the machine has never been updated.
    """
    try:
        with path.open("rb") as stream:
            stream.seek(0, os.SEEK_END)
            start = max(0, stream.tell() - MAX_LOG_BYTES)
            stream.seek(start)
            if start:
                stream.readline()  # The bounded tail may begin inside a line.
            lines = stream.read().decode("utf-8", errors="replace").splitlines()
    except OSError:
        return None
    full_upgrade = False
    transaction = False
    completed = None
    for line in lines:
        match = LOG_LINE.match(line)
        if not match:
            continue
        timestamp, source, message = match.groups()
        if source == "PACMAN":
            if message.startswith("Running "):
                full_upgrade = transaction = False
            elif message == "starting full system upgrade":
                full_upgrade = True
                transaction = False
        elif message == "transaction started":
            transaction = full_upgrade
        elif message == "transaction completed":
            if transaction:
                try:
                    completed = datetime.fromisoformat(timestamp).date()
                except ValueError:
                    pass
            full_upgrade = transaction = False
        elif "interrupted" in message or "failed" in message:
            full_upgrade = transaction = False
    return completed


def state_directory():
    root = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    return root / "herdr" / "plugins" / PLUGIN_ID


@contextlib.contextmanager
def daily_lock(directory, name="daily.lock"):
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (directory / name).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def already_shown(directory, today):
    try:
        return (directory / "last-shown").read_text().strip() == today.isoformat()
    except FileNotFoundError:
        return False


def stale(last_upgrade, today):
    return last_upgrade is None or (today - last_upgrade).days >= STALE_DAYS


def wait_for_server(binary, target):
    # A new TUI may still be starting its server. Poll only read-only readiness,
    # for a bounded period; never retry a modal refusal or a failed popup launch.
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        result = subprocess.run(
            [binary, *target, "status", "server", "--json"],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=2,
        )
        if result.returncode == 0 and json.loads(result.stdout).get("running"):
            return True
        time.sleep(0.25)
    return False


def open_popup(binary, target, directory, last_upgrade):
    if not wait_for_server(binary, target):
        return False
    # The manifest selects the real session-modal popup, not an overlay pane.
    # API acknowledgement means launched, not necessarily rendered: only the
    # popup process records the day, after rendering and receiving a close key.
    result = subprocess.run(
        [binary, *target, "plugin", "pane", "open", "--plugin", PLUGIN_ID,
         "--entrypoint", "reminder",
         "--env", f"ARCH_UPDATE_REMINDER_STATE_DIR={directory}",
         "--env", "ARCH_UPDATE_REMINDER_AUTOMATIC=1",
         "--env", f"ARCH_UPDATE_REMINDER_LAST_UPGRADE={last_upgrade or 'unknown'}"],
        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=6,
    )
    if result.returncode:
        return False
    return json.loads(result.stdout).get("result", {}).get("type") == "ok"


def remind(binary, target, directory, today=None, history=PACMAN_LOG):
    today = today or date.today()
    try:
        with daily_lock(directory, name="launch.lock"):
            # A displayed reminder holds daily.lock until dismissal. Release
            # our policy-check lock before launch so its child can acquire it.
            with daily_lock(directory):
                if already_shown(directory, today):
                    return False
                last_upgrade = last_full_upgrade(history)
                if not stale(last_upgrade, today):
                    return False
            return open_popup(binary, target, directory, last_upgrade)
    except BlockingIOError:
        # Another startup or the popup is handling today's reminder.
        return False


def launch(binary, arguments):
    target = attach_target(arguments)
    if target is None or not is_arch():
        return
    remind(binary, target, state_directory())


def popup():
    if not is_arch() or not sys.stdin.isatty() or not sys.stdout.isatty():
        return
    if os.environ.get("ARCH_UPDATE_REMINDER_AUTOMATIC") != "1":
        render_popup()
        return
    directory = Path(os.environ["ARCH_UPDATE_REMINDER_STATE_DIR"])
    try:
        # Keep one visible reminder across sessions, even before a close key
        # records the day. The OS releases this lock if the popup is terminated.
        with daily_lock(directory):
            if not already_shown(directory, date.today()):
                render_popup(directory)
    except BlockingIOError:
        pass


def render_popup(directory=None):
    previous = termios.tcgetattr(sys.stdin.fileno())
    try:
        tty.setraw(sys.stdin.fileno())
        last_upgrade = os.environ.get("ARCH_UPDATE_REMINDER_LAST_UPGRADE")
        if not last_upgrade:
            last_upgrade = str(last_full_upgrade() or "unknown")
        # Environment values are dates generated by launch, never terminal text.
        if last_upgrade != "unknown":
            last_upgrade = date.fromisoformat(last_upgrade).isoformat()
        aur = " Optional AUR: yay -Sua\r\n" if shutil.which("yay") else "\r\n"
        sys.stdout.write(
            "\x1b[2J\x1b[H\x1b[1;36m Arch update reminder\x1b[0m\r\n\r\n"
            f" Last completed full upgrade: {last_upgrade}\r\n\r\n"
            " \x1b[1;32msudo pacman -Syu\x1b[0m\r\n" + aur +
            "\r\n Press any key to close. Nothing runs automatically.\r\n"
        )
        sys.stdout.flush()
        dismissed = sys.stdin.buffer.read(1)
        if dismissed and directory is not None:
            # A dismissal confirms that the rendered popup reached a client;
            # merely launching into a detached server must not stamp the day.
            temporary = directory / "last-shown.tmp"
            temporary.write_text(date.today().isoformat() + "\n")
            temporary.replace(directory / "last-shown")
    finally:
        termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, previous)


def main():
    if sys.argv[1:] == ["popup"]:
        popup()
    elif len(sys.argv) >= 3 and sys.argv[1] == "launch":
        launch(sys.argv[2], sys.argv[3:])
    else:
        raise SystemExit("usage: reminder.py popup | launch HERDR [HERDR_ARGUMENT ...]")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        # Reminder failures never interfere with launching or attaching Herdr.
        print(f"{PLUGIN_ID}: {error}", file=sys.stderr)
        sys.exit(1)
