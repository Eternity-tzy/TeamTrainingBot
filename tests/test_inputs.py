import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from team_bot.adb_client import ADBClient, ADBError
from team_bot.config import load_config, validate_limits
from team_bot.images import decode_image, save_png
from team_bot.vision import Vision

ROOT = Path(__file__).resolve().parents[1]


class AdbTests(unittest.TestCase):
    @patch("team_bot.adb_client.time.sleep")
    def test_other_device_is_never_used_as_fallback(self, sleep):
        adb = ADBClient(connect_host="127.0.0.1:5555")
        devices = "List of devices attached\nother\tdevice"
        with patch.object(adb, "_run", side_effect=[devices, "failed", devices]):
            with self.assertRaises(ADBError):
                adb.connect()
        self.assertEqual(adb.device, "")

    def test_serial_takes_precedence_and_taps_are_targeted(self):
        adb = ADBClient(serial="chosen", connect_host="other")
        with patch("subprocess.run") as run:
            run.return_value = subprocess.CompletedProcess(
                [], 0, b"List of devices attached\nother\tdevice\nchosen\tdevice\n"
            )
            self.assertEqual(adb.connect(), "chosen")
            adb.tap(10, 20)
            self.assertEqual(
                run.call_args.args[0], ["adb", "-s", "chosen", "shell", "input", "tap", "10", "20"]
            )

    def test_ambiguous_selection_fails(self):
        adb = ADBClient()
        with patch.object(adb, "_list_devices", return_value=["a", "b"]):
            with self.assertRaises(ADBError):
                adb.connect()

    def test_devices_timeout_is_an_adb_error(self):
        with patch("subprocess.run", side_effect=subprocess.TimeoutExpired("adb", 15)):
            with self.assertRaises(ADBError):
                ADBClient().connect()

    def test_bad_screenshot_is_an_adb_error(self):
        for raw in (b"", b"not an image"):
            with patch.object(ADBClient, "_run", return_value=raw):
                with self.assertRaises(ADBError):
                    ADBClient().screenshot()


class ImageAndConfigTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_all_bundled_templates_locate_centres(self):
        config = load_config(ROOT / "config.example.json")
        template_dir = ROOT / config["templates_dir"]
        vision = Vision(template_dir, config["thresholds"])
        for name in config["thresholds"]:
            if name == "no_attempts":
                continue
            with self.subTest(name=name):
                template = decode_image((template_dir / f"{name}.png").read_bytes())
                h, w = template.shape[:2]
                screen = np.zeros((900, 1600, 3), np.uint8)
                screen[50 : 50 + h, 80 : 80 + w] = template
                match = vision.find(screen, name)
                self.assertEqual((match["x"], match["y"]), (80 + w // 2, 50 + h // 2))

    def test_chinese_path_and_existing_frame(self):
        path = self.root / "截图" / "现场.png"
        frame = np.arange(60, dtype=np.uint8).reshape(4, 5, 3)
        ADBClient().save_screenshot(path, image=frame)
        np.testing.assert_array_equal(decode_image(path.read_bytes()), frame)

    def test_missing_corrupt_and_flat_templates(self):
        path = self.root / "required.png"
        for data in (None, b"bad", b""):
            if data is not None:
                path.write_bytes(data)
            with self.assertRaises(ValueError):
                Vision(self.root, {}).validate_templates(["required"], [1600, 900])
        save_png(path, np.full((10, 10, 3), (5, 10, 50), dtype=np.uint8))
        with self.assertRaisesRegex(ValueError, "纯色"):
            Vision(self.root, {}).validate_templates(["required"], [1600, 900])

    def test_invalid_config_fails_before_running(self):
        for config in (
            {"poll_seconds": -1},
            {"match_timeout_seconds": float("nan")},
            {"expected_resolution": [1600]},
            {"strict_resolution": "false"},
            {"max_matches_per_run": 1.5},
        ):
            with self.subTest(config=config), self.assertRaises(ValueError):
                validate_limits(config)
        for threshold in (0, 1.2, float("nan"), "0.9"):
            with self.assertRaises(ValueError):
                Vision(self.root, {"button": threshold})
