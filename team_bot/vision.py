from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from .images import decode_image


class Vision:
    def __init__(self, template_dir: Path, thresholds: dict):
        self.template_dir = Path(template_dir)
        if not isinstance(thresholds, dict):
            raise ValueError("thresholds 必须是模板名到相似度的映射")
        for name, value in thresholds.items():
            if type(value) not in (int, float) or not 0 < value <= 1:
                raise ValueError(f"thresholds.{name} 必须大于 0 且不超过 1")
        self.thresholds = thresholds
        self._templates = {}

    def validate_templates(self, required, resolution):
        for name in (*required, "no_attempts"):
            image = self._load(name)
            if image is None:
                if name != "no_attempts":
                    raise ValueError(f"缺少必需模板：{self.template_dir / (name + '.png')}")
                continue
            h, w = image.shape[:2]
            if resolution and (w > resolution[0] or h > resolution[1]):
                raise ValueError(f"模板 {name}.png 超出设定的截图尺寸")

    def _load(self, name):
        if name not in self._templates:
            path = self.template_dir / f"{name}.png"
            if not path.exists():
                self._templates[name] = None
            else:
                try:
                    image = decode_image(path.read_bytes())
                except ValueError as exc:
                    raise ValueError(f"无法读取模板：{path}") from exc
                # 纯色模板的归一化相关系数无意义，OpenCV 可能对所有位置返回 1。
                if not np.any(image != image[0, 0]):
                    raise ValueError(f"模板为纯色，请重新裁剪：{path}")
                self._templates[name] = image
        return self._templates[name]

    def find(self, screen, name):
        template = self._load(name)
        if template is None:
            return None

        sh, sw = screen.shape[:2]
        th, tw = template.shape[:2]
        if th > sh or tw > sw:
            return None

        result = cv2.matchTemplate(screen, template, cv2.TM_CCOEFF_NORMED)
        _, max_val, _, max_loc = cv2.minMaxLoc(result)
        threshold = float(self.thresholds.get(name, 0.88))
        if not np.isfinite(max_val) or max_val < threshold:
            return None

        x = max_loc[0] + tw // 2
        y = max_loc[1] + th // 2
        return {
            "name": name,
            "score": float(max_val),
            "x": int(x),
            "y": int(y),
            "box": (int(max_loc[0]), int(max_loc[1]), int(tw), int(th)),
        }
