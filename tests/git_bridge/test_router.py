"""Boundary tests; no command writes to a real Git repository."""
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

LIBRARY = Path(__file__).resolve().parents[2] / "config/git/.local/lib"
sys.path.insert(0, str(LIBRARY))
from git_bridge import router


class RoutingTests(unittest.TestCase):
    def test_repeated_change_directory_and_original_editor_config(self):
        with tempfile.TemporaryDirectory() as root:
            Path(root, "first", "second").mkdir(parents=True)
            invocation = router.parse_invocation([
                "-C", root, "-Cfirst", "-C", "second", "-C", "",
                "-c", "core.editor=nvim --server /tmp/socket", "--no-pager", "status",
            ], "/", {})
            self.assertEqual(invocation.cwd, str(Path(root, "first", "second")))
            self.assertEqual(invocation.prefix, ["-c", "core.editor=nvim --server /tmp/socket", "--no-pager"])
            self.assertEqual(invocation.command, "status")

    def test_explicit_repository_overrides_shell_location(self):
        cases = [
            (["--git-dir=/mnt/d/repo.git", "status"], {}, "/mnt/d/repo.git"),
            (["--work-tree", "/mnt/c/work", "status"], {}, "/mnt/c/work"),
            (["status"], {"GIT_DIR": "/mnt/d/metadata"}, "/mnt/d/metadata"),
            (["status"], {"GIT_WORK_TREE": "/mnt/d/work"}, "/mnt/d/work"),
            (["--git-dir", "/home/linux.git", "status"], {"GIT_DIR": "/mnt/c/ignored"}, "/home/linux.git"),
        ]
        for arguments, env, expected in cases:
            with self.subTest(arguments=arguments):
                invocation = router.parse_invocation(arguments, "/home", env)
                self.assertEqual(router.repository_location(invocation), expected)

    def test_git_directory_is_relative_to_final_change_directory(self):
        with tempfile.TemporaryDirectory() as root:
            invocation = router.parse_invocation(["--git-dir", "metadata", "-C", root, "status"], "/", {})
            self.assertEqual(router.repository_location(invocation), root + "/metadata")

    def test_clone_and_init_destination_choose_backend(self):
        for arguments in [
            ["clone", "--branch", "main", "https://example.invalid/a", "/mnt/d/new"],
            ["clone", "--config", "safe.directory=/tmp/source", "--", "host:path", "/mnt/d/new"],
            ["init", "-b", "main", "/mnt/d/new"],
        ]:
            invocation = router.parse_invocation(arguments, "/home", {})
            self.assertEqual(router.repository_location(invocation), "/mnt/d/new")
        invocation = router.parse_invocation(["clone", "/mnt/d/source"], "/home", {})
        self.assertEqual(router.repository_location(invocation), "/home")

    def test_symlink_working_directory_is_resolved(self):
        with tempfile.TemporaryDirectory() as root:
            Path(root, "real").mkdir()
            Path(root, "link").symlink_to(Path(root, "real"))
            invocation = router.parse_invocation(["status"], str(Path(root, "link")), {})
            self.assertEqual(invocation.cwd, str(Path(root, "real")))


