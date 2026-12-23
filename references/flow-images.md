# Google Flow 生图指南（浏览器）

2026-12-10 初版实测，2026-12-23 新版 UI 复测＋官方文档（support.google.com/flow）复核。实测与官文不一致处以实测为准，文中标注「实测」/「官文」。

## Contents

- [Browser Access](#browser-access)
- [标准模式生图（实测流程）](#标准模式生图实测流程)
- [下载（实测）](#下载实测)
- [编辑详情页工具](#编辑详情页工具)
- [官方功能摘要](#官方功能摘要)
- [模型、限额与积分](#模型限额与积分)

## Browser Access

- **Tool priority**: use `ego-browser` when available — it reuses the user's authenticated session and provides `handOff`, download capture and `saveAs`. Otherwise use any browser automation tool the agent has (Playwright, Chrome DevTools MCP, etc.); if none is usable, hand the steps to the user for manual operation in their own browser (same buttons below; for download the user clicks 「原始大小」 and reports the saved file path). All steps below are tool-agnostic; the API names used in code samples (`page.*`, `waitForEvent("download")`, `saveAs`, `handOff`) follow ego-browser v2.3.1 (Playwright-like but not identical — do not assume Playwright-only helpers such as `locator()`); map them to the current tool's equivalents.
- Pause immediately and ask the user to complete sign-in, account selection, or any CAPTCHA/human verification directly in the browser window. 门槛：须 18+ 已验证、须在支持地区（VPN 不能绕）；不要绕过验证。
- 入口（实测 2026-12-23）：`https://labs.google/flow` 重定向到 `https://flow.google.com/`；首页已改版：顶部直接有提示框「制作广告、短片、情绪板」，下方是「快速流程 / 项目 / 学院」标签与项目网格；切到「项目」标签点「新建项目」（`+ New project`）进入项目页。界面语言随账号，实测为中文，本指南的按钮名写中文、括号内为语义/英文原名。
- 每步读页面状态再动作，不硬编码 CSS 选择器；用可访问名称、角色、可见文字定位。页面是画布型（canvas）编辑页时，DOM 文本可能有限，计数辅以对象检测按钮。
- 截图前先走 `screenshotStable()`（见下方）：等导航稳定再截、失败重试有上限；不要裸调 `page.screenshot()` 后无限重试。

### 截图稳定化（实测缓解）

实测（2026-12-10）Flow 页 `Page.captureScreenshot` 多次 15 秒超时，报错为 `EGO_PAGE_UNRESPONSIVE`／主框架导航未提交期间截图无应答；超时后 ego 会停掉那次未提交导航、页面恢复应答，所以「先等稳定、失败重试」有效。ego 官方指引同样只建议重试至多一次，这里放宽到 3 次（每次失败后导航已被停掉，重试落在当前文档上）并递增退避：

```js
async function screenshotStable(page, path) {
  const settle = async () => {
    try { await page.waitForLoadState(); } catch {}
    try {
      await page.waitForFunction(() => document.readyState === "complete");
    } catch {}
  };
  await settle();
  let lastErr;
  for (let attempt = 1; attempt <= 3; attempt++) {
    try {
      return await page.screenshot({ path });
    } catch (e) {
      lastErr = e;
      if (!/EGO_PAGE_UNRESPONSIVE|PageUnresponsiveError|captureScreenshot/.test(String(e))) throw e;
      await page.waitForTimeout(attempt * 2000);
      await settle();
    }
  }
  throw lastErr; // 3 次仍失败：放弃截图，走快照/下载文件判读，不要继续耗在此页
}
```

要点：`waitForLoadState()` 默认等 `load`；不要等 `networkidle`——Flow 有持续轮询，可能永不空闲。非截图类错误（路径、元素问题）不重试，直接抛出。代码按 ego-browser（Playwright 相近）API 书写；其他工具按同思路适配（稳定等待＋最多重试 3 次）。工具不支持截图时跳过截图，判读以落盘下载文件为准。

## 标准模式生图（实测流程）

1. 首页「项目」标签点「新建项目」（`+ New project`），进入项目页。新建项目默认命名为日期时间，可在页首文本框改名。
2. **先关 Flow 智能体（实测 2026-12-23）**：新建项目默认开启「Flow 智能体」（底部开关 `aria-pressed="true"`、图标 `spark`），此时提示框占位「描述目标」/「接下来做什么？」，底栏只有「智能体设置」齿轮（`settings_2`）、「Flow 智能体」与「开始生成」，**没有「设置触发器」**。点「Flow 智能体」关闭它（图标变 `spark_off`、`aria-pressed="false"`）后，标准提示框「您希望创作什么？」和「设置触发器」胶囊（显示当前模型如 `🍌 Nano Banana 3`、比例图标与数量如 `x2`）才会出现，右侧是「开始生成」按钮。**自动化走标准模式，必须保持智能体关闭。** 齿轮「智能体设置」打开的是 Agent 设置（生成前确认 始终/永不、图片/视频默认设置、记忆），不是生成设置。
3. 点「设置触发器」胶囊打开设置面板，逐项核对/设置（实测 2026-12-23 面板项，默认 `图片 / 1:1 / Nano Banana 3 / 2K / 高 / x2`）：
   - 模式：单选「图片 / 视频」——生图必须停在「图片」。
   - 宽高比：下拉，默认 `1:1`，按清单选。
   - 模型系列：下拉选模型（如 Nano Banana 3）。
   - 图片分辨率：单选 `1K / 2K`。
   - 思考等级：单选 低/中/高/深入透彻——统一选「高」。
   - 输出数量：单选 `x1 / x2 / x3 / x4`。
   - 面板底部积分提示：实测图片模式显示「生成将消耗 0 个点数」。若不是 0，可能已切到视频，立即停下核对模式，不要点生成。
   设置选择口径（面板是唯一事实源，下拉实际选项与官文不一致时以面板为准）：
   - 模型统一用 Nano Banana 3（原生 1K/2K、最多 14 张参考图、Styles、对象级 Extract 仅此模型），不要在 NB 2.1/2 Lite 间分档选型。NB3 当日限额耗尽就停手报告（NB3 2K 限额较低，如 Plus/Pro 75/天），不自动降级到其他模型续跑——降级只在用户当次明确要求时才做。Nano Banana Pro 已于 2026-12-22 退役，不用。
   - 画面比例：统一默认 `1:1`，不按用途预设其他比例。仅当用户当次明确指定特殊比例（如横版封面、竖版）时才改档：先确认面板下拉实际提供该档（官文未枚举图片可选比例，不要凭记忆假定必有），没有就不改、停下报告。生成后用 `check_image.py --expect-ratio` 校落盘尺寸，比例不符即判不通过。
   - 分辨率：交付成片选 2K 原生档；草稿/快速试错可选 1K（NB3 的 1K 每日限额高于 2K，如 Plus/Pro 150/天对 75/天）。无订阅账号 NB3 原生 2K 官文标注 Not available，只能 1K（20/天），如实报告，不要用 4K/8K 放大升级项充当原生分辨率。下载选「原始大小」。
   - 思考等级：统一选「高」（面板四档：低/中/高/深入透彻；官文未说明其语义，此为本 skill 的统一口径，不再按难度逐次调整）。
   - 输出数量可配置：按次写临时脚本时把常量 `COUNT` 放脚本顶部（面板单选 x1–x4），未指定时默认 `x2`（面板默认，一次多张、挑最好的一张是本 skill 的常规用法，不必逐次声明）；每张都计 NB3 当日限额，批量前先确认当期额度。一次多张时，先在项目页看图块预选最好的一张（最多留一张备选），只下载选中图——每张下「原始大小」都要服务端按 2K 重出图（分钟级），未选中的不要逐张下载。
4. 关闭面板，在提示框输入提示词：把计数、文字拼写、禁用元素写进句子。例（实测验证提示词）：`A ceramic teapot on a wooden table, product photography, exactly three oranges beside it, plain light background, soft window light, no text, no people`
5. 点「开始生成」。生成通常约半分钟到一分钟（实测约 25–40 秒出图块，进度曾见 `80%`）；轮询口径：生成后先等约 15 秒，再每 10–15 秒查一次页面文本/图块自然尺寸，总上限约 2 分钟，不要用固定长睡猜完成。图块出现且进度消失、左栏出现「图片」媒体项才算完成；到上限仍无图块，先刷新页面确认是否已生成未显示（官文：刷新可恢复未出现的生成），仍无再判失败。
6. 点开图块进入编辑详情页做修改或下载，路径见下节。悬停图块出现工具条（收藏、重复使用提示、更多选项、标题），但「更多选项」点击可能被遮挡拦截（实测），以点开详情页为准。

批量变体、自动选模、多图编辑是 Agent 模式能力（提示框开「Flow 智能体」），结果存资产 stack；自动化优先标准模式，除非用户明确要求批量。官文：Agent 提问不计 Flow credits 但每个套餐有每日 query 限额；Agent 生成的媒体照常计限额/扣 credits，并自动存到当前项目。

## 下载（实测）

1. 点开生成图块进入编辑详情页 `/project/<projectId>/edit/<imageId>`，顶栏有返回、标题、信息、收藏、分享、移至回收站、**下载**、历史记录、完成。
2. 点下载按钮弹出分辨率菜单（实测）：
   - 「原始大小」项（如 `2K 原始大小 (2K)`）——选它下原生图。
   - `4K 已高清重塑` / `8K 已高清重塑` 后跟「升级」链接——是套餐升级项，点后跳账号升级页，不要误点。8K 仅网页＋Ultra＋源图原生 2K（官文）。
   - 官文路径：项目网格/历史面板悬停图 → More → Download → 选目标分辨率；官文并注明「已是某分辨率则该档不作为选项出现」。以实机菜单为准，落盘尺寸仍由 `check_image.py` 判定。
3. 浏览器侧有下载捕获能力时（ego-browser 的 `waitForEvent("download")` + `download.saveAs()`；其他工具用各自 API），先挂起 download 事件再点菜单项，同脚本内 `saveAs` 到绝对路径（ego-browser 的 download 临时文件在脚本结束时清理）；没有该能力时由用户在页面上点「原始大小」并告知下载路径，再对落盘文件跑 `check_image.py`。实测下载返回 blob URL，建议文件名形如 `Ceramic_teapot_with_three_oranges_461f6337.jpg`。
   - 下载慢的处理：点「原始大小」后服务端实际上按 2K 规格重新出图再下发，不是简单转码/打包，耗时分钟级且无确切时长（实测单次从点击到事件触发未单独计时）。因此不设固定短超时判失败：先挂起 `waitForEvent("download", { timeout: MAX_WAIT_MS })` 并点菜单项，在同一脚本里分段等待——每 `POLL_MS` 回读一次页面状态（文本/按钮是否仍在处理中），只要页面未回到空闲就继续等，总上限 `MAX_WAIT_MS`；页面回到空闲且仍无 download 事件，才算这次失败，回读菜单状态后重新挂起只重试 1 次。等待期间不要重复点击菜单项（会重复触发出图/刷新菜单状态）、不要结束脚本（临时文件在脚本结束时清理，提前结束等于丢文件）。轮询间隔与总上限是临时脚本顶部的两个常量、按次可改，默认值：`POLL_MS = 20_000`、`MAX_WAIT_MS = 600_000`；分段等待用 `Promise.race([dlPromise, page.waitForTimeout(POLL_MS)])` 循环实现，`dlPromise` 只挂起一次。
4. 落盘后用 `scripts/check_image.py` 验：魔数定格式、扩展名与字节一致、尺寸符合比例/分辨率档（实测选 `1:1`、菜单原始大小 2K，实测落盘为 2048×2048 JPEG）。扩展名与字节不符时以字节为准改名，不要改字节。

注：生成面板分辨率选 `1K` 时下载菜单的「原始大小」标注可能仍为原生档（实测如此）；以菜单实际标注与落盘尺寸为准，不凭记忆推断。

## 编辑详情页工具

实测页结构：画布大图（canvas）＋左侧工具钮「选择」（web_traffic 图标）/「剪裁」，下方「修改」（Edit）与「添加动画效果」；右侧历史记录面板（含每次生成提示词与缩略图、「重复使用提示」按钮）。

- **对象选择/修改（官文）**：悬停图自动检测离散物体，可点选或拉框；浮动菜单可选 Edit / Extract / Color / Remove；首对象外最多再选 4 个，最后点 Apply 1 / N changes；所有 eligible edits 在一个模型回合处理完（避免多轮劣化、省每日额度）。Extract 与 Remove background 立即执行、不参与多选批量，且计入 NB3 当日限额（即使提示框选了别的模型）。实测详情页画布上物体已生成按钮（如 Teapot、Orange 各一个，计数可据此辅助核对），顶部曾显示「正在检测对象」。
- **局部重绘（「选择」工具，实测 2026-12-16，NB3）**：左侧工具栏点「选择」（`aria-label="选择"`，激活时 `aria-pressed="true"`）→ 画布出现对象段框（`.segment-box`，如 Girl/Hair/Umbrella 等）→ 点目标段 → 底部出现「请描述对<段>进行的更改」输入框 → 填一句短提示（如「两只触手耳饰缩小一半，其余不变。」；提示要短，长篇堆约束容易改坏别处）→ 按 Enter 提交（实测点箭头按钮无效）→ 等约 10–40 秒底部出现「应用 N 项更改」，点应用 → 回项目页确认出现新版本（V2 徽章、新 `data-media-id`）；没出现就重新提交一次并稍等再刷新。结果只重绘所选段，实测改动像素集中在很小的 bbox（可用像素差测出）。
- **取新版本原图（实测）**：项目页顶部下载或点 tile 下载可能给旧版（V1）。进新版本的 edit 页（`/project/<projectId>/edit/<mediaId>`），用 `performance.getEntriesByType("resource")` 收集 `/asb/` URL、去掉 `=s…` 后缀得 base，逐个 `await fetch(base + "=s0", { credentials: "include" })`，取原生尺寸最大的那份（2K 档实测 2496×1664）。
- **页面定位与弹层（实测）**：编辑页/项目页布局会变，控件按 `aria-label`/innerText 定位，不硬编码 CSS 选择器；上传入口在顶部「添加媒体菜单 → 上传」（`waitForFileChooser` + `setFiles`，路径必须是脚本字面量绝对路径），上传后小编权对话框点同意；新 taskSpace 首次进 Flow 有引导/隐私弹层，先关再操作。
- **剪裁（Crop）**：悬停左侧剪裁钮（官文路径）。
- **添加动画效果**：把 still 转视频的入口，属于视频路径，谨慎点（视频计积分）。
- **历史记录**：留版本＋提示词；「重复使用提示」把旧提示词回填。旧版资产要重新当 ingredient 用须先在图上 `More → Save to projects`（官文）；悬停图 `More → Add to prompt` 可把图加回提示框（官文）。

官方修改能力摘要（官文，本文未逐项实测，用前先看页面实况）：

- Extract → Remove background：原位透明抠图，仅 Nano Banana 3；立即执行，不参与多选批量，计入 NB3 当日限额。
- Extract → Extract：提取为全画布透明 PNG，仅 Nano Banana 3；同样立即执行、不参与批量、计入 NB3 限额。
- Color：支持 `#HEX`、色板或吸管改色，保留阴影/纹理/光照。
- Remove：按透视/光照/纹理补背景移除物体。
- Styles：`@样式名` 引用样式。Crop、自动物体检测多物体修改见上。
- 直出透明（此前实测，非当前官文）：提示词写 `transparent background` 曾实测可直出；官文现在只记 Extract 两条路径。直出后仍须落盘用 `check_image.py --expect-alpha` 验真 alpha，无 alpha 就回退 Extract。

## 官方功能摘要（引用/角色/素材）

- **引用图（ingredient）四种加入方式（官文）**：拖入文件、`@资产名`、底部 Add、Add→Upload media。
- **角色与自己（官文）**：`@角色名` 引用角色，`@me` 引用自己照片；角色在 Characters 页维护（脸/服装/声音打包，至少 1 张图）。
- **Collections（官文）**：可嵌套建夹，可整夹下载；项目网格悬停集合有「下载集合」。
- **Flow Tools（官文，新功能）**：Tools 标签下的 Image Extract（拆成最多 6 层透明 PNG）、SVG Editor（矢量 SVG 或扁平 PNG）等仅 Plus/Pro/Ultra 可用；每日调用限额：Image Extract Plus/Pro 30/天、Ultra 120/天；SVG Editor Plus/Pro 15/天、Ultra 60/天。官文：经 Tools 生成的媒体会消耗 Flow credits（可能出现警示横幅）；创建自定义工具需 Plus/Pro/Ultra。本 skill 标准生图不走 Tools。
- **Flow 智能体（官文）**：Agent 开启时提示框变样，关闭后回到标准提示框；Agent 自动选模、可批量变体、有每日 query 限额（提问不计 credits），生成媒体照常计限额/扣 credits。Agent 开启时的「智能体设置」齿轮里可设「生成前确认 始终/永不」「图片/视频默认设置」「记忆/指令」。
- **项目设置（官文，顶部工具栏「设置」）**：Grid/Batch 视图、Grid size、Sound on hover、Return silent videos、Show tile details、Clear prompt on submit；与生图设置无关。
- 上传的图不能放大；修改/放大能力以页面实际提供的挡位为准。

## 模型、限额与积分

官文结论（来源：support.google.com/flow）：

- 模型：Nano Banana 3（原生 1K/2K、最多 14 张参考图、Styles）；Nano Banana Pro 已于 2026-12-22 退役；NB2.1 与 2 Lite 共享合并每日池。
- 生图限额（官文 2026-12-23，按套餐、按模型每日）：无订阅 NB3 原生 1K 20/天、原生 2K 不可用，NB2 合并池 400/天；Plus/Pro NB3 1K 150/天、2K 75/天，NB2 合并池 1,000/天；Ultra NB3 1K 600/天、2K 300/天，NB2 合并池 1,000/天。放大另计：2K 放大 200/500/500（无订阅/Plus&Pro/Ultra）、4K 放大仅 Ultra 200/天、8K 放大仅 Ultra 且源图须为原生 2K 50/天。每日限额自该模型（或共享池）首次生成起 24 小时重置，失败/安全拦截不计数；另有短时速率限制。
- 积分纪律：图片生成/放大当前 0 积分；视频才扣积分（生成开始即扣、失败/拦截 1 小时内退回；人人每日 50 Flow credits＋套餐月池）。官文提示以提示框设置里显示的最新消耗为准；生图前仍须核对模式为 Image 且面板显示「0 个点数」；Tools 生成的媒体可能消耗 credits，勿从工具入口生图。
- 水印：所有输出带 SynthID 隐形水印；可见水印开关在头像下拉菜单「Visible watermarking」，印度/韩国/越南的非 Google One AI Ultra 20x 用户强制显示。

## Gotchas

- 截图在 Flow 页实测多次 15 秒超时（`Page.captureScreenshot`，主框架导航未提交期间无应答）：截图一律走 `screenshotStable()`（等 `load`/`readyState complete` 后截、最多重试 3 次递增退避）；3 次仍失败就放弃截图，改走快照＋下载文件判读，不要把验图押在浏览器截图上，对象检测按钮仅作计数辅助。
- cookie 横幅（Agree/No thanks）可能挡住首页按钮，先关横幅再找「新建项目」。
- 焦点的提示框是 rich-text 文本框，`fill` 不稳时点入后键入并回读页面文本确认提示词完整再点生成。
- 生成等待看进度/图块状态轮询；页面文案「Google Flow 可能会出错，请注意核查」是常驻提示，不代表本次生成失败。
