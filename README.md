# Tandem

**Tell your Windows PC what to do. Tandem sees the screen, plans with your own Claude plan, and
clicks and types for you.**

Tandem is a desktop computer-use agent for Windows, built on the open-source
[Freefall](https://github.com/walidboulanouar/freefall) engine (MIT). Its main addition is the
`claude-code:` planner: it runs **your own installed, signed-in Claude Code CLI**, so a Claude Pro
or Max plan can power it without an API key.

> Private, pre-release software. See [LICENSE](LICENSE). Not made or endorsed by Anthropic or the
> Freefall contributors.

## How it works

```
 you type a task ──► Tandem client (Rust, Windows)  ──ws://127.0.0.1:8765──►  Tandem brain (Python)
                     screen frames, UI Automation tree                         │
                     clicks / keys / UI Automation actions ◄── safety gate ◄── planner: claude -p (your plan)
```

1. The **client** (`clients/windows`, binary `bin\tandem-client.exe`) captures the screen, reads
   the target app's UI Automation tree (never password fields) and performs actions.
2. The **brain** (`src/freefall`) builds the prompt and sends the newest frame to the planner.
3. The **planner** `claude-code:` (`src/freefall/providers/claude_code.py`) starts a locked-down,
   headless `claude -p` per turn: no tools, no MCP servers, no customizations, an empty folder.
   Claude answers only with command lines like `click 412 230` or `type "hello"`.
4. Every line goes through Freefall's **safety gate** (send, delete, pay and similar always ask
   first) before the client runs it.

Tandem never reads your Claude credentials and never calls Anthropic itself; only the official
CLI does, with the sign-in it keeps.

## Quick start (Windows 10/11, from source)

Full guide: [docs/tandem/SETUP-WINDOWS.md](docs/tandem/SETUP-WINDOWS.md).

```powershell
git clone https://github.com/Suharshit/tandem C:\tandem
cd C:\tandem
powershell -ExecutionPolicy Bypass -File scripts\windows\setup.ps1     # checks, builds, runs doctor
powershell -ExecutionPolicy Bypass -File scripts\windows\tandem.ps1 -Provider fake:demo   # offline demo
powershell -ExecutionPolicy Bypass -File scripts\windows\tandem.ps1                       # your Claude plan, dry-run
powershell -ExecutionPolicy Bypass -File scripts\windows\tandem.ps1 -Mode background      # actually act
```

Esc twice stops a task.

## Project docs

- [MVP plan, scope and pricing tiers](docs/tandem/MVP-PLAN.md)
- [Windows setup and testing guide](docs/tandem/SETUP-WINDOWS.md)
- [Notices and third-party licenses](NOTICE.md)
- [Original Freefall README](docs/freefall-README.md) (engine reference: command language, modes, safety gate)
