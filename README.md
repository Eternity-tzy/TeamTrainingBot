# TeamTrainingBot · 灌篮高手手游团队集训助手

在 Windows 上用 Python、OpenCV 和 ADB 识别雷电模拟器中的游戏界面，自动进入团队集训、开始匹配、处理结算并继续下一局。你负责打开游戏并登录，比赛期间由游戏内置的自动战斗控制球员。

[快速开始](#快速开始) · [用 PyCharm 运行](#用-pycharm-运行) · [常见问题](#常见问题) · [更换识别模板](#更换识别模板) · [反馈与贡献](#反馈与贡献)

| 进入对战模式 | 在团队集训大厅开始匹配 | 结算后再来一局 |
| :---: | :---: | :---: |
| ![对战模式按钮](assets/templates/home_battle_mode.png) | ![开始匹配按钮](assets/templates/team_start_match.png) | ![再来一局按钮](assets/templates/score_replay.png) |

内置模板取自 **1600×900 横屏中文界面**。如果你的按钮外观与上图不同，先检查游戏版本、语言和界面缩放。其他模拟器和分辨率还需自行验证。

> **使用前请确认游戏规则允许第三方自动化。** 本项目通过 ADB 截图和模拟触屏操作，不修改游戏客户端。界面遮挡或改版可能导致误点，使用自动化也可能带来账号风险。首次运行请全程观察，按 `Ctrl+C` 可停止脚本。

## 快速开始

准备 Windows 10/11、Python 3.10 或更高版本，以及已开启本地 ADB 调试的雷电模拟器。下载并解压仓库，或用 Git 克隆后，在包含 [main.py](main.py) 的目录打开 **PowerShell**。

### 1. 安装依赖并离线自检

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -v
```

末尾显示 `OK` 表示离线测试通过。测试使用模拟的 ADB 输出和合成截图，不需要登录游戏，也不会操作设备。真实界面的识别效果还要通过下面的试跑确认。

### 2. 创建本地配置

首次使用时，复制 [config.example.json](config.example.json) 为 `config.json`。下面的命令会保留已有配置。

```powershell
if (-not (Test-Path .\config.json)) {
    Copy-Item .\config.example.json .\config.json
}
```

打开 `config.json`，先把 **`max_matches_per_run` 从 `60` 改为 `1`**。启动雷电模拟器，找到安装目录下的 `adb.exe`，将下面的路径换成实际路径，查询已连接的设备。

```powershell
& "C:\LDPlayer\LDPlayer9\adb.exe" devices
```

如果输出中有一行 `emulator-5554    device`，可以照下方示例修改 `config.json` 中 `"adb"` 下的三个值，保留文件中的其他设置。JSON 路径使用正斜杠，避免反斜杠转义。

```json
{
  "adb_path": "C:/LDPlayer/LDPlayer9/adb.exe",
  "serial": "emulator-5554",
  "connect_host": ""
}
```

路径、序列号和端口均为示例。请根据自己的设备选择一种方式。

| 使用场景 | `serial` | `connect_host` |
| --- | --- | --- |
| 设备已列出，尤其是多开模拟器时 | 填目标设备第一列的完整名称 | 留空 |
| 通过模拟器的本地 ADB 端口连接 | 留空 | 填实际地址，如 `127.0.0.1:5555` |
| 只有一台在线设备，且已确认是目标模拟器 | 留空 | 留空 |

指定 `serial` 时程序只认该设备。只填 `connect_host` 时，连接后设备列表里的名称必须与地址一致。留空用 `""` 表示。

### 3. 先截图，确认设备和画面

将模拟器设为 **1600×900 横屏**，手动登录并停留在游戏主界面。双击 [capture.bat](capture.bat) 或运行以下命令。此步骤只截图，不发送点击。

```powershell
.\.venv\Scripts\python.exe capture.py
```

打开 `screenshots` 中刚生成的 `screen_*.png`，确认截到的是目标账号的游戏主界面，图片尺寸为 1600×900，且“对战模式”按钮没有被弹窗遮挡。检查的是 **PNG 的像素尺寸**，无需调整电脑桌面分辨率。

### 4. 试跑一局

关闭游戏内的连续匹配，保持游戏在前台。双击 [run.bat](run.bat) 或运行以下命令，程序将开始点击。

```powershell
.\.venv\Scripts\python.exe main.py
```

正常流程为 **对战模式 → 团队集训 → 开始匹配 → 等待比赛结束 → 识别结算画面**。

当 `max_matches_per_run` 为 `1` 时，程序识别到首个结算画面就会记录完成、保存 `match_limit_*.png` 并停止。**停在结算页是预期行为**，请手动完成剩余步骤。确认识别无误后，可按需提高局数上限。未达到上限时，程序会尝试点击结算页的“继续”和“再来一局”。

## 用 PyCharm 运行

1. 打开整个项目目录，完成上面的安装和配置。
2. 将项目解释器设为项目内的 `.venv\Scripts\python.exe`，使 PyCharm 与命令行使用相同的依赖。
3. 右键 [capture.py](capture.py) 选择 **运行**，检查截图后再右键 [main.py](main.py) 选择 **运行**。需要中止时点击运行窗口的停止按钮。

## 常见问题

先看 `logs/run_*.log` 末尾的停止原因，再对照 `screenshots/` 下同一时间的画面。`logs/history.csv` 记录每次运行的开始、完成局数和停止事件。

| 现象 | 排查方法 |
| --- | --- |
| 提示找不到 `cv2` 或 `numpy` | 用第 1 步的解释器重新安装依赖，检查 PyCharm 是否选中了同一环境。 |
| 找不到 ADB 或设备不在线 | 核对 `adb_path`，用同一个 `adb.exe` 执行 `devices`。确认目标状态为 `device`，并核对本地调试端口。 |
| 截图正常，启动后提示分辨率不匹配 | 核对截图尺寸。程序不会自动缩放模板，关闭 `strict_resolution` 也不会改变模板大小。 |
| 能看到按钮，却长时间无进展 | 对比停止截图与[内置模板](assets/templates/)，检查遮挡、语言和缩放。优先重新裁剪变化的按钮，直接降低匹配阈值可能增加误点。 |
| 提示“开始按钮不可用”或“开始匹配未进入” | 查看截图中是否有禁用按钮、排队提示或弹窗。超时本身不能证明当天次数已用完。 |
| “再来一局”后大厅按钮变灰 | 顶部显示计时和“取消”表示游戏已自动排队。脚本连续两帧未看到统计页后按续局处理，不再点击“开始匹配”。排队时间计入单局超时。若游戏未自动匹配，请手动停止并检查画面。 |

### 能自动判断每日次数用完吗？

程序不读取 `0/5`、`5/5` 等数字。若游戏有明确的次数耗尽提示，可按下文制作 `no_attempts.png`，识别到提示后程序会停止。内置模板不包含这张图。脚本也不会主动勾选“连续匹配”或“2 倍速”。

<details>
<summary>查看局数、超时与识别参数</summary>

以下为 [示例配置](config.example.json) 中的默认值。修改本地 `config.json` 后重新启动脚本即可生效。

| 参数 | 默认值 | 用途 |
| --- | ---: | --- |
| `max_matches_per_run` | 60 | 单次运行的完成局数上限，与每日权益次数无关 |
| `poll_seconds` | 2 | 未点击时，两次识别之间的等待秒数 |
| `wait_after_tap_seconds` | 2.5 | 点击后的等待秒数 |
| `min_action_interval_seconds` | 2 | 两次点击的最短间隔秒数 |
| `lobby_button_timeout_seconds` | 20 | 首次进入大厅时等待开始按钮的秒数，自动续局不受此限制 |
| `start_transition_timeout_seconds` | 120 | 点击开始或再来一局后仍停留在原页面的等待秒数 |
| `idle_timeout_seconds` | 240 | 比赛外无进展的等待秒数，反复点击同一按钮不会重置计时 |
| `match_timeout_seconds` | 1800 | 单局等待结束画面的超时秒数 |
| `thresholds` | 0.88 或 0.90 | 每张模板的最低相似度，须大于 0 且不超过 1 |

</details>

## 更换识别模板

游戏更新后，如果只有个别按钮发生变化，可以单独替换对应的 PNG。先备份同名模板，裁剪工具会直接覆盖它。

1. 在目标页面运行 `capture.py`，记下新截图的路径。
2. 将下面的示例文件名换成实际截图名。第二个参数是模板名，不带 `.png`。
3. 用鼠标框选稳定、辨识度高的区域，按 Enter 或空格保存。点击类模板的中心应落在按钮内，避开昵称、倒计时和动态特效。

```powershell
.\.venv\Scripts\python.exe crop_template.py ".\screenshots\screen_20260101_120000.png" team_start_match
```

工具固定写入 [assets/templates/](assets/templates/)。如果修改了 `templates_dir`，请把文件复制到实际使用的目录。启动前程序会检查以下 8 张必需模板，缺失、损坏或纯色模板都会导致启动失败。

| 页面 | 必需模板 |
| --- | --- |
| 主界面、对战模式 | `home_battle_mode.png`、`battle_team_training.png` |
| 团队集训大厅 | `team_lobby_title.png`、`team_start_match.png` |
| 结束动画、段位页、奖励页 | `animation_continue.png`、`rank_continue.png`、`defeat_continue.png` |
| 比赛统计页 | `score_replay.png` |

适配其他分辨率时，请按新截图重做整套模板，更新 `expected_resolution` 为 `[宽, 高]`，保留严格分辨率检查，并重新试跑一局。

## 反馈与贡献

提交 Issue 时，请提供模拟器版本、游戏界面语言、截图尺寸、Python 版本、复现步骤、预期与实际结果，以及停止前的相关日志。附图只需保留出问题的区域，请遮住账号、昵称、设备序列号和其他个人信息。

修改代码时，可以从 [流程控制](team_bot/runner.py)、[模板识别](team_bot/vision.py) 或 [ADB 连接](team_bot/adb_client.py) 入手。提交 Pull Request 前请运行[离线测试](tests/)，说明哪些场景在模拟器上验证过。请勿提交本地 `config.json`、原始截图或运行日志。
