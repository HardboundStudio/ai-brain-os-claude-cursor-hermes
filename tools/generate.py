#!/usr/bin/env python3
"""Write each agent's own files from the shared ones.

    python tools/generate.py                        write the files
    python tools/generate.py --check                write nothing; exit code 1 if a file is out of step
    python tools/generate.py --print hermes-config  the part of Hermes' config.yaml for this folder
    python tools/generate.py --print FILE           what would be written to FILE

You edit three files:

    shared/instructions.md      the rules, for every agent; parts between <!-- only: cursor --> and
                                <!-- end --> go to the agents named (claude, cursor, hermes)
    shared/mcp-servers.json     your MCP servers, if you have any
    shared/settings.json        the name of the Python command, the guard's limit, and files that
                                you write by hand and this tool leaves alone

shared/generated.json records what was written. That is how a file changed by hand is told apart
from one that is only out of date. A file changed by hand is never overwritten.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from safe_edit import FileBusy, turn  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
INSTRUCTIONS = {"claude": "CLAUDE.md", "cursor": "AGENTS.md", "hermes": ".hermes.md"}
NOTE = "<!-- Generated from shared/instructions.md. Change that file, then run: %s tools/generate.py -->"
REFERENCE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")
ONLY_REFERENCE = re.compile(r"((Bearer|Basic|Token) )?\$\{[A-Za-z_][A-Za-z0-9_]*\}")


class GenerateError(Exception):
    """Nothing was written. The message says why."""


def read_json(path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise GenerateError("%s is not valid JSON: %s" % (path.relative_to(ROOT).as_posix(), error)) from None


def settings():
    return dict({"python": "python3", "large_read_limit_kb": 25, "written_by_hand": []},
                **read_json(ROOT / "shared" / "settings.json", {}))


# ---------------------------------------------------------------- instructions

def instructions_for(agent, text):
    """The shared text without the parts that are for other agents."""
    out, names = [], None
    for number, line in enumerate(text.splitlines(), 1):
        start = re.fullmatch(r"<!-- only: ([a-z, ]+) -->", line.strip())
        if start:
            if names is not None:
                raise GenerateError("line %d of the instructions opens a part inside another part" % number)
            names = [n.strip() for n in start.group(1).split(",")]
            unknown = [n for n in names if n not in INSTRUCTIONS]
            if unknown:
                raise GenerateError("line %d of the instructions names %s; the agents are %s"
                                    % (number, unknown[0] or "nothing", ", ".join(INSTRUCTIONS)))
        elif line.strip() == "<!-- end -->":
            if names is None:
                raise GenerateError("line %d of the instructions ends a part that never started" % number)
            names = None
        elif names is None or agent in names:
            out.append(line)
    if names is not None:
        raise GenerateError("the instructions have an <!-- only --> part with no <!-- end -->")
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip() + "\n"


# ---------------------------------------------------------------- MCP servers

def servers():
    """The shared list, refused if a value that should name an environment variable holds text instead."""
    found = read_json(ROOT / "shared" / "mcp-servers.json", {})
    for name, server in found.items():
        if ("command" in server) == ("url" in server):
            raise GenerateError("MCP server %s needs either a command or a url" % name)
        for part in ("env", "headers"):
            for key, value in server.get(part, {}).items():
                if not ONLY_REFERENCE.fullmatch(str(value)):
                    raise GenerateError("MCP server %s: %s in %s must name an environment variable, like ${MY_KEY}. "
                                        "A key does not belong in this file." % (name, key, part))
        if "url" in server and urlsplit(server["url"]).password:
            raise GenerateError("MCP server %s has a password in its url" % name)
    return found


def server_for(agent, server):
    """One server in the form an agent expects."""
    def value(text):
        return REFERENCE.sub(r"${env:\1}", text) if agent == "cursor" else text
    out = {}
    if agent == "claude":
        out["type"] = "http" if "url" in server else "stdio"
    elif agent == "cursor" and "command" in server:
        out["type"] = "stdio"
    for key in ("command", "url"):
        if key in server:
            out[key] = value(server[key])
    if server.get("args"):
        out["args"] = [value(a) for a in server["args"]]
    for key in ("env", "headers"):
        if server.get(key):
            out[key] = {k: value(v) for k, v in server[key].items()}
    return out


# ---------------------------------------------------------------- the files

def as_json(data):
    return json.dumps(data, indent=2) + "\n"


def wanted():
    """{path: text} of every file this tool writes."""
    s, source = settings(), ROOT / "shared" / "instructions.md"
    if not source.exists():
        raise GenerateError("there is no shared/instructions.md")
    text = source.read_text(encoding="utf-8").replace("{{python}}", s["python"])
    out = {name: NOTE % s["python"] + "\n\n" + instructions_for(agent, text) for agent, name in INSTRUCTIONS.items()}
    limit = ["--limit-kb", str(s["large_read_limit_kb"])]
    out[".claude/settings.json"] = as_json({"hooks": {"PreToolUse": [{"matcher": "Read", "hooks": [
        {"type": "command", "command": s["python"],
         "args": ["${CLAUDE_PROJECT_DIR}/hooks/claude_code.py"] + limit, "timeout": 10}]}]}})
    out[".cursor/hooks.json"] = as_json({"version": 1, "hooks": {"beforeReadFile": [
        {"command": " ".join([s["python"], "hooks/cursor.py"] + limit), "matcher": "Read", "timeout": 10}]}})
    found = servers()
    if found:
        for agent, name in (("claude", ".mcp.json"), ("cursor", ".cursor/mcp.json")):
            out[name] = as_json({"mcpServers": {n: server_for(agent, x) for n, x in found.items()}})
    return out


def as_yaml(data, indent=0):
    """Enough YAML for a configuration: mappings, lists and plain values. A JSON string is also a YAML string."""
    lines, pad = [], " " * indent
    for key, value in data.items():
        key = key if re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", key) else json.dumps(key)
        if isinstance(value, dict):
            lines += ["%s%s:" % (pad, key)] + as_yaml(value, indent + 2)
        elif isinstance(value, list) and value and isinstance(value[0], dict):
            lines.append("%s%s:" % (pad, key))
            for item in value:
                block = as_yaml(item, indent + 4)
                lines += [pad + "  - " + block[0].lstrip()] + block[1:]
        else:
            lines.append("%s%s: %s" % (pad, key, json.dumps(value)))
    return lines


def hermes_config():
    s = settings()
    command = '%s "%s" --limit-kb %d' % (s["python"], (ROOT / "hooks" / "hermes.py").as_posix(), s["large_read_limit_kb"])
    data = {"hooks": {"pre_tool_call": [{"matcher": "read_file", "command": command, "timeout": 10}]}}
    found = servers()
    if found:
        data["mcp_servers"] = {name: server_for("hermes", server) for name, server in found.items()}
    return "# Merge this into config.yaml in your Hermes home folder.\n" + "\n".join(as_yaml(data)) + "\n"


# ---------------------------------------------------------------- comparing and writing

def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def on_disk(name):
    path = ROOT / name
    # Git can change the line endings of a file on Windows. That is not an edit.
    return path.read_bytes().decode("utf-8", "replace").replace("\r\n", "\n") if path.exists() else None


def compare(files, record, by_hand):
    """[(path, state)] for every file that is not as it should be."""
    out = []
    for name in sorted(set(files) | set(record)):
        have, want = on_disk(name), files.get(name)
        if name in by_hand or have == want:
            continue
        if have is None:
            out.append((name, "missing"))
        elif name not in record:
            out.append((name, "not ours"))
        elif digest(have) != record[name]:
            out.append((name, "edited by hand"))
        else:
            out.append((name, "out of date" if want is not None else "no longer needed"))
    return out


HELP = {
    "not ours": "it was here before this tool. Move what you need into shared/ and delete it, or add its path to "
                "written_by_hand in shared/settings.json",
    "edited by hand": "move the change into shared/ and delete the file, then run this tool again",
}


def write():
    record_path = ROOT / "shared" / "generated.json"
    with turn(record_path):
        files, record, refused = wanted(), read_json(record_path, {}), 0
        by_hand = settings()["written_by_hand"]
        for name, state in compare(files, record, by_hand):
            if state in HELP:
                print("REFUSED %s: %s" % (name, HELP[state]), file=sys.stderr)
                refused += 1
            elif state == "no longer needed":
                (ROOT / name).unlink()
                print("removed %s" % name)
            else:
                (ROOT / name).parent.mkdir(parents=True, exist_ok=True)
                (ROOT / name).write_bytes(files[name].encode("utf-8"))
                print("wrote %s" % name)
        # Record a file only when it holds what this tool wrote. A refused file keeps its old record.
        new = {n: digest(t) for n, t in files.items() if n not in by_hand and on_disk(n) == t}
        new.update({n: d for n, d in record.items() if n not in new and n not in by_hand and on_disk(n) is not None})
        if new != record:
            record_path.write_bytes(as_json(dict(sorted(new.items()))).encode("utf-8"))
    print("%d file(s) refused" % refused if refused else "every file is up to date")
    return 1 if refused else 0


def check():
    found = compare(wanted(), read_json(ROOT / "shared" / "generated.json", {}), settings()["written_by_hand"])
    for name, state in found:
        print("%s: %s" % (name, state))
    print("%d problem(s)" % len(found))
    return 1 if found else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Write each agent's own files from the shared ones.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true", help="write nothing; exit code 1 if a file is out of step")
    group.add_argument("--print", dest="show", metavar="FILE", help="print one file, or hermes-config")
    a = parser.parse_args(argv)
    try:
        if a.show:
            files = dict(wanted(), **{"hermes-config": hermes_config()})
            if a.show not in files:
                raise GenerateError("choose one of: %s" % ", ".join(files))
            sys.stdout.buffer.write(files[a.show].encode("utf-8"))
            return 0
        return check() if a.check else write()
    except (GenerateError, FileBusy) as error:
        print("REFUSED: %s" % error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
