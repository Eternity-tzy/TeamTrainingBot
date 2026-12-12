from __future__ import annotations

import argparse
from pathlib import Path

import cv2

from team_bot.images import decode_image, save_png


def main():
    parser = argparse.ArgumentParser(description="从模拟器截图裁剪按钮模板")
    parser.add_argument("screenshot", help="截图文件路径，例如 screenshots/home.png")
    parser.add_argument("name", help="模板名称，例如 team_training")
    args = parser.parse_args()

    image_path = Path(args.screenshot)
    if not image_path.exists():
        raise SystemExit(f"找不到截图：{image_path}")

    if not args.name.strip() or Path(args.name).name != args.name or ":" in args.name:
        parser.error("模板名称不能包含路径。")
    try:
        image = decode_image(image_path.read_bytes())
    except (ValueError, OSError) as exc:
        raise SystemExit(f"无法读取图片：{exc}") from exc

    print("请用鼠标框选按钮/提示文字区域，按 Enter 或 Space 确认，按 Esc 取消。")
    roi = cv2.selectROI("Crop template - select region", image, showCrosshair=True, fromCenter=False)
    cv2.destroyAllWindows()
    x, y, w, h = [int(v) for v in roi]
    if w <= 0 or h <= 0:
        raise SystemExit("未选择有效区域。")

    output_dir = Path(__file__).resolve().parent / "assets" / "templates"
    output_path = output_dir / f"{args.name}.png"
    crop = image[y : y + h, x : x + w]
    try:
        save_png(output_path, crop)
    except (ValueError, OSError) as exc:
        raise SystemExit(f"模板保存失败：{exc}") from exc
    print(f"模板已保存：{output_path}")


if __name__ == "__main__":
    main()
