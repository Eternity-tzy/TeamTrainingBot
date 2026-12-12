from __future__ import annotations

from datetime import datetime
from pathlib import Path

from team_bot.adb_client import ADBClient, ADBError
from team_bot.config import load_config

BASE_DIR = Path(__file__).resolve().parent


def main():
    cfg_path = BASE_DIR / "config.json"
    if not cfg_path.exists():
        print("请先复制 config.example.json 为 config.json，并填写 ADB 设置。")
        return 1
    try:
        config = load_config(cfg_path)
    except (ValueError, OSError) as exc:
        print(f"读取配置失败：{exc}")
        return 1
    adb_cfg = config.get("adb", {})
    adb = ADBClient(
        adb_path=adb_cfg.get("adb_path", "adb"),
        serial=adb_cfg.get("serial", ""),
        connect_host=adb_cfg.get("connect_host", ""),
    )
    try:
        print("连接设备：", adb.connect())
        directory = BASE_DIR / config.get("screenshot_dir", "screenshots")
        path = directory / f"screen_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        adb.save_screenshot(path)
        print("截图已保存：", path)
    except ADBError as exc:
        print("截图失败：", exc)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