class ArgumentTests(unittest.TestCase):
    def test_messages_regex_formats_and_remote_arguments_are_opaque(self):
        for command, arguments in [
            ("commit", ["-m", "/mnt/c/is a message", "--author", "/mnt/c/name <a@b>"]),
            ("log", ["--format=/mnt/c/%B", "--grep", "/mnt/c/regex", "-S/mnt/c/needle"]),
            ("diff", ["-G", "/mnt/c/regex", "--src-prefix=/mnt/c/display"]),
            ("remote", ["add", "origin", "/mnt/c/not-rewritten"]),
            ("push", ["origin", "refs/heads/a:refs/heads/b"]),
            ("show", ["HEAD:path/with:colon"]),
        ]:
            with self.subTest(command=command):
                self.assertEqual(router.convert_arguments(command, arguments), arguments)

    def test_null_device_remains_a_git_null_device(self):
        self.assertEqual(
            router.convert_arguments("diff", ["--no-index", "--", "/dev/null", "/mnt/c/new file.txt"]),
            ["--no-index", "--", "/dev/null", "C:/new file.txt"],
        )

    def test_pathspecs_after_separator_preserve_boundaries(self):
        self.assertEqual(router.convert_arguments("commit", ["-m", "/mnt/c/message", "--", "/mnt/c/repo/a b", ":(glob)**/*.py"]),
                         ["-m", "/mnt/c/message", "--", "C:/repo/a b", ":(glob)**/*.py"])
        self.assertEqual(router.convert_arguments("add", ["--", "-odd", "relative", "/mnt/d/a"]),
                         ["--", "-odd", "relative", "D:/a"])

    def test_worktree_paths_not_branch_or_lock_reason(self):
        cases = [
            (["add", "-b", "/mnt/c/branch", "--reason", "/mnt/c/reason", "/mnt/c/new tree", "HEAD"],
             ["add", "-b", "/mnt/c/branch", "--reason", "/mnt/c/reason", "C:/new tree", "HEAD"]),
            (["move", "--", "/mnt/c/old", "/mnt/d/new"], ["move", "--", "C:/old", "D:/new"]),
            (["remove", "--force", "/mnt/c/old"], ["remove", "--force", "C:/old"]),
            (["repair", "/mnt/c/one", "/mnt/d/two"], ["repair", "C:/one", "D:/two"]),
        ]
        for arguments, expected in cases:
            self.assertEqual(router.convert_arguments("worktree", arguments), expected)

    def test_clone_sources_destinations_and_config(self):
        self.assertEqual(router.convert_arguments("clone", ["-b", "/mnt/c/branch", "--reference=/mnt/c/ref", "https://host/mnt/c/repo", "/mnt/d/new"]),
                         ["-b", "/mnt/c/branch", "--reference=C:/ref", "https://host/mnt/c/repo", "D:/new"])
        self.assertEqual(router.convert_arguments("clone", ["-ccore.hooksPath=/mnt/d/hooks", "/mnt/c/source", "/mnt/d/new"]),
                         ["-ccore.hooksPath=D:/hooks", "C:/source", "D:/new"])
        self.assertEqual(router.convert_arguments("clone", ["user@host:path", "relative"]), ["user@host:path", "relative"])

    def test_path_option_split_equal_and_attached_forms(self):
        self.assertEqual(router.convert_arguments("commit", ["-F/mnt/c/message", "--template=/mnt/d/template", "--pathspec-from-file", "/mnt/c/files"]),
                         ["-FC:/message", "--template=D:/template", "--pathspec-from-file", "C:/files"])
        self.assertEqual(router.convert_arguments("apply", ["--exclude", "/mnt/c/pattern", "/mnt/c/patch"]),
                         ["--exclude", "/mnt/c/pattern", "C:/patch"])
        self.assertEqual(router.convert_arguments("diff", ["--no-index", "-G", "/mnt/c/pattern", "/mnt/c/a", "/mnt/c/b"]),
                         ["--no-index", "-G", "/mnt/c/pattern", "C:/a", "C:/b"])

    def test_config_and_editor_values_have_distinct_semantics(self):
        original = ["-c", "safe.directory=/mnt/c/repo", "-ccore.worktree=/mnt/d/tree",
                    "-c", "core.editor=nvim /tmp/editor", "-c", "sequence.editor=/tmp/script",
                    "--git-dir=/mnt/c/meta", "-c", "alias.example=!echo /mnt/c/message"]
        self.assertEqual(router.windows_prefix(original, {}), [
            "-c", "safe.directory=C:/repo", "-ccore.worktree=D:/tree",
            "-c", "core.editor=nvim /tmp/editor", "-c", "sequence.editor=/tmp/script",
            "--git-dir=C:/meta", "-c", "alias.example=!echo /mnt/c/message"])


