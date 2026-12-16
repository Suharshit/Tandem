"""Claude plan provider: plans through the user's own Claude Code CLI.

`claude-code:` (aliases `claude-plan:`, `claudecode:`) runs the Claude Code
CLI that the user installed and signed in to themselves (`claude` then
`/login`, or `claude auth login`). Each planner turn starts one headless
`claude -p` process, hands it the screenshot and the request as one
stream-json user message, and streams the reply text back to the brain. The
text goes through the same LineParser, safety gate and mode (dry-run,
background, drive) as every other provider.

What Tandem does and does not do here:

- It finds `claude` in the usual install folders, then absolute PATH folders
  (never empty, relative or current-folder entries), or takes an absolute
  `claude_bin` / TANDEM_CLAUDE_BIN. It never installs or downloads it. On
  Windows only the native `claude.exe` is accepted (an npm `claude.cmd` would
  run through cmd.exe, whose argument quoting is unsafe).
- It never reads, copies or forwards the user's Claude credentials or session
  tokens, and never calls Anthropic's servers itself. Only the unmodified CLI
  talks to Anthropic, with the sign-in it keeps for itself. Sign-in state comes
  from `claude auth status --json`, reduced to "signed in" or not.
- ANTHROPIC_API_KEY and the other Anthropic/cloud credential variables are
  removed from the CLI's environment, so a turn uses the user's own plan and
  never an API key by accident.
- Claude Code runs locked down: no built-in tools (`--tools ""`), no MCP
  servers (`--strict-mcp-config` with none given), no user or project
  customizations (`--safe-mode`), no slash commands, no saved session, an
  empty working folder, and our own system prompt in place of Claude Code's.
  It can only answer with text.

Each `stream()` call is one fresh process with one turn: the brain sends a full
system prompt and context every turn, so no history builds up (which also
keeps plan usage down).
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, AsyncIterator, Callable, Sequence

from .base import Frame, Message, ProviderError, StreamTiming, ToolSpec

TURN_TIMEOUT_S = 120.0
MAX_ARG_SYSTEM_CHARS = 16000  # longer system prompts travel in the user message (Windows argv limit)
STDERR_KEEP = 4000

SIGN_IN_HINT = "Open a terminal, run `claude`, and sign in with your Claude account (Pro or Max)."
INSTALL_HINT = (
    "Tandem could not find Claude Code. Install it yourself "
    "(Windows PowerShell: irm https://claude.ai/install.ps1 | iex), sign in once with `claude`, "
    "or set claude_bin / TANDEM_CLAUDE_BIN to the absolute path of claude.exe."
)

PREAMBLE = (
    "You are the planner inside Tandem, a desktop agent. You cannot run tools. "
    "Answer only with command lines in the grammar below, one command per line, no prose, "
    "no code fences.\n\n"
)

IS_WINDOWS = sys.platform == "win32"


# ------------------------------------------------------------------ finding the CLI
def _candidate_paths(home: Path, env: dict[str, str]) -> list[Path]:
    if IS_WINDOWS:
        out = [home / ".local" / "bin" / "claude.exe"]
        for var in ("LOCALAPPDATA", "APPDATA"):
            base = env.get(var)
            if base:
                out.append(Path(base) / "Programs" / "claude" / "claude.exe")
        return out
    dirs = [
        home / ".local/bin",
        home / ".claude/local",
        Path("/opt/homebrew/bin"),
        Path("/usr/local/bin"),
        home / ".npm-global/bin",
        home / ".bun/bin",
        home / ".volta/bin",
    ]
    return [d / "claude" for d in dirs]


def _path_dirs(env: dict[str, str]) -> list[str]:
    try:
        cwd = os.path.realpath(os.getcwd())
    except OSError:
        cwd = None
    out = []
    for entry in env.get("PATH", "").split(os.pathsep):
        if not entry or not os.path.isabs(entry) or os.path.realpath(entry) == cwd:
            continue
        out.append(entry)
    return out


def _usable(path: Path) -> str | None:
    """`path` when it is an executable we are willing to run."""
    if not path.is_absolute():
        return None
    if IS_WINDOWS:
        if path.suffix.lower() != ".exe":
            return None
        return str(path) if path.is_file() else None
    # POSIX: same ownership rules as the Codex provider (root or this user, not world-writable).
    from .chatgpt import trusted_executable

    return trusted_executable(path)


def find_claude(config: Any = None, env: dict[str, str] | None = None, home: Path | None = None) -> str | None:
    """Absolute path to the user's Claude Code CLI, or None. Looks only; never installs."""
    env = dict(os.environ) if env is None else env
    explicit = (getattr(config, "claude_bin", "") or env.get("TANDEM_CLAUDE_BIN") or "").strip()
    if explicit:
        p = Path(os.path.expanduser(explicit))
        return _usable(p) if p.is_absolute() else None
    home = home or Path.home()
    for cand in _candidate_paths(home, env):
        found = _usable(cand)
        if found:
            return found
    name = "claude.exe" if IS_WINDOWS else "claude"
    for folder in _path_dirs(env):
        found = _usable(Path(folder) / name)
        if found:
            return found
    return None


