#!/usr/bin/env python3
"""One-key Spotify menu for the Herdr popup."""

from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import sys
import termios
import tty


ACTIONS = {
    b"n": "next",
    b"p": "previous",
    b"+": "volume-up",
    b"-": "volume-down",
    b" ": "toggle",
}
CLOSE_KEYS = (b"\x1b", b"\x03", b"")


@contextmanager
def raw_terminal(fd):
    original = termios.tcgetattr(fd)
    try:
        # TCSAFLUSH would discard keys already queued while the popup starts.
        tty.setraw(fd, when=termios.TCSANOW)
        yield
    finally:
        termios.tcsetattr(fd, termios.TCSANOW, original)


def choose_action(fd):
    with raw_terminal(fd):
        sys.stdout.write(
            "\x1b[2J\x1b[HSpotify\r\n\r\n"
            "  s      Spotatui\r\n"
            "  n      Next / Nächster Titel\r\n"
            "  p      Previous / Vorheriger Titel\r\n"
            "  + / -  Volume + / - 5%\r\n"
            "  Space  Pause / Resume\r\n"
            "  Esc    Close / Schließen (Ctrl+c)\r\n"
        )
        sys.stdout.flush()
        while True:
            # Read only the chosen key: leave any subsequent input queued.
            key = os.read(fd, 1)
            if key in CLOSE_KEYS or key == b"s" or key in ACTIONS:
                return key


def show_error(fd, message):
    with raw_terminal(fd):
        sys.stdout.write(f"\r\n{message}\r\nEsc / Ctrl+c: Schließen\r\n")
        sys.stdout.flush()
        while os.read(fd, 1) not in CLOSE_KEYS:
            pass


def main():
    fd = sys.stdin.fileno()
    key = choose_action(fd)
    if key in CLOSE_KEYS:
        return 0

    # Restore the terminal before starting either the UI or a detached control.
    if key == b"s":
        try:
            os.execvp("spotatui", ["spotatui"])
        except OSError:
            show_error(fd, "Spotatui konnte nicht gestartet werden.")
            return 1

    try:
        # A separate session survives Herdr tearing down the popup's terminal.
        subprocess.Popen(
            [
                sys.executable,
                "-B",
                str(Path(__file__).with_name("spotify_control.py")),
                ACTIONS[key],
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError:
        show_error(fd, "Spotify-Steuerung konnte nicht gestartet werden.")
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
    except (OSError, termios.error):
        print("Spotify-Menü benötigt ein verfügbares Terminal.", file=sys.stderr)
        sys.exit(1)
