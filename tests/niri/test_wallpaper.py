"""Wallpaper choices survive source removal and per-file symlink provisioning."""

import contextlib
import io
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import types
import unittest
from unittest.mock import patch


BIN = Path(__file__).resolve().parents[2] / "config/niri/.local/bin"
wallpaper = types.SimpleNamespace(**runpy.run_path(str(BIN / "dots-niri-wallpaper")))
GLOBALS = wallpaper.main.__globals__


class WallpaperTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.managed = self.root / "dots/config/niri/.config/niri"
        self.managed.mkdir(parents=True)
        self.config = self.root / "home/.config"
        (self.config / "niri").mkdir(parents=True)
        self.preference = self.managed / "wallpaper.conf"
        self.preference.write_text("wallpaper.svg\n")
        (self.managed / "wallpaper.svg").write_bytes(b"bundled landscape")
        (self.config / "niri/wallpaper.conf").symlink_to(self.preference)
        (self.config / "niri/wallpaper.svg").symlink_to(self.managed / "wallpaper.svg")
        self.enterContext(patch.dict(os.environ, XDG_CURRENT_DESKTOP="niri", XDG_CONFIG_HOME=str(self.config)))

    def image(self):
        source = self.root / "holiday image ; $(not-a-command).png"
        source.write_bytes(b"original image\x00metadata\xff\n")
        source.chmod(0o640)
        os.utime(source, ns=(1234567890000000000, 1234567890000000000))
        return source

    def test_choice_is_saved_in_dots_with_bytes_and_metadata_not_source_path(self):
        source = self.image()
        original = source.read_bytes()
        metadata = source.stat()
        validated = []

        def validate(path):
            validated.append(path.read_bytes())

        with patch.dict(GLOBALS, validate_image=validate), patch.object(wallpaper.subprocess, "run") as run:
            self.assertEqual(wallpaper.main(["--", str(source)]), 0)
        self.assertEqual(validated, [original])
        saved = self.managed / "wallpaper-selected"
        self.assertEqual(saved.read_bytes(), original)
        self.assertEqual(saved.stat().st_mtime_ns, metadata.st_mtime_ns)
        self.assertEqual(saved.stat().st_mode, metadata.st_mode)
        self.assertTrue((self.config / "niri/wallpaper.conf").is_symlink())
        self.assertEqual(self.preference.read_text(), "wallpaper-selected\n")
        run.assert_called_once_with(
            ["systemctl", "--user", "restart", "dots-niri-companion@wallpaper.service"], check=True
        )
        source.unlink()
        # A newly provisioned home has only config links, not the original image.
        with patch.object(wallpaper.os, "execvp") as execute, patch.object(wallpaper.subprocess, "run") as run:
            self.assertEqual(wallpaper.main(["--run"]), 0)
        execute.assert_called_once_with(
            "swaybg", ["swaybg", "--image", str(saved), "--mode", "fill"]
        )
        self.assertEqual(saved.read_bytes(), original)
        run.assert_not_called()

    def test_invalid_image_does_not_replace_previous_selection_or_restart(self):
        self.preference.write_text("wallpaper-selected\n")
        saved = self.managed / "wallpaper-selected"
        saved.write_bytes(b"previous image")

        def reject(path):
            raise ValueError("unsupported image")

        with patch.dict(GLOBALS, validate_image=reject), patch.object(wallpaper.subprocess, "run") as run:
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(wallpaper.main([str(self.image())]), 1)
        self.assertEqual(self.preference.read_text(), "wallpaper-selected\n")
        self.assertEqual(saved.read_bytes(), b"previous image")
        self.assertEqual(list(self.managed.glob(".wallpaper-*")), [])
        run.assert_not_called()

    def test_cancel_does_not_change_wallpaper_or_restart(self):
        self.preference.write_text("wallpaper-selected\n")
        saved = self.managed / "wallpaper-selected"
        saved.write_bytes(b"previous image")
        before = self.preference.read_bytes()
        with patch.object(wallpaper.subprocess, "run", return_value=subprocess.CompletedProcess([], 1, "")) as run:
            self.assertEqual(wallpaper.main(["--choose"]), 0)
        self.assertEqual(self.preference.read_bytes(), before)
        self.assertEqual(saved.read_bytes(), b"previous image")
        self.assertEqual([call.args[0][0] for call in run.call_args_list], ["zenity"])

    def test_chooser_preserves_filename_spaces_and_default_keeps_custom_asset(self):
        source = self.image()
        selected = subprocess.CompletedProcess([], 0, str(source) + "\n")
        with patch.dict(GLOBALS, validate_image=lambda path: None):
            with patch.object(wallpaper.subprocess, "run", side_effect=[selected, subprocess.CompletedProcess([], 0)]):
                self.assertEqual(wallpaper.main(["--choose"]), 0)
            saved = (self.managed / "wallpaper-selected").read_bytes()
            with patch.object(wallpaper.subprocess, "run"):
                self.assertEqual(wallpaper.main(["--default"]), 0)
        self.assertEqual(self.preference.read_text(), "wallpaper.svg\n")
        self.assertEqual((self.managed / "wallpaper-selected").read_bytes(), saved)


if __name__ == "__main__":
    unittest.main()
