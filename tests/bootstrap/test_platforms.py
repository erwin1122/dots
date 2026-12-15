"""Exercise bootstrap rejection paths in a read-only, network-isolated Linux sandbox."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


BOOTSTRAP = Path(__file__).resolve().parents[2] / "bootstrap.sh"


class PlatformSafetyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bwrap = shutil.which("bwrap")
        if not cls.bwrap:
            raise unittest.SkipTest("bubblewrap is required for safe bootstrap execution")
        probe = subprocess.run(
            [cls.bwrap, "--ro-bind", "/", "/", "--unshare-net", "/usr/bin/true"],
            capture_output=True,
        )
        if probe.returncode:
            raise unittest.SkipTest("unprivileged bubblewrap namespaces are unavailable")

    def run_bootstrap(self, *args, version="13", arch="aarch64", userspace="arm64",
                      root=False, distro="debian", desktop=None):
        with tempfile.TemporaryDirectory(prefix="dots-bootstrap-test-") as directory:
            root_dir = Path(directory)
            release = root_dir / "os-release"
            release.write_text(f'ID={distro}\nVERSION_ID="{version}"\n', encoding="utf-8")
            bin_dir = root_dir / "bin"
            bin_dir.mkdir()
            commands = {
                "uname": '#!/bin/sh\nprintf "%s\\n" "$TEST_KERNEL_ARCH"\n',
                "dpkg": '#!/bin/sh\nprintf "%s\\n" "$TEST_USERSPACE_ARCH"\n',
                # Never permit elevation or package installation, even if a guard regresses.
                "sudo": '#!/bin/sh\necho "UNEXPECTED_PROVISIONING" >&2\nexit 99\n',
                "pacman": '#!/bin/sh\necho "UNEXPECTED_PROVISIONING" >&2\nexit 99\n',
            }
            for name, source in commands.items():
                executable = bin_dir / name
                executable.write_text(source, encoding="utf-8")
                executable.chmod(0o755)
            env = {key: value for key, value in os.environ.items()
                   if key not in {"DOTS_SUDO_PASSWORD", "SUDO_ASKPASS", "DOTS_DESKTOP"}}
            env.update(TEST_KERNEL_ARCH=arch, TEST_USERSPACE_ARCH=userspace,
                       DOTS_NONINTERACTIVE="1")
            if desktop is not None:
                env["DOTS_DESKTOP"] = desktop
            cmd = [self.bwrap, "--ro-bind", "/", "/", "--dev", "/dev", "--unshare-net",
                   "--ro-bind", str(release), str(Path("/etc/os-release").resolve()),
                   "--setenv", "PATH", f"{bin_dir}:/usr/bin:/bin"]
            if root:
                cmd += ["--uid", "0", "--gid", "0"]
            result = subprocess.run(cmd + ["/bin/bash", str(BOOTSTRAP), *args],
                                    env=env, capture_output=True, text=True, timeout=10)
            self.assertNotIn("UNEXPECTED_PROVISIONING", result.stderr)
            return result

    def test_unsupported_platforms_fail_before_provisioning(self):
        for version, arch, userspace in [("12", "aarch64", "arm64"),
                                          ("13", "x86_64", "amd64"),
                                          ("13", "aarch64", "armhf")]:
            with self.subTest(version=version, arch=arch, userspace=userspace):
                result = self.run_bootstrap("server", version=version, arch=arch, userspace=userspace)
                self.assertEqual(result.returncode, 1)
                self.assertIn("Debian support requires", result.stderr)

    def test_desktop_profiles_fail_before_provisioning(self):
        for profile in ("full", "workstation"):
            with self.subTest(profile=profile):
                result = self.run_bootstrap(profile)
                self.assertEqual(result.returncode, 2)
                self.assertIn("desktop profiles are Arch-only", result.stderr)

    def test_custom_selection_rejects_unsupported_and_malformed_ids(self):
        for app, message in [("steam", "Unsupported Debian application"),
                             ("fish;touch", "Invalid application ID")]:
            with self.subTest(app=app):
                result = self.run_bootstrap("custom", app)
                self.assertEqual(result.returncode, 2)
                self.assertIn(message, result.stderr)
        self.assertEqual(self.run_bootstrap("custom").returncode, 2)

    def test_noninteractive_selection_never_prompts(self):
        result = self.run_bootstrap("select")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Interactive selection requires", result.stderr)

    def test_unknown_arch_backend_is_rejected_before_provisioning(self):
        for backend in ("kde", "niri;touch"):
            with self.subTest(backend=backend):
                result = self.run_bootstrap("workstation", distro="arch", desktop=backend)
                self.assertEqual(result.returncode, 2)
                self.assertIn("Unsupported desktop backend", result.stderr)

    def test_root_invocation_is_rejected_before_provisioning(self):
        result = self.run_bootstrap("server", root=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("normal user, not as root", result.stderr)


if __name__ == "__main__":
    unittest.main()