class EnvironmentTests(unittest.TestCase):
    def test_path_variables_and_opaque_git_values_are_exported(self):
        original = {"GIT_DIR": "/mnt/c/repo/.git", "GIT_WORK_TREE": "/mnt/c/repo",
                    "GIT_INDEX_FILE": "/mnt/d/index", "GIT_COMMON_DIR": "/mnt/c/common",
                    "GIT_OBJECT_DIRECTORY": "/mnt/c/objects", "GIT_EDITOR": "opaque /mnt/c/editor",
                    "GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_0": "core.hooksPath",
                    "GIT_CONFIG_VALUE_0": "/mnt/c/hooks", "GIT_CONFIG_KEY_1": "commit.gpgsign",
                    "GIT_CONFIG_VALUE_1": "/mnt/c/opaque", "GIT_AUTHOR_NAME": "/mnt/c/name",
                    "WSLENV": "NVIM/up:GIT_DIR/up:GIT_EDITOR/w"}
        converted = router.windows_environment(original)
        self.assertEqual(converted["GIT_DIR"], "C:/repo/.git")
        self.assertEqual(converted["GIT_INDEX_FILE"], "D:/index")
        self.assertEqual(converted["GIT_CONFIG_VALUE_0"], "C:/hooks")
        self.assertEqual(converted["GIT_CONFIG_VALUE_1"], "/mnt/c/opaque")
        self.assertEqual(converted["GIT_EDITOR"], original["GIT_EDITOR"])
        self.assertEqual(converted["GIT_AUTHOR_NAME"], original["GIT_AUTHOR_NAME"])
        self.assertIn("NVIM/up", converted["WSLENV"].split(":"))
        for key in original:
            if key.startswith("GIT_"):
                self.assertIn(key, converted["WSLENV"].split(":"))
        self.assertEqual(original["GIT_DIR"], "/mnt/c/repo/.git")

    def test_alternates_separator_and_c_quoted_paths(self):
        self.assertEqual(router._path_list('/mnt/c/one:"/mnt/d/has:colon":/mnt/d/two'),
                         'C:/one;"D:/has:colon";D:/two')
        self.assertEqual(router._path_list(":/mnt/c/one::/mnt/d/two"), ";C:/one;;D:/two")
        self.assertEqual(router._path_list("C:/one:/mnt/d/two"), "C:/one;D:/two")

    def test_config_env_variable_is_exported_with_only_path_values_translated(self):
        env = {"CUSTOM_PATH": "/mnt/c/repo", "CUSTOM_TEXT": "/mnt/c/message"}
        prefix = ["--config-env=safe.directory=CUSTOM_PATH", "--config-env", "alias.text=CUSTOM_TEXT"]
        self.assertEqual(router.windows_prefix(prefix, env), prefix)
        self.assertEqual(env["CUSTOM_PATH"], "C:/repo")
        self.assertEqual(env["CUSTOM_TEXT"], "/mnt/c/message")
        self.assertEqual(set(env["WSLENV"].split(":")), {"CUSTOM_PATH", "CUSTOM_TEXT"})


class OutputTests(unittest.TestCase):
    def test_rev_parse_path_query_detection_excludes_arbitrary_content(self):
        self.assertEqual(router.output_mode("rev-parse", ["--path-format=absolute", "--git-dir", "--show-toplevel"]), "rev-parse")
        self.assertEqual(router.output_mode("rev-parse", ["--git-path", "objects"]), "rev-parse")
        for command, arguments in [("show", ["HEAD:file"]), ("diff", []), ("log", []),
                                   ("rev-parse", ["--symbolic", "--show-toplevel", "HEAD"])]:
            self.assertIsNone(router.output_mode(command, arguments))

    def test_rev_parse_crlf_and_multiple_paths(self):
        self.assertEqual(router.normalize_output(b"C:/repo\r\nD:\\meta\\git\r\n.git\r\ntrue\r\n", "rev-parse"),
                         b"/mnt/c/repo\n/mnt/d/meta/git\n.git\ntrue\n")

    def test_worktree_porcelain_only_translates_worktree_fields(self):
        original = b"worktree C:/repo with spaces\r\nHEAD abcdef\r\nbranch refs/heads/main\r\nlocked C:/not-a-path-field\r\n\r\n"
        expected = b"worktree /mnt/c/repo with spaces\nHEAD abcdef\nbranch refs/heads/main\nlocked C:/not-a-path-field\n\n"
        self.assertEqual(router.normalize_output(original, "worktree-porcelain"), expected)

    def test_worktree_nul_preserves_embedded_newlines_and_carriage_returns(self):
        original = b"worktree C:/repo\nname\r\0HEAD abc\0locked C:/message\0\0"
        self.assertEqual(router.normalize_output(original, "worktree-z"),
                         b"worktree /mnt/c/repo\nname\r\0HEAD abc\0locked C:/message\0\0")

    def test_worktree_quoted_paths_and_normal_output(self):
        self.assertEqual(router.normalize_output(b'worktree "C:/line\\nname"\r\n\r\n', "worktree-porcelain"),
                         b'worktree "/mnt/c/line\\012name"\n\n')
        original = b"C:/repo with spaces  abcdef0 [main]\r\nD:/bare  (bare)\r\n  locked: C:/reason\r\n"
        self.assertEqual(router.normalize_output(original, "worktree"),
                         b"/mnt/c/repo with spaces  abcdef0 [main]\n/mnt/d/bare  (bare)\n  locked: C:/reason\n")

    def test_windows_and_msys_editor_paths(self):
        self.assertEqual(router.to_linux_path(r"C:\repo\message"), "/mnt/c/repo/message")
        self.assertEqual(router.to_linux_path("/d/repo/message"), "/mnt/d/repo/message")
        with patch.dict(os.environ, {"WSL_DISTRO_NAME": "Arch"}):
            self.assertEqual(router.to_linux_path(r"\\wsl.localhost\Arch\tmp\message"), "/tmp/message")


