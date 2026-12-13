import csv
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import cv2
import numpy as np

from team_bot.adb_client import ADBClient, ADBError
from team_bot.images import decode_image
from team_bot.runner import TeamTrainingRunner
from team_bot.vision import Vision

ROOT = Path(__file__).resolve().parents[1]
LOBBY = ("team_lobby_title", "team_start_match")
REPLAY = ("score_replay",)


class Frame(set):
    shape = (900, 1600, 3)


class RunnerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        config = json.loads((ROOT / "config.example.json").read_text(encoding="utf-8"))
        config.update(
            templates_dir=str(ROOT / "assets/templates"),
            poll_seconds=1,
            wait_after_tap_seconds=1,
            min_action_interval_seconds=0,
            idle_timeout_seconds=3,
            lobby_button_timeout_seconds=2,
            start_transition_timeout_seconds=3,
            match_timeout_seconds=10,
        )
        self.runner = bot = TeamTrainingRunner(config, Path(tmp.name))
        self.addCleanup(self.close_logs, bot.logger)
        bot.logger.disabled = True
        bot.adb = Mock()
        bot.adb.connect.return_value = "test"
        self.clock = 100.0
        bot.last_progress_at = self.clock
        self.enter_mock_time()
        self.taps = []
        bot.adb.tap.side_effect = lambda x, y: self.taps.append(x)
        bot.vision.find = Mock(side_effect=self.find)

    def enter_mock_time(self):
        timer = patch("team_bot.runner.time")
        clock = timer.start()
        self.addCleanup(timer.stop)
        clock.monotonic.side_effect = lambda: self.clock
        clock.sleep.side_effect = self.advance

    def advance(self, seconds):
        self.clock += seconds

    @staticmethod
    def close_logs(logger):
        logger.disabled = False
        for handler in logger.handlers[:]:
            logger.removeHandler(handler)
            handler.close()

    @staticmethod
    def find(screen, name):
        if name in screen:
            return dict(name=name, score=1.0, x=name, y=0)

    def simulate(self, *frames):
        # 若流程未按预期停止，最后一帧确保测试有界。
        self.runner.adb.screenshot.side_effect = [Frame(f) for f in (*frames, ("no_attempts",))]
        self.runner.run()

    def events(self):
        with (self.runner.log_dir / "history.csv").open(encoding="utf-8-sig") as file:
            return [row["事件"] for row in csv.DictReader(file)]

    def test_last_match_skips_replay_even_if_first_result_is_score(self):
        self.runner.max_matches = 1
        self.simulate(LOBBY, (), REPLAY)
        self.assertEqual(self.taps, ["team_start_match"])
        self.assertEqual(self.runner.completed_matches, 1)
        self.assertIn("达到安全上限", self.events())

    def test_stuck_navigation_times_out(self):
        self.simulate(*[("home_battle_mode",)] * 8)
        self.assertIn("长时间无进展", self.events())

    def test_no_navigation_taps_during_play(self):
        self.simulate(LOBBY, (), ("home_battle_mode",), ("battle_team_training",))
        self.assertEqual(self.taps, ["team_start_match"])

    def test_lobby_timeout_needs_continuous_observations(self):
        self.runner.idle_timeout = 10
        lobby_only = ("team_lobby_title",)
        self.simulate(lobby_only, (), (), lobby_only, LOBBY)
        self.assertEqual(self.taps, ["team_start_match"])

    def test_stuck_start_with_one_frame_missed(self):
        self.simulate(LOBBY, (), *[LOBBY] * 6)
        self.assertIn("开始匹配未进入", self.events())
        self.assertEqual(self.taps, ["team_start_match"])

    def test_match_timeout(self):
        self.simulate(LOBBY, *[()] * 14)
        self.assertIn("比赛超时", self.events())

    def test_settlement_count_and_auto_queue_without_second_start_tap(self):
        self.simulate(
            LOBBY,
            (),
            ("animation_continue",),
            ("rank_continue",),
            ("defeat_continue",),
            REPLAY,
            REPLAY,
            LOBBY,
            (),
            REPLAY,
        )
        self.assertEqual(
            self.taps,
            [
                "team_start_match",
                "animation_continue",
                "rank_continue",
                "defeat_continue",
                "score_replay",
                "score_replay",
            ],
        )
        self.assertEqual(self.runner.completed_matches, 2)
        self.assertEqual(self.events().count("比赛完成"), 2)

    def test_direct_replay_then_score_only(self):
        self.runner.max_matches = 2
        self.simulate(LOBBY, (), REPLAY, REPLAY, (), (), REPLAY)
        self.assertEqual(self.taps, ["team_start_match", "score_replay"])
        self.assertEqual(self.runner.completed_matches, 2)
        self.assertEqual(self.runner.started_matches, 2)

    def test_slow_return_from_replay_never_taps_start_again(self):
        self.simulate(LOBBY, (), REPLAY, (), (), (), LOBBY)
        self.assertEqual(self.taps, ["team_start_match", "score_replay"])
        self.assertEqual(self.runner.started_matches, 2)

    def test_auto_queue_outlasts_lobby_and_idle_timeouts(self):
        self.runner.max_matches = 1
        self.simulate(REPLAY, *[("team_lobby_title",)] * 6, (), ("animation_continue",))
        self.assertEqual(self.taps, ["score_replay"])
        self.assertEqual(self.runner.started_matches, 1)
        self.assertEqual(self.runner.completed_matches, 1)
        self.assertIn("达到安全上限", self.events())

    def test_auto_queue_still_has_match_timeout(self):
        self.simulate(REPLAY, *[("team_lobby_title",)] * 14)
        self.assertIn("比赛超时", self.events())
        self.assertEqual(self.taps, ["score_replay"])

    def test_initial_lobby_without_start_still_stops(self):
        self.simulate(*[("team_lobby_title",)] * 4)
        self.assertIn("开始按钮不可用", self.events())
        self.assertEqual(self.taps, [])

    def test_stuck_replay_with_one_frame_missed(self):
        self.simulate(LOBBY, (), REPLAY, (), *[REPLAY] * 6)
        self.assertEqual(self.taps, ["team_start_match", "score_replay"])
        self.assertIn("再来一局未进入", self.events())

    def test_mismatched_resolution_saves_original_without_tap(self):
        frame = Frame(LOBBY)
        frame.shape = (720, 1280, 3)
        self.runner.adb.screenshot.return_value = frame
        self.runner.run()
        self.runner.adb.screenshot.assert_called_once()
        self.assertIs(self.runner.adb.save_screenshot.call_args.kwargs["image"], frame)
        self.assertEqual(self.taps, [])

    def test_adb_failure_propagates_and_is_logged(self):
        self.runner.adb.screenshot.side_effect = ADBError("offline")
        with self.assertRaises(ADBError):
            self.runner.run()
        self.assertIn("ADB异常", self.events())
        self.assertEqual(self.events()[-1], "运行结束")

    def test_exhaustion_takes_priority(self):
        self.simulate((*LOBBY, "no_attempts"))
        self.assertEqual(self.taps, [])
        self.assertIn("次数耗尽", self.events())

    def test_one_match_from_png_to_adb_coordinates_and_stop_frame(self):
        bot = self.runner
        bot.vision = Vision(bot.template_dir, bot.config["thresholds"])
        bot.adb = ADBClient(serial="test")
        bot.max_matches = 1
        frames = []
        expected_taps = []
        for names in [("home_battle_mode",), ("battle_team_training",), LOBBY, (), (), REPLAY]:
            image = np.zeros((900, 1600, 3), np.uint8)
            for i, name in enumerate(names):
                template = decode_image((bot.template_dir / f"{name}.png").read_bytes())
                h, w = template.shape[:2]
                x, y = 50 + i * 800, 100 + i * 450
                image[y : y + h, x : x + w] = template
                if name not in ("team_lobby_title", "score_replay"):
                    expected_taps.append((x + w // 2, y + h // 2))
            frames.append(cv2.imencode(".png", image)[1].tobytes())

        taps = []

        def fake_adb(cmd, **kwargs):
            if cmd == ["adb", "devices"]:
                data = b"List of devices attached\ntest\tdevice\n"
            else:
                self.assertEqual(cmd[:3], ["adb", "-s", "test"])
                if cmd[3:] == ["exec-out", "screencap", "-p"]:
                    data = frames.pop(0)
                else:
                    self.assertEqual(cmd[3:6], ["shell", "input", "tap"])
                    taps.append(tuple(map(int, cmd[6:])))
                    data = b""
            return subprocess.CompletedProcess(cmd, 0, data)

        with patch("subprocess.run", side_effect=fake_adb):
            bot.run()
        self.assertEqual(taps, expected_taps)
        self.assertEqual(bot.completed_matches, 1)
        (saved,) = bot.screenshot_dir.glob("match_limit_*.png")
        np.testing.assert_array_equal(decode_image(saved.read_bytes()), image)
