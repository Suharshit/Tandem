# Tandem: notes for Claude sessions

Tandem is Suharshit's private, paid desktop agent for **Windows**, built on a copy of Freefall
(upstream remote `upstream` = walidboulanouar/freefall, MIT). Product name: Tandem. The Python
package, CLI and Rust crates are still named `freefall` internally; renaming them is a later task,
so do not rename modules casually.

## Layout
- `src/freefall/` - the brain (Python 3.11+). Providers in `src/freefall/providers/`.
- `src/freefall/providers/claude_code.py` - Tandem's main addition: `claude-code:` planner that runs
  the user's own Claude Code CLI headless (`claude -p`, stream-json in/out).
- `clients/windows/` - Rust Windows client (`freefall-windows`, shipped as `bin\tandem-client.exe`).
- `scripts/windows/setup.ps1`, `scripts/windows/tandem.ps1` - developer setup and launcher.
- `docs/tandem/` - Tandem plan and setup docs. `docs/freefall-README.md` - engine reference.

## Commands
- Brain tests: `uv venv .venv && uv pip install -e . pytest pillow && .venv/bin/python -m pytest -q tests/<file>`
- Claude provider tests: `.venv/bin/python -m pytest -q tests/test_claude_code_provider.py`
- Rust Windows tests (any OS): `make test-windows`; type-check real backends: `make check-windows`.
- The full Python suite takes several minutes; run the files you touched first.

## Rules
- Never read, copy, log or forward Claude Code credentials or session tokens, and never call
  Anthropic's API with them. Only the unmodified `claude` binary talks to Anthropic.
- Keep the `claude -p` process locked down (`--tools ""`, `--strict-mcp-config`, `--safe-mode`,
  `--no-session-persistence`, empty cwd, ANTHROPIC_* env removed). Tests in
  `tests/test_claude_code_provider.py` guard this.
- Every model output must go through the safety gate; never add a path that bypasses it.
- Keep `LICENSES/Freefall-MIT.txt` and `NOTICE.md` in every build. "Claude" must not appear in the
  product name or logo.
- Tandem code is proprietary (see `LICENSE`); do not add open-source license headers to new files.