# ------------------------------------------------------------------ environment
# Never passed to the CLI: these would switch it from the user's plan to an
# API key or another cloud account.
_ENV_DROP_PREFIXES = ("ANTHROPIC_", "CLAUDE_CODE_USE_", "AWS_", "GOOGLE_", "VERTEX_", "AZURE_")
_ENV_KEEP_POSIX = {
    "HOME", "USER", "LOGNAME", "SHELL", "TMPDIR", "LANG", "TERM", "PATH",
    "CLAUDE_CONFIG_DIR", "SSL_CERT_FILE", "SSL_CERT_DIR", "NODE_EXTRA_CA_CERTS",
    "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY", "ALL_PROXY", "https_proxy", "http_proxy", "no_proxy", "all_proxy",
}  # fmt: skip
_ENV_KEEP_WINDOWS = {
    "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT", "PATH", "TEMP", "TMP",
    "USERPROFILE", "USERNAME", "USERDOMAIN", "HOMEDRIVE", "HOMEPATH", "APPDATA", "LOCALAPPDATA",
    "PROGRAMDATA", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432", "COMPUTERNAME",
    "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "OS",
    "CLAUDE_CONFIG_DIR", "SSL_CERT_FILE", "NODE_EXTRA_CA_CERTS",
    "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY", "ALL_PROXY",
}  # fmt: skip


def child_env(env: dict[str, str] | None = None) -> dict[str, str]:
    env = dict(os.environ) if env is None else env
    keep = _ENV_KEEP_WINDOWS if IS_WINDOWS else _ENV_KEEP_POSIX
    out = {}
    for k, v in env.items():
        key = k.upper() if IS_WINDOWS else k
        if key.startswith(_ENV_DROP_PREFIXES) and key != "CLAUDE_CONFIG_DIR":
            continue
        if key in keep or k.startswith("LC_"):
            out[k] = v
    out["DISABLE_AUTOUPDATER"] = "1"
    out["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] = "1"
    return out


# ------------------------------------------------------------------ sign-in state
def _run(argv: list[str], timeout: float = 15) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=timeout,
            stdin=subprocess.DEVNULL,
            env=child_env(),
            cwd=str(Path.home()),
        )
    except (OSError, subprocess.SubprocessError):
        return None


def login_status(claude: str, run: Callable[..., Any] = _run) -> str:
    """ "plan", "api-key", "signed-out" or "unknown". Only `loggedIn` and
    `authMethod` are looked at; the rest of the output is dropped."""
    r = run([claude, "auth", "status", "--json"])
    if r is None:
        return "unknown"
    text = r.stdout or ""
    start, end = text.find("{"), text.rfind("}")
    try:
        data = json.loads(text[start : end + 1]) if 0 <= start < end else None
    except ValueError:
        return "unknown"
    if not isinstance(data, dict) or not isinstance(data.get("loggedIn"), bool):
        return "signed-out" if r.returncode != 0 else "unknown"
    if not data["loggedIn"]:
        return "signed-out"
    method = str(data.get("authMethod", "")).lower()
    if "key" in method:
        return "api-key"
    return "plan"


# ------------------------------------------------------------------ the turn
def launch_argv(claude: str, model: str, system: str) -> list[str]:
    argv = [
        claude,
        "-p",
        "--input-format", "stream-json",
        "--output-format", "stream-json",
        "--include-partial-messages",
        "--verbose",
        "--tools", "",
        "--strict-mcp-config",
        "--safe-mode",
        "--disable-slash-commands",
        "--no-session-persistence",
        "--system-prompt", system,
    ]  # fmt: skip
    if model:
        argv += ["--model", model]
    return argv


def split_system(messages: list[Message]) -> tuple[str, str]:
    """(system prompt for argv, extra text that goes first in the user message)."""
    system = "\n\n".join(m.content for m in messages if m.role == "system")
    full = PREAMBLE + system
    if len(full) <= MAX_ARG_SYSTEM_CHARS:
        return full, ""
    return PREAMBLE + "Your full instructions are in the <instructions> block of the user message.", (
        f"<instructions>\n{system}\n</instructions>\n\n"
    )


def user_message(messages: list[Message], images: Sequence[Frame], prefix: str = "") -> dict:
    """One stream-json user message: images first, then the conversation as text."""
    parts: list[str] = []
    convo = [m for m in messages if m.role != "system"]
    for m in convo:
        if len(convo) > 1:
            parts.append(f"[{m.role}]\n{m.content}")
        else:
            parts.append(m.content)
    content: list[dict] = [
        {"type": "image", "source": {"type": "base64", "media_type": f.mime, "data": f.b64()}} for f in images
    ]
    for f in images:
        if f.label:
            parts.insert(0, f"(screenshot: {f.label}, {f.width}x{f.height})")
    content.append({"type": "text", "text": prefix + "\n\n".join(parts)})
    return {"type": "user", "message": {"role": "user", "content": content}}


