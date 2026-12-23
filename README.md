# Flow Images

[简体中文](README.md) | English

An **Agent Skill** for generating still images with **Google Flow** ([labs.google/flow](https://labs.google/flow) → `flow.google.com`) by driving the user's authenticated browser — standard-mode prompting with Nano Banana 3, a per-image checklist QA pass, original-size (native 2K) download, and deterministic local verification. Structurally modeled on [`flowmusic-sfx-scoring`](https://github.com/Shirolin/flowmusic-sfx-scoring); does **not** use the Flow image API.

## Purpose

Use when you need product shots, illustrations, or reference images generated in Google Flow and saved as verified local files. Do NOT use for video generation, Flow Music, or API/Playwright-based image generation.

## Features

- **Agent-driven browser flow (`SKILL.md` + `references/flow-images.md`)**: demand checklist → project/settings check → generate → visual judgement → download & verify. New projects open with Flow 智能体 (Agent) on; the skill turns it off so the standard prompt box and 设置触发器 appear. Login/CAPTCHA walls hand control back to the user; nothing bypasses them.
- **Fixed generation defaults**: Nano Banana 3 only (no auto-downgrade when the daily quota runs out), 1:1 aspect ratio (change only when explicitly requested), thinking level 「高」, output count `COUNT` configurable (default x2 — generate several, keep the best), 2K native for deliverables / 1K for drafts, image mode confirmed at **0 credits** before generating.
- **Screenshot stability helper**: Flow pages repeatedly timed out on `Page.captureScreenshot` (main-frame navigation not yet committed); `screenshotStable()` waits for load/`readyState complete` and retries at most 3 times with backoff, then falls back to DOM snapshots + the downloaded file.
- **Slow-download handling**: 「原始大小」 re-renders at 2K server-side (minutes, unbounded) — segmented waiting (`POLL_MS` default 20 s, `MAX_WAIT_MS` default 600 s, both script-top constants), never re-clicking the menu, never exiting the script early (ego-browser and similar tools clean their temp download at script end).
- **Deterministic image check (`scripts/check_image.py`)**: stdlib-only; format from magic bytes (not filename), header dimensions, `--expect-ratio` / `--min-width`, and `--expect-alpha` requiring a real alpha channel (PNG color type 4/6, WebP VP8X alpha flag, GIF transparent-color flag) — direct transparent output must be verified on disk, never judged from the page preview.

## Requirements

- Browser access with an authenticated Google Flow session (18+, supported region; VPN cannot bypass region checks)
- Browser automation: `ego-browser` preferred (logged-in session reuse, download capture, `handOff`); any other browser tool (Playwright, Chrome DevTools) works, and steps can be completed manually in the user's browser
- Python 3.10+ for `scripts/check_image.py` (standard library only)

## Repository Structure

```text
flow-images/
├── LICENSE                       # MIT
├── SKILL.md                      # Agent Skill definition & 5-step workflow
├── references/
│   └── flow-images.md            # Field-tested browser steps, screenshotStable(), download waiting, official-doc summary, quotas/credits
└── scripts/
    └── check_image.py            # Local image verification (format/size/alpha, deduped rename)
```

## Source & Installation (magpie)

- **Source of truth**: this repository — local `D:\Project\my-agent-skills\flow-images\`, GitHub [`Shirolin/flow-images`](https://github.com/Shirolin/flow-images). Edit here, commit, and push; never hand-edit installed copies.
- **Installed via magpie** as a global skill: library copy at `~/.config/magpie/library/skills/flow-images/` (cloned from this repo), registry entry in `~/.config/magpie/library.json` with `source: {"kind":"github","repo":"Shirolin/flow-images","path":"."}` and 13 agents (`agy, alma, antigravity, claude, claude-desktop, claude@wsl:Ubuntu, codex, codex@wsl:Ubuntu, cursor, dsh, omp, omp@wsl:Ubuntu, opencode, pi`); discovery symlink `~/.claude/skills/magpie-skills/.skills/flow-images` and the `commands/flow-images.md` entry shell are written by `magpie library sync` — do not edit them by hand.
- **Update**: after pushing here, run `magpie library skill update flow-images` to pull the library copy from GitHub.

## Notes on quotas & credits (official docs, 2026-12-10)

- Image generation/upscaling currently costs **0 credits**; only video consumes credits (generation starts = deduction, failures/blocks refund within 1 hour) — always confirm the 「0 个点数」 indicator before generating.
- Image quotas are per-plan, per-model daily (official, 2026-12-23: no-subscription NB3 1K 20/day, native 2K unavailable; Plus/Pro NB3 1K 150/day, 2K 75/day; Ultra NB3 1K 600/day, 2K 300/day; NB2.1 + 2 Lite shared 400/1000/1000; upscales counted separately); the window resets 24 h from first generation and failures don't count. Nano Banana Pro retired 2026-12-22 — this skill does not use it. Flow Tools (Image Extract / SVG Editor) are subscription-only and media generated through Tools consumes credits — not used here.
- Output carries a SynthID invisible watermark; the visible watermark toggle is under the profile menu (「Visible watermarking」) and is forced in India, South Korea, and Vietnam for non-Ultra 20x users.

## License

[MIT](LICENSE)
