# Tandem on Windows: setup and first test

Written for the Victus (Ryzen 5, GTX 1650 4 GB, 8 GB RAM, Windows 10/11). Everything heavy runs in
the cloud (Claude), so this laptop is enough. Close Chrome tabs you don't need: 8 GB RAM is the
tightest part while Rust builds.

## 1. Install the tools (one time, about 30-45 minutes)

Open **PowerShell** (not as administrator) and run each line:

```powershell
winget install -e --id Git.Git
winget install -e --id Python.Python.3.13
winget install -e --id astral-sh.uv
winget install -e --id Rustlang.Rustup
winget install -e --id Microsoft.VisualStudio.2022.BuildTools --override "--passive --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"
irm https://claude.ai/install.ps1 | iex
```

Close PowerShell and open a new one, then:

```powershell
rustup default stable-x86_64-pc-windows-msvc
claude            # sign in with your Claude account (Pro or Max) in the browser, then type /exit
claude auth status
```

`claude auth status` should say you are logged in with your Claude account. If it says API key,
run `claude auth logout` and sign in again with your account: Tandem is meant to use your plan.

## 2. Get the code and build

Use a short path: the MSVC linker breaks on long paths (`LNK1104`).

```powershell
git clone https://github.com/Suharshit/tandem C:\tandem
cd C:\tandem
powershell -ExecutionPolicy Bypass -File scripts\windows\setup.ps1
```

The script checks every tool and prints the exact fix for anything missing. Then it builds the
brain into `.venv`, builds the client into `C:\tt` and copies it to `bin\tandem-client.exe`, and
runs `doctor`. The first Rust build takes 5-15 minutes.

## 3. Test in this order

Each step must work before the next. Write down what breaks (screenshot plus the brain window's
text): this Windows client has never been run on a real PC before, so you are its first tester.

| # | Command | What should happen |
|---|---|---|
| 1 | `scripts\windows\tandem.ps1 -Provider fake:demo` then type `hi` | Brain starts, client connects, a scripted plan prints. No Claude used. |
| 2 | `scripts\windows\tandem.ps1` then `open notepad and type hello` | Dry-run: Claude plans, lines print, nothing is clicked. |
| 3 | `scripts\windows\tandem.ps1 -Mode background -Private notepad` then `write hello world in the notepad document` | Text appears in Notepad, your mouse doesn't move, even if another window covers Notepad. |
| 4 | `-Mode background` with `open a new tab in Edge and search for weather` | Works across an app with UI Automation. |
| 5 | `-Mode guide` with `where is the save button?` | It points, never clicks. |

A task that starts with a bare command word, like `type hello` or `scroll down`, is an
**instant command**: it runs without asking Claude. Describe the goal in words (`write hello in
the document`) to have Claude plan it.

Each run prints the commands it ran (`c_000000000001 ok=true  [click 412 230]`) and, when the
brain refused or stopped a task, a `brain error ...` line that names the line and why, for
example `type denied: sends: return (not confirmed)`.

Some lines (pressing Return, deleting, closing a window) need your OK. The client asks in the
PowerShell window: `[confirm] ... Run it? [y/N]`. Type `y` and Enter to let it run; anything else
declines and the task stops. A declined one shows as `not confirmed: ...`.

In Background mode the app gets plain keys only, so your keyboard and window stay yours. Shortcuts
with ctrl, alt, shift or win need Drive mode, except ctrl+a, ctrl+home and ctrl+end in a text box,
which Tandem turns into "select all", "go to the start" and "go to the end". That is enough to add
after existing text or clear a document. If Claude tries another shortcut, it is told why and tries
another way.

The launcher restarts the brain by itself when the code changed (after `git pull`) or when you pick
another model, so you never test against an old brain.

With `-Private notepad`, Tandem starts Notepad if it isn't open, and restores a minimized Notepad
behind your current window (it is not brought to the front), since a minimized window can't be
seen or clicked. Only a bare program name is started this way (`notepad`, `mspaint`), never a path
or a file.

Press **Esc twice** at any time to stop a task. Use `-Model sonnet` or `-Model haiku` to pick a
Claude model (haiku is faster and uses less of your plan; default is Claude Code's default).

Run logs (timing, commands) are saved in the `runs` folder inside your Tandem folder (for example `D:\tandem\runs\`).

## 4. Things that are known not to work yet on Windows

- **Voice**: typed tasks only. Push-to-talk is on the roadmap.
- **Drive mode** (real mouse and keyboard): refused by the client until it has a consent screen.
- **Apps running as administrator** can't be controlled, and Esc twice may not reach Tandem while one
  has focus. Click a normal window first.
- **Tray app / overlay**: not built yet. The launcher is a PowerShell window.

## 5. Plan usage

Each turn sends one screenshot to Claude through your plan. A 5-step task is roughly 5 requests.
Pro limits are small, so for testing:

- prefer `-Private <app>` (smaller, cleaner screenshots),
- prefer `-Model haiku` for simple tasks,
- keep tasks short and specific.

## 6. Building an installer for friends (later)

`clients\windows\packaging\build-msi.ps1` builds an MSI with the client and a bundled Python brain
(needs WiX 5; see the script header). It is unsigned, so Windows SmartScreen will warn your friends:
they click **More info > Run anyway**. Code signing fixes that and is a pre-launch cost.

Each friend needs their own Claude account signed in to their own Claude Code. Never share your
sign-in.
