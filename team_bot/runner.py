from __future__ import annotations

import csv
import logging
import time
from datetime import datetime
from enum import Enum, auto
from pathlib import Path

from .adb_client import ADBClient, ADBError
from .config import validate_limits
from .vision import Vision


class State(Enum):
    READY = auto()
    STARTING = auto()
    PLAYING = auto()
    REPLAY_PENDING = auto()


RESULTS = (
    ("animation_continue", "比赛结束动画继续"),
    ("rank_continue", "段位结果继续"),
    ("defeat_continue", "奖励继续"),
    ("score_replay", "再来一局"),
)


class TeamTrainingRunner:
    """基于用户提供的 1600x900 游戏截图进行界面状态识别和点击。"""

    def __init__(self, config: dict, base_dir: Path):
        validate_limits(config)
        self.config = config
        self.base_dir = Path(base_dir)
        adb_cfg = config.get("adb", {})
        self.adb = ADBClient(
            adb_path=adb_cfg.get("adb_path", "adb"),
            serial=adb_cfg.get("serial", ""),
            connect_host=adb_cfg.get("connect_host", ""),
        )

        self.template_dir = self.base_dir / config.get("templates_dir", "assets/templates")
        self.screenshot_dir = self.base_dir / config.get("screenshot_dir", "screenshots")
        self.log_dir = self.base_dir / config.get("log_dir", "logs")
        self.screenshot_dir.mkdir(parents=True, exist_ok=True)
        self.log_dir.mkdir(parents=True, exist_ok=True)

        self.vision = Vision(self.template_dir, config.get("thresholds", {}))
        self.poll_seconds = float(config.get("poll_seconds", 2.0))
        self.wait_after_tap = float(config.get("wait_after_tap_seconds", 2.5))
        self.idle_timeout = float(config.get("idle_timeout_seconds", 240))
        self.match_timeout = float(config.get("match_timeout_seconds", 1800))
        self.max_matches = int(config.get("max_matches_per_run", 60))
        self.min_action_interval = float(config.get("min_action_interval_seconds", 2.0))
        self.start_transition_timeout = float(config.get("start_transition_timeout_seconds", 120))
        self.lobby_button_timeout = float(config.get("lobby_button_timeout_seconds", 20))
        self.expected_resolution = config.get("expected_resolution", [1600, 900])
        self.strict_resolution = bool(config.get("strict_resolution", True))
        self.vision.validate_templates(
            [
                "home_battle_mode",
                "battle_team_training",
                "team_lobby_title",
                "team_start_match",
                *(name for name, _ in RESULTS),
            ],
            self.expected_resolution if self.strict_resolution else None,
        )

        self.last_action_at = float("-inf")
        self.last_action_name = None
        self.last_progress_at = time.monotonic()
        self.match_started_at = None
        self.state = State.READY
        self.transition_frames = 0
        self.lobby_without_start_since = None
        self.completed_matches = 0
        self.started_matches = 0
        self.run_id = datetime.now().strftime("%Y%m%d_%H%M%S")

        self.logger = logging.getLogger("TeamTrainingBot")
        self.logger.setLevel(logging.INFO)
        for handler in self.logger.handlers[:]:
            self.logger.removeHandler(handler)
            handler.close()
        formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
        stream = logging.StreamHandler()
        stream.setFormatter(formatter)
        self.logger.addHandler(stream)
        file_handler = logging.FileHandler(self.log_dir / f"run_{self.run_id}.log", encoding="utf-8")
        file_handler.setFormatter(formatter)
        self.logger.addHandler(file_handler)

    def _save_debug(self, screen, label):
        path = self.screenshot_dir / f"{label}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        try:
            self.adb.save_screenshot(path, image=screen)
            self.logger.info("已保存现场截图：%s", path)
        except Exception as exc:
            self.logger.warning("保存截图失败：%s", exc)

    def _record(self, event, details=""):
        path = self.log_dir / "history.csv"
        new_file = not path.exists()
        with path.open("a", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            if new_file:
                writer.writerow(["时间", "运行编号", "事件", "已完成比赛数", "详情"])
            writer.writerow(
                [
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    self.run_id,
                    event,
                    self.completed_matches,
                    details,
                ]
            )

    def _stop(self, screen, label, event, details):
        self.logger.warning("%s，停止。%s", event, details)
        self._record(event, details)
        self._save_debug(screen, label)

    def _tap(self, match, description):
        if time.monotonic() - self.last_action_at < self.min_action_interval:
            return False
        self.logger.info(
            "识别到 %s（相似度 %.3f），点击位置 (%d,%d)",
            description,
            match["score"],
            match["x"],
            match["y"],
        )
        self.adb.tap(match["x"], match["y"])
        self.last_action_at = time.monotonic()
        # 重复点击同一个按钮不能证明页面已切换。
        if match["name"] != self.last_action_name:
            self.last_progress_at = self.last_action_at
            self.last_action_name = match["name"]
        return True

    def _handle_result(self, screen, match, description):
        name = match["name"]
        if self.state in (State.STARTING, State.PLAYING):
            self.completed_matches += 1
            self.state = State.READY
            self.match_started_at = None
            self.last_progress_at = time.monotonic()
            self.logger.info("检测到比赛结束（%s），已完成 %d 局。", name, self.completed_matches)
            self._record("比赛完成", f"结束界面：{name}")
            if self.completed_matches >= self.max_matches:
                return self._stop(screen, "match_limit", "达到安全上限", f"{self.max_matches} 局")

        if not self._tap(match, description):
            return self.poll_seconds
        if name == "score_replay":
            self.state = State.REPLAY_PENDING
            self.match_started_at = self.last_action_at
            self.transition_frames = 0
            self._record("点击再来一局", "等待返回大厅或直接开局")
        return self.wait_after_tap

    def _step(self, screen):
        """处理一帧，返回下次截图前的等待秒数。返回 None 表示停止。"""
        height, width = screen.shape[:2]
        expected_w, expected_h = self.expected_resolution
        if self.strict_resolution and (width, height) != (expected_w, expected_h):
            return self._stop(
                screen,
                "resolution_mismatch",
                "分辨率不匹配",
                f"实际{width}x{height}；要求{expected_w}x{expected_h}",
            )
        if self.vision.find(screen, "no_attempts"):
            return self._stop(screen, "attempts_exhausted", "次数耗尽", "检测到 no_attempts 模板")

        now = time.monotonic()
        if self.state == State.READY and now - self.last_progress_at > self.idle_timeout:
            return self._stop(screen, "idle_timeout", "长时间无进展", f">{self.idle_timeout}秒")

        for name, description in RESULTS:
            match = self.vision.find(screen, name)
            if match:
                self.lobby_without_start_since = None
                if (
                    self.state == State.REPLAY_PENDING
                    and name == "score_replay"
                    and self.transition_frames < 2
                ):
                    self.transition_frames = 0
                    if now - self.match_started_at > self.start_transition_timeout:
                        return self._stop(screen, "replay_timeout", "再来一局未进入", "仍停留在统计页")
                    return self.poll_seconds
                if self.state == State.REPLAY_PENDING:
                    self._confirm_replay()
                return self._handle_result(screen, match, description)

        if self.match_started_at is not None and now - self.match_started_at > self.match_timeout:
            return self._stop(screen, "match_timeout", "比赛超时", f">{self.match_timeout}秒")
        if self.state == State.PLAYING:
            return self.poll_seconds

        lobby = self.vision.find(screen, "team_lobby_title")
        if self.state == State.STARTING:
            if not lobby:
                self.transition_frames += 1
                if self.transition_frames >= 2:
                    self.state = State.PLAYING
                    self.logger.info("已离开大厅，等待比赛结束。")
                return self.poll_seconds
            self.transition_frames = 0
            if now - self.match_started_at > self.start_transition_timeout:
                return self._stop(
                    screen,
                    "start_match_no_transition",
                    "开始匹配未进入",
                    "可能次数用尽、匹配等待过久或出现未识别弹窗",
                )
            return self.poll_seconds

        if self.state == State.REPLAY_PENDING:
            if not lobby:
                # 加载画面也可能持续多帧，直到出现大厅或下一次结算再确认去向。
                self.transition_frames += 1
                return self.poll_seconds
            self.state = State.READY
            self.match_started_at = None
            self.last_progress_at = now
            self._record("返回团队集训", "准备下一局")

        if lobby:
            start = self.vision.find(screen, "team_start_match")
            if start:
                self.lobby_without_start_since = None
                if self._tap(start, "团队集训：开始匹配"):
                    self.state = State.STARTING
                    self.transition_frames = 0
                    self.match_started_at = self.last_action_at
                    self.started_matches += 1
                    self._record("开始比赛", "点击开始匹配")
                    return self.wait_after_tap
            elif self.lobby_without_start_since is None:
                self.lobby_without_start_since = now
            elif now - self.lobby_without_start_since > self.lobby_button_timeout:
                return self._stop(
                    screen,
                    "start_button_unavailable",
                    "开始按钮不可用",
                    "可能今日权益次数已用完或按钮状态变化",
                )
            return self.poll_seconds

        self.lobby_without_start_since = None
        for name, description in (
            ("home_battle_mode", "对战模式"),
            ("battle_team_training", "团队集训"),
        ):
            match = self.vision.find(screen, name)
            if match:
                return self.wait_after_tap if self._tap(match, description) else self.poll_seconds
        return self.poll_seconds

    def _confirm_replay(self):
        self.state = State.PLAYING
        self.started_matches += 1
        self._record("开始比赛", "再来一局后推定直接开局")

    def run(self):
        self.logger.info("连接雷电模拟器 ADB……")
        try:
            device = self.adb.connect()
            self.logger.info("已连接设备：%s。请保持游戏在前台，按 Ctrl+C 停止。", device)
            self._record("开始运行", f"ADB设备：{device}")
            self.last_progress_at = time.monotonic()
            while True:
                screen = self.adb.screenshot()
                delay = self._step(screen)
                if delay is None:
                    break
                time.sleep(delay)
        except ADBError as exc:
            self.logger.error("ADB异常：%s", exc)
            self._record("ADB异常", str(exc))
            raise
        except KeyboardInterrupt:
            self._record("手动停止")
            raise
        finally:
            summary = f"已完成{self.completed_matches}局；开始{self.started_matches}局"
            self.logger.info("本次运行结束：%s", summary)
            self._record("运行结束", summary)
