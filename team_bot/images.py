"""由 pathlib 处理文件名，兼容 Windows 中文路径。"""

from pathlib import Path

import cv2
import numpy as np


def decode_image(data: bytes):
    if data:
        try:
            image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
        except cv2.error as exc:
            raise ValueError("图片解码失败") from exc
        if image is not None:
            return image
    raise ValueError("图片为空或格式无效")


def save_png(path: Path, image):
    try:
        ok, data = cv2.imencode(".png", image)
    except cv2.error as exc:
        raise ValueError("PNG 编码失败") from exc
    if not ok:
        raise ValueError("PNG 编码失败")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data.tobytes())
