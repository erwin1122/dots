"""Silent Spotify controls for the Herdr submenu."""

import fcntl
import os
from pathlib import Path
import subprocess
import sys


class PlaybackError(Exception):
    """A playback failure safe to display without exposing CLI output."""


def _playback(*arguments: str) -> str:
    try:
        result = subprocess.run(
            ["spotatui", "playback", *arguments],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=8,
            check=False,
        )
    except FileNotFoundError:
        raise PlaybackError("spotatui wurde nicht gefunden.") from None
    except subprocess.TimeoutExpired:
        raise PlaybackError("Spotify-Steuerung: Zeitüberschreitung nach 8 Sekunden.") from None
    except OSError:
        raise PlaybackError("spotatui konnte nicht ausgeführt werden.") from None

    # CLI output may contain private data; expose only the exit status on failure.
    if result.returncode != 0:
        raise PlaybackError(
            f"Spotify-Befehl fehlgeschlagen (Exitcode {result.returncode})."
        )
    return result.stdout


def run_action(action: str) -> None:
    """Run one Spotify action; successful commands produce no output."""
    if action == "next":
        _playback("--next")
    elif action == "previous":
        # Normalize the position first: two previous calls can skip two fresh tracks.
        _playback("--seek", "0")
        _playback("--previous")
    elif action == "toggle":
        _playback("--toggle")
    elif action in ("volume-up", "volume-down"):
        volume_text = _playback("--status", "--format", "%v").strip()
        if (
            not volume_text
            or len(volume_text) > 3
            or any(character not in "0123456789" for character in volume_text)
        ):
            raise PlaybackError("Spotify-Lautstärke ist nicht als gültige Zahl verfügbar.")
        volume = int(volume_text)
        if not 0 <= volume <= 100:
            raise PlaybackError("Spotify-Lautstärke liegt außerhalb von 0 bis 100.")
        change = 5 if action == "volume-up" else -5
        _playback("--volume", str(max(0, min(100, volume + change))))
    else:
        raise PlaybackError("Unbekannte Spotify-Aktion.")


def main():
    if len(sys.argv) != 2:
        return 2
    try:
        cache = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "herdr"
        cache.mkdir(parents=True, exist_ok=True)
        # Serialize read/change/write operations when shortcuts arrive quickly.
        with (cache / "spotify-control.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            run_action(sys.argv[1])
    except (PlaybackError, OSError) as error:
        message = (
            str(error) if isinstance(error, PlaybackError)
            else "Spotify-Steuerung konnte nicht gestartet werden."
        )
        # The popup is already gone; report only sanitized errors through Herdr.
        subprocess.run(
            [
                os.environ.get("HERDR_BIN_PATH", "herdr"),
                "notification", "show", "Spotify", "--body", message,
            ],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=5,
            check=True,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
