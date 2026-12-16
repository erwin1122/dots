"""Playback semantics independent of a Spotify account or running client."""

import unittest
from unittest.mock import patch

from spotify_control import PlaybackError, run_action


class SpotifyDevice:
    """Model previous-track's restart threshold and a device's volume."""

    def __init__(self, position=0, volume=50):
        self.track = 5
        self.position = position
        self.volume = volume

    def playback(self, *arguments):
        if arguments == ("--seek", "0"):
            self.position = 0
        elif arguments in (("--previous",), ("-pp",)):
            for _ in range(2 if arguments == ("-pp",) else 1):
                if self.position < 3000:
                    self.track -= 1
                self.position = 0
        elif arguments == ("--status", "--format", "%v"):
            return str(self.volume)
        elif len(arguments) == 2 and arguments[0] == "--volume":
            self.volume = int(arguments[1])
        else:
            raise AssertionError("Unexpected playback operation")
        return ""


class SpotifyControlTests(unittest.TestCase):
    def test_previous_skips_exactly_one_track_at_both_start_and_middle(self):
        for position in (0, 1000, 20000):
            with self.subTest(position=position):
                device = SpotifyDevice(position=position)
                with patch("spotify_control._playback", device.playback):
                    run_action("previous")
                self.assertEqual(device.track, 4)

    def test_volume_steps_stop_at_device_boundaries(self):
        for volume, action, expected in (
            (15, "volume-up", 20),
            (15, "volume-down", 10),
            (97, "volume-up", 100),
            (3, "volume-down", 0),
            (100, "volume-up", 100),
            (0, "volume-down", 0),
        ):
            with self.subTest(volume=volume, action=action):
                device = SpotifyDevice(volume=volume)
                with patch("spotify_control._playback", device.playback):
                    run_action(action)
                self.assertEqual(device.volume, expected)

    def test_unavailable_volume_does_not_change_the_device(self):
        for volume in ("", "unknown", "101", "-1", "15%"):
            with self.subTest(volume=volume):
                device = SpotifyDevice(volume=volume)
                with patch("spotify_control._playback", device.playback):
                    with self.assertRaises(PlaybackError):
                        run_action("volume-up")
                self.assertEqual(device.volume, volume)


if __name__ == "__main__":
    unittest.main()
