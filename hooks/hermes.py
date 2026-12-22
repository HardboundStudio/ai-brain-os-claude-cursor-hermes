#!/usr/bin/env python3
"""Hermes Agent adapter, for a pre_tool_call shell hook on read_file.

Format: https://hermesagent.com/docs/user-guide/features/hooks

Hermes keeps its hooks in one configuration for every folder, so this adapter only judges files
inside the folder it is in.
"""
import os
import sys

from adapter import HERE, names_a_part, run

FOLDER = os.path.dirname(HERE)


def inside(path, folder):
    path, folder = (os.path.normcase(os.path.realpath(p)) for p in (path, folder))
    try:
        return os.path.commonpath([path, folder]) == folder
    except ValueError:                      # two drives on Windows
        return False


def to_call(payload):
    wanted = payload.get("tool_input") or {}
    if payload.get("tool_name") != "read_file" or not wanted.get("path"):
        return None
    path = os.path.join(payload.get("cwd") or "", os.path.expanduser(wanted["path"]))
    if not inside(path, FOLDER):
        return None
    return {"tool": "read", "path": path, "whole": not names_a_part(wanted.get("offset"), wanted.get("limit"))}


def to_answer(reason):
    return {"action": "block", "message": reason} if reason else {}


if __name__ == "__main__":
    sys.exit(run("hermes", to_call, to_answer))
