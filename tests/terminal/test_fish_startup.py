import errno
import os
from pathlib import Path
import pty
import select
import shlex
import shutil
import signal
import subprocess
import tempfile
import time
import unittest


ROOT = Path(__file__).resolve().parents[2]
FISH_CONFIG = ROOT / "config/fish/.config/fish"
FISH = shutil.which("fish")
MARKER = "FASTFETCH_STARTUP"


@unittest.skipUnless(FISH, "fish is required for startup integration tests")
class FishStartupTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="dots-fish-startup-")
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name)
        config = self.home / "config/fish"
        (config / "functions").mkdir(parents=True)
        shutil.copyfile(FISH_CONFIG / "config.fish", config / "config.fish")
        shutil.copyfile(
            FISH_CONFIG / "functions/fish_greeting.fish",
            config / "functions/fish_greeting.fish",
        )
        binary = self.home / "bin"
        binary.mkdir()
        fastfetch = binary / "fastfetch"
        fastfetch.write_text(f"#!/bin/sh\nprintf '%s\\n' '{MARKER}'\n")
        fastfetch.chmod(0o755)
        self.env = {
            "HOME": str(self.home),
            "XDG_CONFIG_HOME": str(self.home / "config"),
            "XDG_DATA_HOME": str(self.home / "data"),
            "XDG_CACHE_HOME": str(self.home / "cache"),
            "XDG_STATE_HOME": str(self.home / "state"),
            "PATH": f"{binary}:/usr/bin:/bin",
            "TERM": "dumb",
            "LC_ALL": "C",
        }

    def run_fish(self, *args, commands=None):
        if "--interactive" in args:
            return self.run_interactive(args, commands)
        result = subprocess.run(
            [FISH, "--private", *args],
            input=commands,
            capture_output=True,
            text=True,
            env=self.env,
            cwd=self.home,
            timeout=5,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def run_interactive(self, args, commands):
        commands = [commands] if isinstance(commands, str) else commands
        pid, master = pty.fork()
        if pid == 0:
            os.chdir(self.home)
            os.execve(FISH, [FISH, "--private", *args], self.env)
        output = bytearray()
        sent = 0
        waited = False
        deadline = time.monotonic() + 5
        try:
            while True:
                ready, _, _ = select.select([master], [], [], max(0, deadline - time.monotonic()))
                if not ready:
                    self.fail(f"interactive Fish did not finish: {output.decode(errors='replace')}")
                try:
                    chunk = os.read(master, 65536)
                except OSError as error:
                    if error.errno == errno.EIO:
                        break
                    raise
                if not chunk:
                    break
                output.extend(chunk)
                if sent < len(commands) and output.count(MARKER.encode()) > sent:
                    os.write(master, commands[sent].encode())
                    sent += 1
            _, status = os.waitpid(pid, 0)
            waited = True
            text = output.decode(errors="replace")
            self.assertEqual(os.waitstatus_to_exitcode(status), 0, text)
            return text
        finally:
            os.close(master)
            if not waited:
                try:
                    os.killpg(pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                os.waitpid(pid, 0)

    def test_interactive_startup_displays_fastfetch_once(self):
        output = self.run_fish("--interactive", commands="exit\n")
        self.assertEqual(output.count(MARKER), 1, output)

    def test_noninteractive_startup_is_quiet(self):
        output = self.run_fish("--command", "printf 'NONINTERACTIVE_OK\\n'")
        self.assertEqual(output, "NONINTERACTIVE_OK\n")

    def test_nested_interactive_shell_gets_its_own_greeting(self):
        output = self.run_fish(
            "--interactive",
            commands=[f"{shlex.quote(FISH)} --private --interactive; exit\n", "exit\n"],
        )
        self.assertEqual(output.count(MARKER), 2, output)


if __name__ == "__main__":
    unittest.main()
