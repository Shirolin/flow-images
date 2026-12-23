# Flow Images

[简体中文](README_zh.md) | English

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![Tests](https://github.com/Shirolin/flow-images/actions/workflows/tests.yml/badge.svg)](https://github.com/Shirolin/flow-images/actions/workflows/tests.yml)

An **Agent Skill** for generating still images with **Google Flow** ([labs.google/flow](https://labs.google/flow) → `flow.google.com`) by driving the user's authenticated browser — standard-mode prompting with Nano Banana 3, a per-image checklist QA pass, original-size (native 2K) download, and deterministic local verification.

Structurally modeled on [`flowmusic-sfx-scoring`](https://github.com/Shirolin/flowmusic-sfx-scoring). This skill does **not** use the Flow image API.

## Sample Output

<img src="assets/sample-teapot-2k.jpg" alt="White ceramic teapot on a light oak table with exactly three oranges" width="480">

Generated on 2026-12-23 through the standard Flow prompt box:

| Setting | Value |
| --- | --- |
| Model | Nano Banana 3 |
| Mode | Standard prompt box (Flow 智能体 off) |
| Aspect ratio | 1:1 |
| Resolution | 2K native |
| Thinking level | 高 (High) |
| Output count | x1 |
| Credits shown | 0 |
| Downloaded file | `2048×2048` JPEG, 1,969,392 bytes |
| Checker result | `ok: true`, `format: "jpeg"`, `alpha: false` |

Prompt:

```text
A minimalist studio product photo of a white ceramic teapot on a light oak table, with exactly three oranges beside the teapot on its right, soft window light from the left, plain warm off-white background, natural shadows, no text, no people, no logos.
```

Verification (from this repository root):

```bash
python scripts/check_image.py assets/sample-teapot-2k.jpg --expect-ratio 1:1 --min-width 1024
```

```json
{"path": "assets\\sample-teapot-2k.jpg", "ok": true, "errors": [], "bytes": 1969392, "format": "jpeg", "extension": ".jpg", "alpha": false, "width": 2048, "height": 2048}
```

### Transparent sticker (real alpha)

<img src="assets/sample-cat-sticker-2k.png" alt="Cute orange tabby cat head sticker with a green leaf and white die-cut outline" width="360">

Generated on 2026-12-23 in the same standard prompt box; the background is real PNG transparency (verified from the file, not the page preview):

| Setting | Value |
| --- | --- |
| Model | Nano Banana 3 |
| Mode | Standard prompt box (Flow 智能体 off) |
| Aspect ratio | 1:1 |
| Resolution | 2K native |
| Thinking level | 高 (High) |
| Output count | x1 |
| Credits shown | 0 |
| Downloaded file | `2048×2048` PNG (RGBA), 5,460,664 bytes |
| Alpha check | 57.3% pixels `alpha = 0`, 41.2% `alpha = 255`, anti-aliased edges |
| Checker result | `ok: true`, `format: "png"`, `alpha: true` |

Prompt:

```text
A die-cut sticker of a cute smiling orange tabby cat head with a small green leaf on its head, bold white sticker outline, flat vector illustration, centered, transparent background, no text, no drop shadow, no people
```

Verification:

```bash
python scripts/check_image.py assets/sample-cat-sticker-2k.png --expect-ratio 1:1 --expect-alpha --min-width 2048
```

```json
{"path": "assets\\sample-cat-sticker-2k.png", "ok": true, "errors": [], "bytes": 5460664, "format": "png", "extension": ".png", "alpha": true, "width": 2048, "height": 2048}
```

## Purpose

Use when you need product shots, illustrations, or reference images generated in Google Flow and saved as verified local files.

Do **not** use for video generation, Flow Music, or API/Playwright-based image generation.

## Features

- **Agent-driven browser flow ([`SKILL.md`](SKILL.md) + [`references/flow-images.md`](references/flow-images.md))**: demand checklist → project/settings check → generate → visual judgement → download & verify. New projects may open with Flow 智能体 (Agent) on; the skill turns it off first so the standard prompt box and 「设置触发器」 appear. Login/CAPTCHA walls hand control back to the user — nothing bypasses them.
- **Fixed generation defaults**: Nano Banana 3 only (no auto-downgrade when the daily quota runs out), 1:1 aspect ratio (changed only when explicitly requested), thinking level 「高」, configurable output count (default `x2`, one run generates multiple variants to pick the best), 2K native for deliverables / 1K for drafts, image mode confirmed at **0 credits** before generating.
- **Browser-tool agnostic**: prefers `ego-browser` (reuses the logged-in session, provides `handOff`, download capture and `saveAs`), but any browser automation tool (Playwright, Chrome DevTools) or manual steps in the user's browser work too.
- **Screenshot stability helper**: Flow pages repeatedly timed out on `Page.captureScreenshot` while main-frame navigation was not yet committed; `screenshotStable()` waits for load/`readyState complete` and retries at most 3 times with backoff, then falls back to DOM snapshots + the downloaded file.
- **Slow-download handling**: 「原始大小」 re-renders at 2K server-side (minutes, unbounded) — segmented waiting (`POLL_MS` default 20 s, `MAX_WAIT_MS` default 600 s, both defined at the top of your per-run script), never re-clicking the menu, never exiting the script early (ego-browser and similar tools clean their temp download at script end).
- **Deterministic image check ([`scripts/check_image.py`](scripts/check_image.py))**: stdlib-only; detects format from magic bytes (not the filename), requires complete file structure (PNG chunks with CRCs through IEND, JPEG through EOI, GIF through trailer, WebP RIFF/chunk sizes) and parsable positive header dimensions, supports `--expect-ratio` / `--min-width` / `--min-height`, `--expect-alpha` requiring a real alpha channel (PNG color type 4/6 or tRNS, WebP VP8X/VP8L alpha flag, GIF Graphic Control Extension transparency flag), and `--rename-to` for deduplicated renaming (applied only when the other checks pass). Direct transparent output must be verified on disk, never judged from the page preview.
- **2026-12-23 UI & official-doc sync**: handles the new homepage, Agent mode default, three separate settings entries (prompt 设置触发器 / Agent 智能体设置 / project 设置), current quota table, Extract-only transparent paths, retired Nano Banana Pro, and Flow Tools credit warning.

## Workflow

1. **Define a checkable requirement checklist** — subject, composition, aspect ratio, text spelling (or "no text"), exact object counts, forbidden elements; add "transparent background" if needed (must be verified later with `--expect-alpha`).
2. **Create a project and verify generation settings** — turn Flow 智能体 off, open 「设置触发器」, confirm Image mode / Nano Banana 3 / ratio / resolution / output count and the 「生成将消耗 0 个点数」 indicator.
3. **Submit the prompt** — include counts, spellings and forbidden elements in the prompt itself (e.g. `exactly three oranges`, `no text, no people`), then wait for the generated tile.
4. **Judge by looking at the image** — select the best variant first, open the edit detail page, and verify each checklist item against the downloaded file; regenerate with an adjusted prompt if it fails.
5. **Download and verify locally** — pick 「原始大小」 (native 2K) in the download menu, never the 4K/8K upscale links; wait in segments; then run `scripts/check_image.py`.

## Requirements

- Browser access with an authenticated Google Flow session (18+, supported region; VPN cannot bypass region checks)
- Browser automation: `ego-browser` preferred (logged-in session reuse, download capture, `handOff`); any other browser tool (Playwright, Chrome DevTools) works, and steps can be completed manually in the user's browser
- Python 3.10+ for `scripts/check_image.py` (standard library only)

## Installation

### As an Agent Skill

Copy or symlink this repository into your agent's skills directory, for example `~/.claude/skills/flow-images` or your project's `.agents/skills/flow-images`. The agent discovers `SKILL.md`, `references/`, and `scripts/check_image.py` automatically.

### Via magpie

Install `Shirolin/flow-images` (path `.`) from magpie's Library. The library source entry is:

```json
{"kind": "github", "repo": "Shirolin/flow-images", "path": "."}
```

After updating the repository, managed installs can pull the new version with:

```bash
magpie library skill update flow-images
```

## Repository Structure

```text
flow-images/
├── SKILL.md                      # Agent Skill definition & 5-step workflow
├── references/
│   └── flow-images.md            # Field-tested browser steps, screenshotStable(), download waiting, official-doc summary, quotas/credits
├── scripts/
│   └── check_image.py            # Local image verification (format/size/alpha, deduped rename)
├── assets/
│   ├── sample-teapot-2k.jpg      # Verified sample output (Nano Banana 3, 1:1, 2K native)
│   └── sample-cat-sticker-2k.png # Verified transparent sticker sample (2K PNG, real alpha)
├── tests/
│   └── test_check_image.py       # unittest suite for the checker (header parsing + CLI)
├── evals/
│   └── evals.json                # Trigger and task evaluation cases
├── .github/
│   ├── workflows/
│   │   └── tests.yml             # CI: unittest on Python 3.10–3.14 + Windows, sample asset checks
│   ├── dependabot.yml            # Weekly GitHub Actions updates
│   └── ISSUE_TEMPLATE/
│       └── bug_report.yml        # Bug report form
├── README.md                     # English README
├── README_zh.md                  # 简体中文 README
├── CONTRIBUTING.md               # Contribution guidelines
├── LICENSE                       # MIT
├── .gitattributes                # LF line endings; binary images untouched
└── .gitignore
```

## Using the Checker CLI

`scripts/check_image.py` verifies a downloaded file deterministically and prints a single JSON object.

```bash
# Basic 1:1 2K image check
python scripts/check_image.py out/teapot.jpg --expect-ratio 1:1 --min-width 1024

# Transparent deliverable: requires a real alpha channel
python scripts/check_image.py out/sticker.png --expect-ratio 1:1 --expect-alpha

# Rename to a clean basename (deduplicated, extension fixed to magic-byte format)
python scripts/check_image.py out/raw.jpg --rename-to teapot-2k
```

| Option | Meaning |
| --- | --- |
| `--expect-ratio 1:1` | Exact reduced aspect ratio |
| `--min-width N` / `--min-height N` | Minimum pixel dimensions |
| `--expect-alpha` | Require an alpha channel; JPEG always fails |
| `--rename-to NAME` | Rename to this basename (deduplicated, extension fixed to detected format; applied only when the other checks pass) |

Exit code `0` means all requested checks passed, `1` means a check failed, and `2` means a usage or file I/O error (missing/unreadable file or failed rename). The JSON reports `ok`, `errors`, `bytes`, `format`, `extension`, `alpha`, `width`, and `height` (`path` uses the host OS separator).

## Quotas, Credits & Watermark

Official Google Flow docs, checked 2026-12-23:

| Plan | Nano Banana 3 native 1K | Nano Banana 3 native 2K | Nano Banana 2.1 + 2 Lite (shared) |
| --- | --- | --- | --- |
| No subscription | 20 / day | Not available | 400 / day |
| Google AI Plus & Pro | 150 / day | 75 / day | 1,000 / day |
| Google AI Ultra | 600 / day | 300 / day | 1,000 / day |

- **Credits**: image generation and upscaling currently cost **0 credits**; video consumes credits (deducted at generation start, failed/blocked generations refunded within 1 hour). Always confirm 「生成将消耗 0 个点数」 in the prompt settings before generating.
- **Upscales**: counted separately — 2K upscale 200 / 500 / 500 per day (no plan / Plus & Pro / Ultra); 4K upscale is Ultra-only (200 / day); 8K upscale is Ultra-only and requires a native 2K source (50 / day). The checker verifies the actual downloaded dimensions.
- **Reset**: daily limits reset 24 hours after the first generation with that model (or shared pool); failed or safety-blocked generations do not count.
- **Nano Banana Pro** retired on 2026-12-22 — this skill does not use it.
- **Flow Tools** (Image Extract / SVG Editor) are subscription-only, have their own daily call quotas, and media generated through Tools consumes Flow credits — this skill does not use them.
- **Watermark**: outputs carry an invisible SynthID watermark. The visible watermark toggle is under the profile menu (「Visible watermarking」) and is forced in India, South Korea, and Vietnam for non-Ultra 20x users.

## Limitations

- Automatic flows stop at login, account selection, CAPTCHA, or any human-verification wall and hand control back to the user.
- Flow UI labels vary by account language; the skill locates controls by accessible name/semantics rather than hardcoded selectors, and the documented labels are the Chinese UI observed in testing.
- The skill never clicks 4K/8K upscale links and never generates in video mode.

## Testing

Run the test suite with Python's built-in `unittest`:

```bash
python -m unittest discover -s tests -q
```

## Contributing

Contributions are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) before submitting a pull request.

## License

This project is licensed under the **MIT License** — see [LICENSE](LICENSE) for the full text.
