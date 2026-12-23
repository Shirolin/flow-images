# Flow Images

简体中文 | [English](README.md)

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![Tests](https://github.com/Shirolin/flow-images/actions/workflows/tests.yml/badge.svg)](https://github.com/Shirolin/flow-images/actions/workflows/tests.yml)

一个 **Agent Skill**：通过驱动用户已登录的浏览器，在 **Google Flow**（[labs.google/flow](https://labs.google/flow) → `flow.google.com`）里生成静态图 —— 标准模式提示词（Nano Banana 3）、逐图可核查清单 QA、原始大小（原生 2K）下载，以及确定性的本地校验。

结构参考 [`flowmusic-sfx-scoring`](https://github.com/Shirolin/flowmusic-sfx-scoring)；**不使用** Flow 图片 API。

## 生成样例

<img src="assets/sample-teapot-2k.jpg" alt="浅橡木桌上的白色陶瓷茶壶，右侧正好三个橙子" width="480">

2026-12-23 通过 Flow 标准提示词面板生成：

| 项目 | 值 |
| --- | --- |
| 模型 | Nano Banana 3 |
| 模式 | 标准模式提示框（Flow 智能体已关闭） |
| 宽高比 | 1:1 |
| 分辨率 | 2K 原生 |
| 思考等级 | 高 |
| 输出数量 | x1 |
| 面板积分 | 0 |
| 落盘文件 | `2048×2048` JPEG，1,969,392 字节 |
| 校验结果 | `ok: true`，`format: "jpeg"`，`alpha: false` |

提示词：

```text
A minimalist studio product photo of a white ceramic teapot on a light oak table, with exactly three oranges beside the teapot on its right, soft window light from the left, plain warm off-white background, natural shadows, no text, no people, no logos.
```

校验（在仓库根目录执行）：

```bash
python scripts/check_image.py assets/sample-teapot-2k.jpg --expect-ratio 1:1 --min-width 1024
```

```json
{"path": "assets\\sample-teapot-2k.jpg", "ok": true, "errors": [], "bytes": 1969392, "format": "jpeg", "extension": ".jpg", "alpha": false, "width": 2048, "height": 2048}
```

### 透明底贴纸（真实 alpha）

<img src="assets/sample-cat-sticker-2k.png" alt="微笑橘猫头贴纸，头顶绿叶，粗白贴纸描边" width="360">

2026-12-23 用同一个标准提示词面板生成；背景为真实 PNG 透明（以落盘文件验证，不看页面预览）：

| 项目 | 值 |
| --- | --- |
| 模型 | Nano Banana 3 |
| 模式 | 标准模式提示框（Flow 智能体已关闭） |
| 宽高比 | 1:1 |
| 分辨率 | 2K 原生 |
| 思考等级 | 高 |
| 输出数量 | x1 |
| 面板积分 | 0 |
| 落盘文件 | `2048×2048` PNG（RGBA），5,460,664 字节 |
| 透明通道 | 57.3% 像素 `alpha = 0`，41.2% `alpha = 255`，边缘抗锯齿 |
| 校验结果 | `ok: true`，`format: "png"`，`alpha: true` |

提示词：

```text
A die-cut sticker of a cute smiling orange tabby cat head with a small green leaf on its head, bold white sticker outline, flat vector illustration, centered, transparent background, no text, no drop shadow, no people
```

校验：

```bash
python scripts/check_image.py assets/sample-cat-sticker-2k.png --expect-ratio 1:1 --expect-alpha --min-width 2048
```

```json
{"path": "assets\\sample-cat-sticker-2k.png", "ok": true, "errors": [], "bytes": 5460664, "format": "png", "extension": ".png", "alpha": true, "width": 2048, "height": 2048}
```

## 用途

需要产品图、插画或参考图，在 Google Flow 中生成并保存为经过校验的本地文件时使用。

不要用于视频生成、Flow Music 或基于 API/Playwright 的图片生成。

## 特性

- **Agent 驱动浏览器流程（[`SKILL.md`](SKILL.md) + [`references/flow-images.md`](references/flow-images.md)）**：需求清单 → 项目/设置核对 → 生成 → 看图判读 → 下载并校验。新建项目可能默认开启 Flow 智能体，skill 会先关闭它，让标准提示框和「设置触发器」出现。遇到登录、验证码一律交还用户，不绕过。
- **固定生成口径**：只用 Nano Banana 3（当日限额耗尽即停手报告，不自动降级其他模型）；宽高比默认 1:1（仅用户明确指定时才改）；思考等级统一「高」；输出数量可配置（默认 x2，一次多张挑最好）；成片 2K 原生、草稿可用 1K；生成前必须确认面板显示「生成将消耗 0 个点数」。
- **浏览器工具兼容**：优先 `ego-browser`（复用已登录会话，支持 `handOff`、下载捕获与 `saveAs`）；不可用时 Playwright、Chrome DevTools 等其他浏览器工具或用户手动操作也能走通流程。
- **截图稳定化**：Flow 页在主导航未提交期间 `Page.captureScreenshot` 多次超时；`screenshotStable()` 先等 `load`/`readyState complete`，最多重试 3 次并退避，仍失败则改用 DOM 快照＋落盘文件判读。
- **慢速下载处理**：下载菜单里的「原始大小」会在服务端按 2K 重新出图（分钟级、时长不定）——分段等待（`POLL_MS` 默认 20 秒、`MAX_WAIT_MS` 默认 600 秒，按次写临时脚本时放在脚本顶部），期间不重复点击菜单、不提前结束脚本（ego-browser 等工具会在脚本结束时清理临时下载文件）。
- **确定性本地校验（[`scripts/check_image.py`](scripts/check_image.py)）**：仅用 Python 标准库；按魔数判断格式（不看文件名）、要求文件结构完整（PNG chunk CRC 校验到 IEND、JPEG 到 EOI、GIF 到 trailer、WebP RIFF/chunk 尺寸吻合）且头部尺寸可解析为正数，支持 `--expect-ratio` / `--min-width` / `--min-height`、`--expect-alpha`（要求真实 alpha 通道：PNG color type 4/6 或 tRNS、WebP VP8X/VP8L alpha 标志、GIF 图形控制扩展（GCE）透明标志）以及 `--rename-to` 去重改名（仅在其它检查通过时执行）。直出透明图必须落盘校验，不凭页面预览判断。
- **已同步 2026-12-23 新 UI 与官方文档**：适配改版首页、Agent 默认状态、三个设置入口（提示框 `设置触发器` / Agent `智能体设置` / 项目 `设置`）、最新限额表、仅记载 Extract 的透明路径、退役的 Nano Banana Pro，以及 Flow Tools 消耗积分的警示。

## 工作流程

1. **定义可核查需求清单** —— 主体、构图、宽高比、文字拼写（无文字也写明）、精确物体数量、禁用元素；需要透明底时加入「透明背景」（落盘后须 `--expect-alpha` 验真）。
2. **新建项目并核对生成设置** —— 关闭 Flow 智能体，打开「设置触发器」，确认模式为图片、模型 Nano Banana 3、比例、分辨率、输出数量，且面板显示「生成将消耗 0 个点数」。
3. **提交生成** —— 把数量、拼写和禁用元素写进提示词（如 `exactly three oranges`、`no text, no people`），点击「开始生成」并轮询直到图块出现。
4. **看图判读** —— 一次多张时先预选最好的，点进编辑详情页，对照落盘文件逐条核对清单；不达标改提示词重生（注意每日限额）。
5. **下载与本地校验** —— 下载菜单选「原始大小」（原生 2K），不要点 4K/8K 升级项；分段等待下载完成后运行 `scripts/check_image.py`。

## 环境要求

- 已登录 Google Flow 的浏览器会话（18+、支持地区；VPN 不能绕过地区检查）
- 浏览器自动化工具：优先 `ego-browser`（复用登录会话、下载捕获、`handOff`）；其他浏览器工具（Playwright、Chrome DevTools）或用户手动操作亦可
- Python 3.10+（运行 `scripts/check_image.py`，仅标准库）

## 安装

### 作为 Agent Skill

把本仓库复制或软链到 agent 的 skills 目录，例如 `~/.claude/skills/flow-images` 或项目的 `.agents/skills/flow-images`。Agent 会自动发现 `SKILL.md`、`references/` 和 `scripts/check_image.py`。

### 通过 magpie

在 magpie 的 Library 中安装 `Shirolin/flow-images`（path `.`）。库源配置为：

```json
{"kind": "github", "repo": "Shirolin/flow-images", "path": "."}
```

仓库更新后，magpie 管理的安装可用以下命令拉取新版：

```bash
magpie library skill update flow-images
```

## 仓库结构

```text
flow-images/
├── SKILL.md                      # Agent Skill 定义与 5 步工作流
├── references/
│   └── flow-images.md            # 实测浏览器步骤、screenshotStable()、下载等待、官文摘要、限额/积分
├── scripts/
│   └── check_image.py            # 本地图片校验（格式/尺寸/透明通道，去重改名）
├── assets/
│   ├── sample-teapot-2k.jpg      # 已校验的生成样例（Nano Banana 3，1:1，2K 原生）
│   └── sample-cat-sticker-2k.png # 已校验的透明底贴纸样例（2K PNG，真实 alpha）
├── tests/
│   └── test_check_image.py       # 校验脚本的 unittest 测试（头部解析 + CLI）
├── evals/
│   └── evals.json                # 触发与任务评估用例
├── .github/
│   ├── workflows/
│   │   └── tests.yml             # CI：Python 3.10–3.14 + Windows 跑 unittest，校验样例资产
│   ├── dependabot.yml            # 每周更新 GitHub Actions
│   └── ISSUE_TEMPLATE/
│       └── bug_report.yml        # Bug 反馈表单
├── README.md                     # English README
├── README_zh.md                  # 简体中文 README
├── CONTRIBUTING.md               # 贡献指南
├── LICENSE                       # MIT
├── .gitattributes                # 统一 LF；图片保持二进制
└── .gitignore
```

## 校验脚本用法

`scripts/check_image.py` 对已下载文件做确定性校验，输出一行 JSON。

```bash
# 基础 1:1 2K 校验
python scripts/check_image.py out/teapot.jpg --expect-ratio 1:1 --min-width 1024

# 透明底交付：要求真实 alpha 通道
python scripts/check_image.py out/sticker.png --expect-ratio 1:1 --expect-alpha

# 改名为规范基名（去重，扩展名以魔数判定为准）
python scripts/check_image.py out/raw.jpg --rename-to teapot-2k
```

| 选项 | 含义 |
| --- | --- |
| `--expect-ratio 1:1` | 精确的最简宽高比 |
| `--min-width N` / `--min-height N` | 最小像素尺寸 |
| `--expect-alpha` | 要求 alpha 通道；JPEG 必然失败 |
| `--rename-to NAME` | 改名为指定基名（去重，扩展名以检测格式为准；仅在其它检查通过时执行） |

退出码 `0` 表示所有要求的检查均通过，`1` 表示校验失败，`2` 表示用法或文件 I/O 错误（文件不存在、不可读或改名失败）。JSON 包含 `ok`、`errors`、`bytes`、`format`、`extension`、`alpha`、`width`、`height`（`path` 使用宿主机路径分隔符）。

## 限额、积分与水印

Google Flow 官方文档，核查日期 2026-12-23：

| 套餐 | Nano Banana 3 原生 1K | Nano Banana 3 原生 2K | Nano Banana 2.1 + 2 Lite（共享） |
| --- | --- | --- | --- |
| 无订阅 | 20 / 天 | 不可用 | 400 / 天 |
| Google AI Plus & Pro | 150 / 天 | 75 / 天 | 1,000 / 天 |
| Google AI Ultra | 600 / 天 | 300 / 天 | 1,000 / 天 |

- **积分**：图片生成与放大当前消耗 **0 积分**；视频才消耗积分（生成开始即扣，失败或被拦截 1 小时内退回）。生成前务必在提示框设置中确认「生成将消耗 0 个点数」。
- **放大**：单独计数 —— 2K 放大 200 / 500 / 500 每天（无订阅 / Plus & Pro / Ultra）；4K 放大仅 Ultra（200 / 天）；8K 放大仅 Ultra 且要求原生 2K 源图（50 / 天）。实际尺寸以校验脚本对落盘文件的检测为准。
- **重置**：每日限额自该模型（或共享池）首次生成起 24 小时后重置；失败或被安全拦截的生成不计数。
- **Nano Banana Pro** 已于 2026-12-22 退役，本 skill 不使用。
- **Flow Tools**（Image Extract / SVG Editor）仅订阅用户可用，有独立每日调用限额，且经 Tools 生成的媒体会消耗 Flow 积分 —— 本 skill 不使用。
- **水印**：所有输出带不可见 SynthID 水印。可见水印开关在头像下拉菜单「Visible watermarking」；印度、韩国、越南的非 Ultra 20x 用户强制显示。

## 限制

- 自动流程遇到登录、选号、CAPTCHA 或任何人机验证即停手，交还用户操作。
- Flow 界面文案随账号语言变化；skill 按可访问名称/语义定位控件，不硬编码 CSS 选择器；文档中的按钮名为测试时观察到的中文界面。
- 本 skill 不点 4K/8K 升级链接，也不在视频模式下生成。

## 运行测试

使用 Python 内置的 `unittest` 运行测试：

```bash
python -m unittest discover -s tests -q
```

## 参与贡献

欢迎提交 Issue 或 Pull Request！贡献前请先阅读 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 开源协议

本项目基于 **MIT License** 协议开源，完整条款请见 [LICENSE](LICENSE)。
