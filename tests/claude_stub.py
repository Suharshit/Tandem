#!/usr/bin/env python3
"""A stand-in `claude` CLI for tests: speaks Claude Code's stream-json.

`auth status --json` prints a sign-in state from STUB_CLAUDE_AUTH (default
signed in). `-p ...` reads one stream-json user message from stdin and
answers per STUB_CLAUDE_MODE: "ok" (streams two command lines), "error"
(result with is_error), "noresult" (exits without a result), "assistant"
(no partial deltas, only the full assistant message). It writes the argv,
the environment keys and the message it got to STUB_CLAUDE_LOG.
"""

import json
import os
import sys

args = sys.argv[1:]
if args[:2] == ["auth", "status"]:
    state = os.environ.get("STUB_CLAUDE_AUTH", "plan")
    if state == "signed-out":
        print(json.dumps({"loggedIn": False, "authMethod": "none"}))
    elif state == "api-key":
        print(json.dumps({"loggedIn": True, "authMethod": "api_key"}))
    else:
        print(json.dumps({"loggedIn": True, "authMethod": "claude.ai", "email": "x@example.com"}))
    sys.exit(0)

msg = json.loads(sys.stdin.readline())
log = os.environ.get("STUB_CLAUDE_LOG")
if log:
    with open(log, "w") as f:
        json.dump({"argv": args, "env": sorted(os.environ), "cwd": os.getcwd(), "msg": msg}, f)
mode = os.environ.get("STUB_CLAUDE_MODE", "ok")


def out(obj):
    print(json.dumps(obj), flush=True)


out({"type": "system", "subtype": "init"})
if mode == "noresult":
    sys.exit(3)
text = 'press ctrl+t\ntype "hello"\n'
if mode == "assistant":
    out({"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}})
elif mode == "ok":
    for chunk in ("press ctrl", "+t\n", 'type "hello"\n'):
        out(
            {
                "type": "stream_event",
                "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": chunk}},
            }
        )
    out({"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}})
if mode == "error":
    out({"type": "result", "subtype": "success", "is_error": True, "result": "Not logged in · Please run /login"})
else:
    out(
        {"type": "result", "subtype": "success", "is_error": False, "usage": {"input_tokens": 1200, "output_tokens": 9}}
    )
