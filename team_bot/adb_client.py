from __future__ import annotations

import subprocess
import time
from pathlib import Path

from .images import decode_image, save_png


class ADBError(RuntimeError):
    pass


class ADBClient:
    def __init__(self, adb_path: str = "adb", serial: str = "", connect_host: str = ""):
        self.adb_path = adb_path or "adb"
        self.serial = serial.strip()
        self.connect_host = connect_host.strip()
        self.device = ""

    def _run(self, args, timeout=20, binary=False):
        cmd = [self.adb_path]
        if self.device:
            cmd += ["-s", self.device]
        cmd += list(args)
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                timeout=timeout,
                check=False,
            )
        except FileNotFoundError as exc:
            raise ADBError(
                f"找不到 ADB：{self.adb_path}。请在 config.json 中填写雷电模拟器目录下 adb.exe 的完整路径。"
            ) from exc
        except OSError as exc:
            raise ADBError(f"无法运行 ADB：{exc}") from exc
        except subprocess.TimeoutExpired as exc:
            raise ADBError(f"ADB 命令超时：{' '.join(cmd)}") from exc

        if result.returncode != 0:
            err = result.stderr.decode("utf-8", errors="replace").strip()
            raise ADBError(err or f"ADB 命令失败：{' '.join(cmd)}")
        return result.stdout if binary else result.stdout.decode("utf-8", errors="replace").strip()

    def _list_devices(self):
        lines = self._run(["devices"], timeout=15).splitlines()
        devices = []
        for line in lines:
            parts = line.split()
            if len(parts) >= 2 and parts[1] == "device":
                devices.append(parts[0])
        return devices

    def connect(self):
        self.device = ""
        devices = self._list_devices()
        target = self.serial or self.connect_host
        if target:
            if target not in devices and self.connect_host:
                self._run(["connect", self.connect_host], timeout=15)
                time.sleep(1)
                devices = self._list_devices()
            if target not in devices:
                raise ADBError(
                    f"配置的设备 {target} 不在线。当前在线设备：{devices or '无'}。"
                    "请检查雷电模拟器 ADB 设置、serial 和 connect_host。"
                )
            self.device = target
        elif len(devices) == 1:
            self.device = devices[0]
        elif not devices:
            raise ADBError("没有发现在线模拟器。请检查 ADB 调试和 connect_host 设置。")
        else:
            raise ADBError(f"发现多个设备：{devices}。请在 config.json 的 serial 中指定其中一个。")
        return self.device

    def tap(self, x: int, y: int):
        self._run(["shell", "input", "tap", str(int(x)), str(int(y))], timeout=10)

    def press_back(self):
        self._run(["shell", "input", "keyevent", "4"], timeout=10)

    def screenshot(self):
        raw = self._run(["exec-out", "screencap", "-p"], timeout=20, binary=True)
        try:
            return decode_image(raw)
        except ValueError as exc:
            raise ADBError("无法解析模拟器截图，请检查 ADB 连接。") from exc

    def save_screenshot(self, path: Path, image=None):
        if image is None:
            image = self.screenshot()
        try:
            save_png(path, image)
        except (OSError, ValueError) as exc:
            raise ADBError(f"截图保存失败：{path}，{exc}") from exc
        return image
