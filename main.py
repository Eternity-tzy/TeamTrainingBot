from __future__ import annotations

import sys
from pathlib import Path

from team_bot.adb_client import ADBError
from team_bot.config import load_config
from team_bot.runner import TeamTrainingRunner

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"


def main():
    if not CONFIG_PATH.exists():
        print("找不到 config.json。请先复制 config.example.json 并改名为 config.json。")
        return 1

    try:
        config = load_config(CONFIG_PATH)
        runner = TeamTrainingRunner(config, BASE_DIR)
    except (ValueError, OSError) as exc:
        print(f"启动失败，请检查配置、目录和模板：{exc}")
        return 1

    print("=" * 58)
    print("灌篮高手正版授权手游 - 团队集训自动化")
    print("请确认游戏已由你手动启动，并停留在可进入团队集训的界面。")
    print("运行期间请保持模拟器前台，不要手动点击。按 Ctrl+C 可停止。")
    print("=" * 58)

    try:
        runner.run()
    except KeyboardInterrupt:
        print("\n收到 Ctrl+C，已请求停止。")
        return 130
    except ADBError as exc:
        print(f"\nADB 错误：{exc}")
        return 2
    except Exception as exc:
        print(f"\n程序异常：{type(exc).__name__}: {exc}")
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
