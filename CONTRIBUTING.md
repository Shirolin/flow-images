# Contributing to flow-images

Thank you for considering contributing to **flow-images**!

## Development Setup

1. Ensure **Python 3.10+** is installed and available on your `PATH`. No third-party packages are required.
2. Clone the repository and run the existing test suite:

   ```bash
   python -m unittest discover -s tests -q
   ```

## Guidelines

- Keep `scripts/check_image.py` free of third-party Python dependencies so it remains portable across environments.
- Add or update unit tests in `tests/test_check_image.py` when modifying format detection, header parsing, alpha checks, or CLI behavior.
- Update `evals/evals.json` when changing skill triggers, workflow requirements, or task outcomes.
- Ensure all tests pass before opening a pull request (`python -m unittest discover -s tests -q`); CI runs the same on Python 3.10–3.14 plus a Windows job.
- Keep `SKILL.md` and `references/flow-images.md` concise and aligned with actual CLI flags, defaults, and verified Flow UI behavior; mark unverified instructions as such instead of guessing.
- Do not add API/Playwright-based image generation: this skill is deliberately an agent-driven browser flow.

## Licensing

By contributing to this repository, you agree that your contributions will be licensed under the **MIT License**, as specified in [LICENSE](LICENSE).
