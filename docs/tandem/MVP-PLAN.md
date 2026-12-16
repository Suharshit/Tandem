# Tandem: MVP plan (2 days), scope and pricing

Status: draft, 16 Dec 2026. Goal: a demo-able build that friends can install and test by
Fri 18 Dec 2026. It may break; it must show the core loop working on Windows with a Claude plan.

## What the MVP is

"Type a task, Tandem does it in a Windows app using your Claude plan, and asks before anything risky."

| Piece | Source | State |
|---|---|---|
| Brain: planner loop, command language, safety gate, decider | Freefall | works (tested on macOS upstream) |
| `claude-code:` planner (your own Claude Code CLI, no API key) | **Tandem** | built, unit-tested with a stub CLI; needs a real run on Windows |
| Windows client: capture, UI Automation, background acting, Esc-twice | Freefall | type-checked upstream, **never run on a real PC** |
| Setup script + launcher (`scripts/windows/`) | **Tandem** | built, needs a real run on Windows |
| Doctor line "Claude plan: signed in / not" | **Tandem** | built |
| Proprietary license, notices, branding | **Tandem** | built (`LICENSE`, `NOTICE.md`) |
| Installer (MSI) | Freefall pipeline | exists; rebrand to Tandem on Day 2 |

## Day 1 (Thu 17 Dec): make it run on the Victus

1. Follow [SETUP-WINDOWS.md](SETUP-WINDOWS.md) steps 1-2.
2. Run test table steps 1-3. Send every error (brain window text + screenshot) to Claude in this
   project to fix. Expect a few Windows-only bugs in the client: it is its first real run.
3. Tune the planner for speed: try `-Model haiku` vs `sonnet`, note seconds per step from `runs\`.
4. Record a 60-second demo video of step 3 or 4 working (Notepad, then Edge).

## Day 2 (Fri 18 Dec): make it shareable

1. Rebrand the installer: MSI name, Start-menu entry "Tandem", window titles, About text with the
   Freefall MIT notice.
2. Build the MSI with `build-msi.ps1`, install it on the Victus from scratch, run the test table.
3. A one-page "Getting started" for friends (install Claude Code, sign in, install Tandem, 3 tasks to try).
4. Send to 3-5 friends with a feedback form: what they tried, did it work, how long, what broke.

## Stretch (only if Day 1-2 go well)

- Tray icon with a hotkey (Ctrl+Space) that opens a task box instead of the PowerShell window.
- Push-to-talk voice on Windows with local Whisper/Parakeet (no API).
- Keep one `claude` process warm between turns to cut ~2-3 s per step.

## After the MVP (the "harness" from the build log)

Set-of-marks numbering on screenshots, OCR, planning while you speak, per-model profiles, reusable
per-app skills learned from successful runs, and a benchmark across models.

## Pricing (to decide after friend testing)

Proposal, one-time payments, each user brings their own Claude plan:

| | **Tandem Starter** - $10 one-time | **Tandem Pro** - $29 to $49 one-time |
|---|---|---|
| Planner | Your Claude plan (`claude-code:`) | Claude plan **plus** any model: OpenRouter, OpenAI, Gemini, local Ollama |
| Modes | Dry-run, Guide, Background | + Drive (real mouse/keyboard) once it ships |
| Input | Typed tasks | + Push-to-talk voice (local) |
| Safety gate, Esc-twice stop, per-app notes | yes | yes |
| Saved skills / routines, MCP server (let Claude Code drive Tandem) | - | yes |
| Updates | 6 months | 12 months + priority fixes |

How to gate it later: a signed license key checked offline by the app (Ed25519; the private key
stays with you), sold through a merchant of record that issues license keys (for example Lemon
Squeezy or Gumroad - check which accepts payouts to India before choosing).

Rules for charging (from the build log):
- You sell **Tandem**, never Claude access. Each buyer pays Anthropic for their own plan.
- Keep the Freefall MIT notice in the app and installer.
- No "Claude" in the product name or logo; "works with Claude Code" in text is fine.

## Open questions

1. **Anthropic terms (biggest risk before selling).** Anthropic's consumer terms say third-party
   apps may not route requests through a user's Free/Pro/Max plan, and Freefall itself chose not to
   offer a Claude-plan route for that reason. Tandem only launches the user's own official CLI, which
   is the reading this plan relies on, but it is not settled. Ask Anthropic (or a lawyer) before
   taking money, and keep "bring your own API key / OpenRouter" working as the fallback.
2. Final prices for Starter vs Pro.
3. Code-signing certificate (removes the SmartScreen warning) - cost and timing.
4. Tray app toolkit: Rust (`tray-icon` + `winit`) to stay in the existing client, or Tauri.
