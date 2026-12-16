"""Verify popup exit, detached playback and sanitized background failures."""

import fcntl
import json
import os
from pathlib import Path
import pty
import select
import subprocess
import sys
import tempfile
import termios
import unittest


MENU = Path(__file__).with_name("spotify_menu.py")


class SpotifyMenuTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="spotify-menu-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.signals = {}
        for name in ("started", "release", "finished", "notification"):
            path = self.root / name
            os.mkfifo(path)
            descriptor = os.open(path, os.O_RDWR | os.O_NONBLOCK)
            self.signals[name] = descriptor
            self.addCleanup(os.close, descriptor)

        # An intentionally blocked playback device makes completion order observable.
        self.command("spotatui", '''
import os
from pathlib import Path
import sys
root = Path(os.environ["SPOTIFY_MENU_TEST"])
if os.environ.get("SPOTIFY_TEST_FAIL"):
    print("PRIVATE_OUTPUT", file=sys.stderr)
    sys.exit(1)
with (root / "started").open("w") as stream:
    stream.write("ready\\n")
with (root / "release").open("rb", buffering=0) as stream:
    stream.read(1)
if "--next" in sys.argv:
    (root / "played").write_text("next")
with (root / "finished").open("w") as stream:
    stream.write("done\\n")
''')
        self.command("herdr", '''
import json
import os
from pathlib import Path
import sys
with (Path(os.environ["SPOTIFY_MENU_TEST"]) / "notification").open("w") as stream:
    stream.write(json.dumps(sys.argv[1:]) + "\\n")
''')
        self.env = dict(
            os.environ,
            PATH=str(self.root),
            HERDR_BIN_PATH=str(self.root / "herdr"),
            XDG_CACHE_HOME=str(self.root / "cache"),
            SPOTIFY_MENU_TEST=str(self.root),
            PYTHONDONTWRITEBYTECODE="1",
        )

    def command(self, name, source):
        path = self.root / name
        path.write_text(f"#!{sys.executable}\n" + source, encoding="utf-8")
        path.chmod(0o700)

    def signal(self, name):
        descriptor = self.signals[name]
        self.assertTrue(select.select([descriptor], [], [], 5)[0], name)
        return os.read(descriptor, 4096)

    def start_menu(self):
        master, slave = pty.openpty()
        self.addCleanup(os.close, slave)
        self.master = master
        self.addCleanup(self.close_terminal)

        def terminal_session():
            os.setsid()
            fcntl.ioctl(0, termios.TIOCSCTTY, 0)

        process = subprocess.Popen(
            [sys.executable, "-B", str(MENU)],
            env=self.env,
            stdin=slave,
            stdout=slave,
            stderr=slave,
            preexec_fn=terminal_session,
        )

        def finish_menu():
            if process.poll() is None:
                process.kill()
            process.wait()

        self.addCleanup(finish_menu)
        os.write(master, b"n")
        return process

    def close_terminal(self):
        if self.master is not None:
            os.close(self.master)
            self.master = None

    def test_popup_exits_before_playback_and_action_survives_terminal_hangup(self):
        process = self.start_menu()
        try:
            self.signal("started")
            self.assertEqual(process.wait(timeout=2), 0)
            self.assertFalse((self.root / "played").exists())
            self.close_terminal()
        finally:
            os.write(self.signals["release"], b"1")
        self.signal("finished")
        self.assertEqual((self.root / "played").read_text(), "next")

    def test_playback_failure_is_reported_without_private_cli_output(self):
        self.env["SPOTIFY_TEST_FAIL"] = "1"
        process = self.start_menu()
        self.assertEqual(process.wait(timeout=2), 0)
        self.close_terminal()
        notification = json.loads(self.signal("notification"))
        self.assertEqual(notification[:3], ["notification", "show", "Spotify"])
        self.assertIn("--body", notification)
        self.assertNotIn("PRIVATE_OUTPUT", " ".join(notification))


if __name__ == "__main__":
    unittest.main()
