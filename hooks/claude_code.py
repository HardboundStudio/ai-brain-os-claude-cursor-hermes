#!/usr/bin/env python3
"""Claude Code adapter, for a PreToolUse hook on Read.

Format: https://code.claude.com/docs/en/hooks
"""
import sys

from adapter import names_a_part, run


def to_call(payload):
    # Cursor can also load the hooks in .claude/settings.json. It has its own adapter, so this one
    # leaves Cursor's calls alone.
    if payload.get("tool_name") != "Read" or "cursor_version" in payload:
        return None
    wanted = payload.get("tool_input") or {}
    return {"tool": "read", "path": wanted.get("file_path"),
            "whole": not (wanted.get("pages") or names_a_part(wanted.get("offset"), wanted.get("limit"))),
            "subagent": bool(payload.get("agent_id")), "delegate": True}


def to_answer(reason):
    if not reason:
        return None                         # no opinion: Claude Code's normal permission flow applies
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


if __name__ == "__main__":
    sys.exit(run("claude_code", to_call, to_answer))