def text_of_event(ev: dict) -> str | None:
    """Text delta from one stream-json line, else None."""
    if ev.get("type") != "stream_event":
        return None
    inner = ev.get("event")
    if not isinstance(inner, dict) or inner.get("type") != "content_block_delta":
        return None
    delta = inner.get("delta")
    if not isinstance(delta, dict) or delta.get("type") != "text_delta":
        return None
    text = delta.get("text")
    return text if isinstance(text, str) else None


def full_text_of_assistant(ev: dict) -> str:
    msg = ev.get("message")
    if not isinstance(msg, dict):
        return ""
    out = []
    for block in msg.get("content") or []:
        if isinstance(block, dict) and block.get("type") == "text" and isinstance(block.get("text"), str):
            out.append(block["text"])
    return "".join(out)


def result_error(ev: dict) -> str | None:
    if ev.get("type") != "result" or not ev.get("is_error"):
        return None
    text = str(ev.get("result") or ev.get("subtype") or "error")[:300]
    low = text.lower()
    if "auth" in low or "login" in low or "sign" in low:
        return f"Claude Code is not signed in. {SIGN_IN_HINT}"
    if "limit" in low or "usage" in low:
        return f"Your Claude plan's usage limit was reached: {text}"
    return f"Claude Code error: {text}"


class ClaudeCodeProvider:
    supports_images = True
    supports_audio_in = False

    def __init__(self, model: str, config: Any = None):
        self.model = model
        self.name = f"claude-code:{model}" if model else "claude-code:"
        self._config = config
        self._bin: str | None = None
        self.timing = StreamTiming()

    def _claude(self) -> str:
        if self._bin is None:
            self._bin = find_claude(self._config)
        if not self._bin:
            raise ProviderError(INSTALL_HINT)
        return self._bin

    async def stream(
        self,
        messages: list[Message],
        *,
        images: Sequence[Frame] = (),
        tools: Sequence[ToolSpec] = (),
        max_tokens: int = 800,
    ) -> AsyncIterator[str]:
        self.timing = StreamTiming()
        claude = self._claude()
        system, prefix = split_system(messages)
        payload = json.dumps(user_message(messages, images, prefix)) + "\n"
        with tempfile.TemporaryDirectory(prefix="tandem-claude-") as cwd:
            try:
                proc = await asyncio.create_subprocess_exec(
                    *launch_argv(claude, self.model, system),
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    env=child_env(),
                    cwd=cwd,
                    limit=16 * 1024 * 1024,
                )
            except OSError as exc:
                raise ProviderError(f"could not start Claude Code: {exc.strerror or exc}") from exc
            stderr_task = asyncio.ensure_future(proc.stderr.read(STDERR_KEEP)) if proc.stderr else None
            got_text = False
            try:
                assert proc.stdin and proc.stdout
                proc.stdin.write(payload.encode("utf-8"))
                await proc.stdin.drain()
                proc.stdin.close()
                self.timing.mark_headers()
                loop = asyncio.get_running_loop()
                deadline = loop.time() + TURN_TIMEOUT_S
                while True:
                    remaining = deadline - loop.time()
                    if remaining <= 0:
                        raise ProviderError(f"Claude Code did not finish within {int(TURN_TIMEOUT_S)} s")
                    try:
                        async with asyncio.timeout(remaining):
                            raw = await proc.stdout.readline()
                    except TimeoutError:
                        raise ProviderError(f"Claude Code did not finish within {int(TURN_TIMEOUT_S)} s") from None
                    if not raw:
                        break
                    try:
                        ev = json.loads(raw)
                    except ValueError:
                        continue
                    if not isinstance(ev, dict):
                        continue
                    text = text_of_event(ev)
                    if text:
                        got_text = True
                        self.timing.mark_token()
                        yield text
                        continue
                    if ev.get("type") == "assistant" and not got_text:
                        full = full_text_of_assistant(ev)
                        if full:
                            got_text = True
                            self.timing.mark_token()
                            yield full
                        continue
                    if ev.get("type") == "result":
                        err = result_error(ev)
                        if err:
                            raise ProviderError(err)
                        usage = ev.get("usage") if isinstance(ev.get("usage"), dict) else {}
                        self.timing.input_tokens = usage.get("input_tokens")
                        self.timing.output_tokens = usage.get("output_tokens")
                        self.timing.mark_done()
                        return
                code = await proc.wait()
                if stderr_task:
                    err_text = (await stderr_task).decode("utf-8", "replace").strip()
                else:
                    err_text = ""
                raise ProviderError(
                    f"Claude Code ended without a result (exit {code})" + (f": {err_text[:300]}" if err_text else "")
                )
            finally:
                if proc.returncode is None:
                    try:
                        proc.kill()
                    except ProcessLookupError:
                        pass
                    try:
                        async with asyncio.timeout(5):
                            await proc.wait()
                    except TimeoutError:
                        pass
                if stderr_task and not stderr_task.done():
                    stderr_task.cancel()


def create(model: str, config: Any) -> ClaudeCodeProvider:
    return ClaudeCodeProvider(model, config)


def which_hint() -> str | None:
    """For doctor output: where `claude` would be found on PATH (display only)."""
    return shutil.which("claude")
