---
name: flow-images
description: "Generate still images with Google Flow (labs.google/flow) image models such as Nano Banana 3 via an agent-driven browser: standard-mode prompting, per-image checklist QA, and original-size download. Use when creating product shots, illustrations, or reference images in Flow. Do NOT use for video generation, Flow Music, or API/Playwright-based image generation."
compatibility: Requires browser access with an authenticated Google Flow session (18+, supported region; ego-browser preferred, but any browser tool or manual browser operation also works), Python 3.10+ for the local image checker.
metadata:
  author: flow-images
  version: "1.4.0"
---

# Google Flow 生图（浏览器）

在 Google Flow 里用标准模式生成静态图：先把需求拆成可核查清单，再生成、看图判读、下载落盘并做本地校验。不走 API/MCP/Playwright（那是另一套已完成的社区方案），本 skill 是 agent 驱动浏览器的人肉流程。

## Workflow

1. **定义需求清单**
   - 把用户需求拆成逐条可判定的项：主体、构图、比例、文字拼写（无文字即写「无文字」）、物体计数（精确数量写明）、禁用元素；需要透明底时把「透明背景」列为一项（落盘后须以 `--expect-alpha` 验真 alpha，不看页面预览判断）。
   - Completion criterion: 清单每条都能在成图上直接判「通过/不通过」，没有「有 AI 味」这类不可判定标准。

2. **建项目并核对生成设置**
   - 浏览器步骤先读 [`references/flow-images.md`](references/flow-images.md)；遇登录、选号、CAPTCHA/人机验证立即停手，把窗口交给用户，不绕过。
   - 浏览器工具优先级：优先 `ego-browser`（复用已登录会话、支持 `handOff`/下载捕获）；不可用就换当前环境可用的浏览器工具（Playwright、Chrome DevTools 等），再不行由用户手动操作；流程与判据不变。
   - 新建项目默认开启「Flow 智能体」（实测 2026-12-23）：先在提示框底部关闭该开关，标准模式提示框（「您希望创作什么？」）与「设置触发器」才会出现；齿轮「智能体设置」是 Agent 设置，不是生成设置。
   - 点提示框的「设置触发器」胶囊（显示模型/比例/数量），逐项核对并设置：模式＝图片（不是视频）、模型、宽高比、分辨率（1K/2K）、输出数量；确认面板显示「生成将消耗 0 个点数」。
   - 设置口径：模型统一 Nano Banana 3（当日限额耗尽停手报告，不自动降级其他模型；NB Pro 已于 2026-12-22 退役，不用）；比例统一默认 1:1（特殊比例仅用户当次明确指定时才改，改档以面板实况为准）；成片用 2K 原生、草稿可用 1K（无订阅账号 NB3 原生 2K 不可用，只能 1K，如实报告，不点 4K/8K 升级项冒充）；思考等级统一选「高」；数量可配置（脚本顶部常量 `COUNT`，面板 x1–x4）：未指定时默认 x2（面板默认，一次多张挑最好），用户指定则按指定；每张都计 NB3 当日限额，批量生成前先确认额度够。细节见 references。
   - Completion criterion: 设置面板确认模式为图片、模型/比例/分辨率/数量与清单一致，且积分显示为 0（Flow 智能体已关闭）。

3. **提交生成**
   - 把清单写进提示词（计数、文字、禁用元素都写进句子，如 `exactly three oranges`、`no text, no people`），点「开始生成」，轮询进度直到生成完成（通常约半分钟到一分钟：先等约 15 秒，再每 10–15 秒查一次，总上限约 2 分钟；超时仍无图块先刷新页面确认，再判失败）；失败先看页面提示，不无界重试（生图有每日每模型限额，见 Gotchas）。
   - Completion criterion: 项目里出现生成图块且加载完成（自然尺寸大于 0），不是进度中状态。

4. **看图判读**
   - 一次出多张时，先在项目页看图块/缩略图按清单预选（见 references）：挑出最好的一张（最多再留一张备选），只下载选中的，不逐张下 2K 原图。
   - 点开图块进编辑详情页；下载后直接看落盘文件（浏览器截图只作辅助，且须走 references 的 `screenshotStable()`），按第 1 步清单逐条判读。详情页的对象检测按钮可辅助计数（如三个 Orange 分别成按钮）。
   - 「畸形手脚」只在画面应有人物、或提示词要求人物时才检；未要求人物不检。
   - 不达标就改提示词重生一轮，修改优先走详情页的修改/对象选择（见 references）；每重生一轮先想限额，不要无限刷。
   - Completion criterion: 清单逐条有通过结论；不通过项已改提示词重生或如实报告给用户。

5. **下载与本地校验**
   - 在编辑详情页点下载按钮，菜单选「原始大小」项（4K/8K 是升级项，不要点）；有下载捕获能力的工具（ego-browser 的 `waitForEvent("download")` + `saveAs`；其他工具用各自 API）先挂起 download 事件再点菜单项，同脚本内 `saveAs` 到目标路径；没有就把这一步交给用户在浏览器里点「原始大小」并告知下载路径；点「原始大小」实际按 2K 重新出图，分钟级耗时、时长不定——分段等待（间隔 `POLL_MS` 默认 20 秒、脚本顶部常量可按次改，回读页面状态，未空闲就继续，总上限默认 10 分钟），期间不重复点击、不提前结束脚本，页面空闲仍无事件才重试 1 次。
   - 用 [`scripts/check_image.py`](scripts/check_image.py) 验文件：格式魔数与扩展名一致、尺寸与所选比例/分辨率档相符、文件完整非空；需要改名时用脚本的去重命名（不覆盖已有文件）。
          # 需要透明底时追加 --expect-alpha（无真 alpha 通道判失败）
     ```bash
     python scripts/check_image.py out/teapot.jpg --expect-ratio 1:1 --min-width 1024
          # 需要透明底时追加 --expect-alpha（无真 alpha 通道判失败）
     ```
   - Completion criterion: `check_image.py` 退出 0，报告格式/尺寸与清单一致，落盘路径可复查。

