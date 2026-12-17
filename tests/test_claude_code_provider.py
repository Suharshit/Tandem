"""`claude-code:` provider (Tandem): the user's own Claude Code CLI, headless.

Never runs the real CLI or a model: tests/claude_stub.py stands in for it.
"""

import asyncio
import json
import os
import sys
from pathlib import Path

import pytest

from freefall.cli import _key_vendor, claude_plan_check
from freefall.config import Config
from freefall.providers import claude_code, get_provider
from freefall.providers.base import Message, ProviderError
from freefall.types import Frame

STUB = Path(__file__).with_name("claude_stub.py")
MSGS = [Message("system", "SYSTEM PROMPT"), Message("user", "Task: open a new tab")]
FRAME = Frame(b"\xff\xd8jpeg", 64, 40, 0.0, label="screen 1")
posix_only = pytest.mark.skipif(sys.platform == "win32", reason="the stub runs by shebang")


@pytest.fixture(autouse=True)
def _stub_env_passes(monkeypatch):
    """The trimmed child environment drops unknown variables; let the stub's through."""
    keep = set(claude_code._ENV_KEEP_POSIX) | {"STUB_CLAUDE_LOG", "STUB_CLAUDE_MODE", "STUB_CLAUDE_AUTH"}
    monkeypatch.setattr(claude_code, "_ENV_KEEP_POSIX", keep)


def _provider(model=""):
    p = get_provider(f"claude-code:{model}", Config())
    p._bin = str(STUB)
    return p


async def _collect(p, **kw):
    return "".join([t async for t in p.stream(MSGS, images=[FRAME], **kw)])


def test_registry_and_no_key_needed():
    for spec in ("claude-code:", "claude-plan:", "claudecode:sonnet"):
        assert isinstance(get_provider(spec, Config()), claude_code.ClaudeCodeProvider)
    assert _key_vendor("claude-code:") is None
    # The old alias still means the Anthropic API.
    assert _key_vendor("claude:claude-sonnet-5-5") == "anthropic"


def test_launch_argv_is_locked_down():
    argv = claude_code.launch_argv("/x/claude", "sonnet", "SYS")
    joined = " ".join(argv)
    assert argv[argv.index("--tools") + 1] == ""
    for flag in ("--strict-mcp-config", "--safe-mode", "--no-session-persistence", "--disable-slash-commands", "-p"):
        assert flag in argv
    assert "--dangerously-skip-permissions" not in joined
    assert argv[argv.index("--model") + 1] == "sonnet"
    assert "--model" not in claude_code.launch_argv("/x/claude", "", "SYS")


def test_long_system_prompt_moves_into_user_message():
    big = [Message("system", "x" * 50000), Message("user", "go")]
    system, prefix = claude_code.split_system(big)
    assert len(system) < 1000 and prefix.startswith("<instructions>")
    msg = claude_code.user_message(big, [], prefix)
    assert msg["message"]["content"][-1]["text"].startswith("<instructions>")


def test_user_message_puts_images_first():
    msg = claude_code.user_message(MSGS, [FRAME])
    content = msg["message"]["content"]
    assert content[0]["type"] == "image" and content[0]["source"]["media_type"] == "image/jpeg"
    assert "Task: open a new tab" in content[-1]["text"] and "SYSTEM PROMPT" not in content[-1]["text"]


def test_child_env_drops_api_keys():
    home = "USERPROFILE" if claude_code.IS_WINDOWS else "HOME"  # the profile folder variable kept on each OS
    env = {"PATH": "/usr/bin", home: "/h", "ANTHROPIC_API_KEY": "sk-ant-x", "ANTHROPIC_BASE_URL": "u",
           "OPENAI_API_KEY": "k", "AWS_SECRET_ACCESS_KEY": "s", "CLAUDE_CODE_USE_BEDROCK": "1"}  # fmt: skip
    out = claude_code.child_env(env)
    assert "PATH" in out and home in out
    for k in (
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_BASE_URL",
        "OPENAI_API_KEY",
        "AWS_SECRET_ACCESS_KEY",
        "CLAUDE_CODE_USE_BEDROCK",
    ):
        assert k not in out


@posix_only
def test_streams_deltas_and_logs_locked_down_call(tmp_path, monkeypatch):
    log = tmp_path / "log.json"
    monkeypatch.setenv("STUB_CLAUDE_LOG", str(log))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-secret")
    p = _provider("sonnet")
    text = asyncio.run(_collect(p))
    assert text == 'press ctrl+t\ntype "hello"\n'  # deltas only, the full assistant copy is not repeated
    assert p.timing.input_tokens == 1200 and p.timing.done_at is not None
    seen = json.loads(log.read_text())
    assert "ANTHROPIC_API_KEY" not in seen["env"]
    assert seen["cwd"] != os.getcwd() and "tandem-claude-" in seen["cwd"]
    assert seen["msg"]["message"]["content"][0]["type"] == "image"


@posix_only
def test_assistant_only_reply(monkeypatch):
    monkeypatch.setenv("STUB_CLAUDE_MODE", "assistant")
    assert asyncio.run(_collect(_provider())) == 'press ctrl+t\ntype "hello"\n'


@posix_only
@pytest.mark.parametrize("mode,words", [("error", "not signed in"), ("noresult", "without a result")])
def test_failures_raise(monkeypatch, mode, words):
    monkeypatch.setenv("STUB_CLAUDE_MODE", mode)
    with pytest.raises(ProviderError) as e:
        asyncio.run(_collect(_provider()))
    assert words in str(e.value)


def test_missing_cli_says_how_to_install(monkeypatch):
    monkeypatch.setattr(claude_code, "find_claude", lambda *a, **k: None)
    p = get_provider("claude-code:", Config())
    with pytest.raises(ProviderError, match="install.ps1"):
        asyncio.run(_collect(p))


@posix_only
@pytest.mark.parametrize("state,expect", [("plan", "plan"), ("api-key", "api-key"), ("signed-out", "signed-out")])
def test_login_status(monkeypatch, state, expect):
    monkeypatch.setenv("STUB_CLAUDE_AUTH", state)
    assert claude_code.login_status(str(STUB)) == expect


def test_doctor_line():
    cfg = Config(provider="claude-code:")
    line, fix = claude_plan_check(cfg, find=lambda c: "/x/claude", status=lambda b: "signed-out")
    assert "not signed in" in line and fix and "sign in" in fix
    line, fix = claude_plan_check(cfg, find=lambda c: "/x/claude", status=lambda b: "plan")
    assert "signed in with a Claude account" in line and fix is None
    line, fix = claude_plan_check(cfg, find=lambda c: None)
    assert "not found" in line and fix
