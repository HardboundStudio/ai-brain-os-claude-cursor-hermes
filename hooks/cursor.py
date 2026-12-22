#!/usr/bin/env python3
"""Cursor adapter, for a beforeReadFile hook.

Format: https://docs.grok.com/build/agents-window/hooks
"""
import sys

from adapter import run


def is_whole(path, content):
    """Cursor sends the text of the read and no line range. Text shorter than the file is a part of it."""
    if content is None:
        return True
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            on_disk = f.read()
    except OSError:
        return True
    return len(content.replace("\r\n", "\n").rstrip()) >= len(on_disk.rstrip())


def to_call(payload):
    path = payload.get("file_path")
    if not path:
        return None
    return {"tool": "read", "path": path, "whole": is_whole(path, payload.get("content"))}


def to_answer(reason):
    if not reason:
        return {"permission": "allow"}
    # The documentation lists agent_message for other hooks that can refuse, and not for this one.
    return {"permission": "deny", "user_message": reason, "agent_message": reason}


if __name__ == "__main__":
    sys.exit(run("cursor", to_call, to_answer))
