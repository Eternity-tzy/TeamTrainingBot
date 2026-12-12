import json
import math
from pathlib import Path


def load_config(path: Path):
    config = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(config, dict):
        raise ValueError("config.json 的顶层必须是对象")
    adb = config.get("adb", {})
    if not isinstance(adb, dict):
        raise ValueError("adb 必须是对象")
    for key in ("adb_path", "serial", "connect_host"):
        if not isinstance(adb.get(key, ""), str):
            raise ValueError(f"adb.{key} 必须是字符串")
    for key in ("templates_dir", "screenshot_dir", "log_dir"):
        if key in config and (not isinstance(config[key], str) or not config[key].strip()):
            raise ValueError(f"{key} 必须是非空路径")
    return config


def validate_limits(config):
    for key in (
        "poll_seconds",
        "wait_after_tap_seconds",
        "idle_timeout_seconds",
        "match_timeout_seconds",
        "min_action_interval_seconds",
        "start_transition_timeout_seconds",
        "lobby_button_timeout_seconds",
    ):
        if key not in config:
            continue
        value = config[key]
        allow_zero = key in ("wait_after_tap_seconds", "min_action_interval_seconds")
        if (
            type(value) not in (int, float)
            or not math.isfinite(value)
            or value < 0
            or (value == 0 and not allow_zero)
        ):
            raise ValueError(f"{key} 必须是有限的{'非负数' if allow_zero else '正数'}")
    limit = config.get("max_matches_per_run", 60)
    if type(limit) is not int or limit <= 0:
        raise ValueError("max_matches_per_run 必须是正整数")
    resolution = config.get("expected_resolution", [1600, 900])
    if (
        not isinstance(resolution, list)
        or len(resolution) != 2
        or any(type(x) is not int or x <= 0 for x in resolution)
    ):
        raise ValueError("expected_resolution 必须是两个正整数 [宽, 高]")
    if not isinstance(config.get("strict_resolution", True), bool):
        raise ValueError("strict_resolution 只能是 true 或 false")