## Gotchas

- **先确认是图片模式再生图**：视频才扣积分（人人每日 50 点＋套餐月池），生成开始即扣、失败/拦截 1 小时退回。生成前必须看到面板「0 个点数」字样；若误入视频模式，停下改回图片，不要点生成。
- **生图 0 积分但有每日限额**：按套餐、按模型每日计数（官文 2026-12-23：无订阅 Nano Banana 3 1K 20/天、原生 2K 不可用；Plus/Pro 1K 150/天、2K 75/天；Ultra 1K 600/天、2K 300/天；NB2.1 与 2 Lite 共享合并池 400/1000/1000；放大另计：2K 200/500/500、4K 仅 Ultra 200/天、8K 仅 Ultra 且限原生 2K 源 50/天，详见 references）。限额自首次生成起 24 小时重置，失败不计数。批量前先查模型与今日用量，不要无界重试。
- **登录与门槛停手**：须 18+ 已验证账号、在支持地区（VPN 不能绕）。登录、选号、验证码出现即停手交用户；ego-browser 下自动推进前先 `handOff`，其他工具同样交还控制权给用户。
- **截图须稳定化后再截、重试有上限**：实测（2026-12-10，ego-browser）Flow 页 `Page.captureScreenshot` 多次 15 秒超时，根因是主框架导航未提交期间截图无应答，超时后 ego 停掉该导航、页面恢复应答。截图一律走 references 的 `screenshotStable()`（等 `load`/`readyState complete` 后截，最多重试 3 次、退避递增）；3 次仍失败放弃截图，验图看下载落盘文件本身，计数辅以编辑页对象检测按钮。该函数用 ego-browser（Playwright 相近，但不完全等价）API：换用其他浏览器工具时按同思路适配；工具不支持截图或遇截图故障时直接跳过截图，判读以落盘文件为准。不要等 `networkidle`（Flow 持续轮询，可能永不空闲）。
- **下载入口以实机为准**：点图块进编辑详情页（`/project/<id>/edit/<id>`）点下载按钮，再选分辨率；首项「原始大小 (2K)」为原生尺寸，4K/8K「已高清重塑＋升级」会跳升级页。悬停图块的「更多选项」点击可能被遮挡拦截，走详情页更稳。
- **标准模式优先（先关 Agent）**：新项目默认开「Flow 智能体」（实测 2026-12-23），Agent 模式自动选模、可批量变体、有每日 query 限额；先点它关闭，才会出现「设置触发器」和「您希望创作什么？」。齿轮「智能体设置」只开 Agent 行为/默认设置/记忆面板，不是生成设置。
- **语言与入口**：`labs.google/flow` 实测重定向到 `flow.google.com`，界面语言随账号（实测中文）。按可访问名称/语义定位控件，不硬编码 CSS 选择器，不假设英文文案。
- **下载是 blob、格式看字节**：下载事件的建议文件名可能与目标扩展名不一致（实测建议名 `.jpg`、原生 2K 实测 2048×2048 JPEG）。落盘后用 `check_image.py` 以魔数定格式，扩展名与字节不符就以字节为准改名。
- **透明底须验真 alpha**：页内预览会把透明区伪装成白底/棋盘格，不能凭预览判断，落盘后用 `check_image.py --expect-alpha` 验 alpha 通道（PNG color type 4/6 等），无 alpha 或格式为 JPEG 即判不通过。官文现仅记载 NB3 的 Extract 路径：详情页 Extract → Remove background（原位透明）或 Extract（全画布透明 PNG）；两者立即执行、不参与多选批量，且计入 NB3 当日限额（即使提示框选了别的模型）。提示词 `transparent background` 直出属此前实测、非当前官文记载，试了仍须落盘验真，无 alpha 就回退 Extract。
- **水印**：输出带 SynthID 隐形水印；可见水印开关在头像下拉菜单「Visible watermarking」（官文），印度/韩国/越南的非 Ultra 20x 用户强制显示。交付需要无可见水印时先确认，不要事后承诺。
- **「工具 / Flow Tools」不是生图入口**：Tools（Image Extract 分 6 层透明 PNG、SVG Editor 等）仅 Plus/Pro/Ultra 可用（Image Extract 30/天、SVG Editor 15/天；Ultra 120/60），官文写明经 Tools 生成的媒体会消耗 Flow 积分并可能出现警示横幅；标准生图面板必须是 0 点数，不要从工具入口生成。
- **三个设置入口别混**：`设置触发器` 胶囊（标准模式生图设置，看 0 点数）、`智能体设置` 齿轮（仅 Agent 模式出现，Agent 行为/默认设置/记忆）、顶部工具栏 `设置`（项目视图 Grid/Batch、tile details、Clear prompt on submit 等）。
- **局部修改走「选择」工具，新版本原图单独取**：详情页点左侧「选择」→ 点画布上目标对象段 → 底部输入一句短提示 → 按 Enter 提交（点箭头按钮无效）→ 等「应用 N 项更改」出现后点应用，回项目页确认新版本（V2 徽章、新 data-media-id）。项目页/tile 下载可能给旧版，新版本原图要从新版本 edit 页的 `/asb/` 资源取。流程与取图代码见 [`references/flow-images.md`](references/flow-images.md#编辑详情页工具)。