class ProcessTests(unittest.TestCase):
    def invoke(self, child_code, data=b"", mode=None):
        driver = (
            "import os,sys; from git_bridge.router import run_child; "
            "raise SystemExit(run_child([sys.executable,'-c',sys.argv[1]],os.getcwd(),os.environ.copy(),"
            + repr(mode) + "))"
        )
        env = os.environ.copy()
        env["PYTHONPATH"] = str(LIBRARY)
        return subprocess.run([sys.executable, "-c", driver, child_code], input=data,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, timeout=10)

    def test_failed_path_command_keeps_diagnostics_unchanged(self):
        result = self.invoke("import sys; sys.stdout.buffer.write(b'C:/diagnostic\\r\\n'); sys.exit(5)", mode="rev-parse")
        self.assertEqual(result.stdout, b"C:/diagnostic\r\n")
        self.assertEqual(result.returncode, 5)

    def test_term_is_forwarded_and_child_is_reaped(self):
        with tempfile.TemporaryDirectory() as root:
            ready = str(Path(root, "ready"))
            child = "import os,signal,time; signal.signal(signal.SIGTERM,lambda *_:exit(42)); open(" + repr(ready) + ",'w').write(str(os.getpid())); time.sleep(30)"
            driver = "import os,sys; from git_bridge.router import run_child; raise SystemExit(run_child([sys.executable,'-c',sys.argv[1]],os.getcwd(),os.environ.copy(),None))"
            env = os.environ.copy()
            env["PYTHONPATH"] = str(LIBRARY)
            process = subprocess.Popen([sys.executable, "-c", driver, child], env=env)
            try:
                import time
                deadline = time.monotonic() + 10
                child_pid = None
                while time.monotonic() < deadline:
                    if Path(ready).exists():
                        value = Path(ready).read_text()
                        if value:
                            child_pid = int(value)
                            break
                    time.sleep(0.01)
                self.assertIsNotNone(child_pid, "child did not become ready")
                process.send_signal(signal.SIGTERM)
                self.assertEqual(process.wait(timeout=10), 42)
                with self.assertRaises(ProcessLookupError):
                    os.kill(child_pid, 0)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()

    @unittest.skipUnless(Path(router.WINDOWS_GIT).is_file(), "requires Git for Windows under WSL")
    def test_headless_editor_pty_does_not_wait_for_windows_cursor_response(self):
        """Real Windows Git must finish without an emulator answering its DSR."""
        import fcntl
        import pty
        import select
        import termios
        import time

        master, slave = pty.openpty()
        env = os.environ.copy()
        env.update(PYTHONPATH=str(LIBRARY), TERM="xterm-256color",
                   DOTS_GIT_HEADLESS_EDITOR="1")
        driver = (
            "import os; from git_bridge.router import run_child, WINDOWS_GIT; "
            "raise SystemExit(run_child([WINDOWS_GIT,'--version'],os.getcwd(),os.environ.copy(),None))"
        )

        def attach_terminal():
            os.setsid()
            fcntl.ioctl(0, termios.TIOCSCTTY, 0)

        process = subprocess.Popen([sys.executable, "-c", driver], env=env,
                                   stdin=slave, stdout=slave, stderr=slave,
                                   preexec_fn=attach_terminal)
        os.close(slave)
        output = bytearray()
        try:
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                ready, _, _ = select.select([master], [], [], 0.1)
                if ready:
                    try:
                        chunk = os.read(master, 65536)
                    except OSError:
                        break
                    if not chunk:
                        break
                    output.extend(chunk)
                elif process.poll() is not None:
                    break
            self.assertEqual(process.wait(timeout=1), 0)
            self.assertRegex(bytes(output), rb"git version [0-9.]+windows\.[0-9]+")
            self.assertNotIn(b"\x1b[6n", output)
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=5)
            os.close(master)


if __name__ == "__main__":
    unittest.main()
