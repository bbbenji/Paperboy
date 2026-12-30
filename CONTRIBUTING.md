# Contributing to Paperboy

Thanks for contributing! Paperboy is designed to stay lightweight, fork-safe, and runnable 100% inside GitHub Actions and GitHub Pages.

## Local Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest -q
paperboy --check
```

## Architecture & Fork Safety

- **`master`** holds code, starter defaults, workflows, and tests — never personal data.
- **`paperboy-state`** holds each user's generated digests, `taste.md`, `seen.json`, `mutes.json`, and `saved.json`.
- All personal settings belong in GitHub Repository Variables/Secrets (not `config.yaml`).

## Pull Request Guidelines

- Keep `config.yaml` and workflow defaults generic so forks work out of the box.
- Avoid new heavy dependencies unless clearly justified.
- Keep tests offline (no live network or LLM API calls).
- Run `pytest -q` and `paperboy --check` before opening a PR.
