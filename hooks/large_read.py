"""The guard: refuse to read a large text file whole.

What an agent reads stays in its context, so one long file can crowd out the work. This guard
refuses a whole read of a large text file and says what to do instead.

It knows nothing about any agent. An adapter gives it a `call`, a dictionary with:

    tool       "read"; the guard has no opinion about anything else
    path       the file, as an absolute path
    whole      True when the agent asked for the file without naming a part
    subagent   True when the read happens in a subagent, whose context is thrown away afterwards
    delegate   True when the agent can be told to use a subagent, because the guard allows it there

To add a guard of your own, write another check(call, options) and add it to GUARDS in adapter.py.
"""
import os
import re

HEADINGS = 40


def is_text(path):
    with open(path, "rb") as f:
        start = f.read(2048)
    return b"\0" not in start and not start.startswith(b"%PDF")


def outline(path):
    """The headings of a Markdown file with their line numbers, so the next read can be exact."""
    if not path.lower().endswith((".md", ".markdown")):
        return ""
    found, in_code = [], False
    with open(path, encoding="utf-8", errors="replace") as f:
        for number, line in enumerate(f, 1):
            if line.startswith("```"):
                in_code = not in_code
            elif not in_code and re.match(r"#{1,6} ", line):
                found.append("  line %d: %s" % (number, line.strip()[:100]))
    if not found:
        return ""
    more = "\n  and %d more" % (len(found) - HEADINGS) if len(found) > HEADINGS else ""
    return "\nIts headings:\n" + "\n".join(found[:HEADINGS]) + more


def check(call, options):
    """The reason to refuse this call, or None to allow it."""
    path, limit = call.get("path"), options["limit_kb"]
    if call.get("tool") != "read" or not path or not call.get("whole") or call.get("subagent"):
        return None
    try:
        size = os.path.getsize(path)
        if size <= limit * 1024 or not is_text(path):
            return None
        headings = outline(path)
    except OSError:
        return None                         # a missing file is for the read tool to report
    advice = "Search the file for what you need, then read only those lines."
    if call.get("delegate"):
        advice += " Or send a subagent with the question: this guard allows the whole read there."
    return ("%s is %d KB, and the limit for reading a whole file is %d KB, because the text stays in your context. "
            "%s%s" % (os.path.basename(path), size // 1024, limit, advice, headings))
