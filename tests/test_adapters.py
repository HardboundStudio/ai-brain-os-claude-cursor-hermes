"""The three adapters, run as each agent runs them: its JSON on standard input, its answer on standard output.

The files in payloads/ follow the published formats. No agent is started here.

    claude_code.json   the common input fields and the Read input at https://code.claude.com/docs/en/hooks
    cursor.json        the common schema and beforeReadFile at https://cursor.com/docs/hooks
    hermes.json        the JSON wire protocol at https://hermesagent.com/docs/user-guide/features/hooks,
                       with read_file in place of the terminal call it shows
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
LONG = "# Title\n" + "text\n" * 10000 + "## Part two\n"


class Adapters(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name) / "my folder"       # a space, because real folders have them
        shutil.copytree(REPO / "hooks", self.folder / "hooks",
                        ignore=shutil.ignore_patterns("__pycache__", "hook-errors.log"))
        self.long, self.short = self.folder / "long.md", self.folder / "short.md"
        self.long.write_text(LONG, encoding="utf-8")
        self.short.write_text("# Title\n", encoding="utf-8")
        self.log = self.folder / "hooks" / "hook-errors.log"

    def raw(self, agent, data, *args):
        run = subprocess.run([sys.executable, str(self.folder / "hooks" / (agent + ".py"))] + list(args), input=data,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual((run.returncode, run.stderr), (0, b""))
        return json.loads(run.stdout.decode("utf-8")) if run.stdout.strip() else None

    def ask(self, agent, *args, tool_input=None, **fields):
        payload = json.loads((REPO / "tests" / "payloads" / (agent + ".json")).read_text(encoding="utf-8"))
        payload.update(fields)
        payload.get("tool_input", {}).update(tool_input or {})
        return self.raw(agent, json.dumps(payload).encode("utf-8"), *args)

    def claude(self, path, *args, fields=None, **wanted):
        return self.ask("claude_code", *args, tool_input=dict(wanted, file_path=str(path)), **(fields or {}))

    def cursor(self, path, content):
        return self.ask("cursor", file_path=str(path), content=content)

    def hermes(self, path, tool="read_file", **wanted):
        return self.ask("hermes", tool_input=dict(wanted, path=str(path)), cwd=str(self.folder), tool_name=tool)

    def test_claude_code(self):
        out = self.claude(self.long)["hookSpecificOutput"]
        self.assertEqual((out["hookEventName"], out["permissionDecision"]), ("PreToolUse", "deny"))
        self.assertIn("line 10002: ## Part two", out["permissionDecisionReason"])
        self.assertIn("subagent", out["permissionDecisionReason"])
        self.assertIsNone(self.claude(self.short))
        self.assertIsNone(self.claude(self.long, offset=10, limit=20))
        self.assertIsNone(self.claude(self.long, "--limit-kb", "900"))
        self.assertIsNone(self.claude(self.long, fields={"agent_id": "a1"}))
        self.assertIsNone(self.claude(self.long, fields={"tool_name": "Edit"}))

    def test_claude_code_adapter_leaves_cursor_calls_to_the_cursor_adapter(self):
        self.assertIsNone(self.claude(self.long, fields={"cursor_version": "1.7.2"}))

    def test_cursor(self):
        out = self.cursor(self.long, LONG)
        self.assertEqual(out["permission"], "deny")
        self.assertIn("line 10002: ## Part two", out["user_message"])
        self.assertNotIn("subagent", out["user_message"])
        self.assertEqual(self.cursor(self.short, "# Title\n"), {"permission": "allow"})
        self.assertEqual(self.cursor(self.long, "text\ntext\n"), {"permission": "allow"})

    def test_cursor_line_endings_do_not_make_a_whole_read_look_like_a_part(self):
        self.long.write_bytes(LONG.replace("\n", "\r\n").encode("utf-8"))
        for content in (LONG, LONG.replace("\n", "\r\n"), LONG.rstrip("\n")):
            self.assertEqual(self.cursor(self.long, content)["permission"], "deny")

    def test_hermes(self):
        out = self.hermes(self.long)
        self.assertEqual(out["action"], "block")
        self.assertIn("line 10002: ## Part two", out["message"])
        self.assertEqual(self.hermes("long.md")["action"], "block")         # a path relative to cwd
        self.assertEqual(self.hermes(self.long, offset=1)["action"], "block")
        self.assertEqual(self.hermes(self.short), {})
        self.assertEqual(self.hermes(self.long, offset=10, limit=20), {})
        self.assertEqual(self.hermes(self.long, tool="terminal"), {})

    def test_hermes_files_in_other_folders_are_not_judged(self):
        other = self.folder.parent / "other.md"
        other.write_text(LONG, encoding="utf-8")
        self.assertEqual(self.hermes(other), {})
        self.assertEqual(self.hermes("../other.md"), {})

    def test_binary_and_missing_files_are_allowed(self):
        self.long.write_bytes(b"\x89PNG\r\n\x1a\n\0\0" + b"x" * 90000)
        for path in (self.long, self.folder / "missing.md"):
            self.assertIsNone(self.claude(path))
            self.assertEqual(self.cursor(path, None), {"permission": "allow"})
            self.assertEqual(self.hermes(path), {})

    def test_input_that_is_not_json_is_allowed_and_logged(self):
        for agent, allowed in (("claude_code", None), ("cursor", {"permission": "allow"}), ("hermes", {})):
            self.assertEqual(self.raw(agent, b"not json"), allowed)
            self.assertIn(agent + ": allowed", self.log.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
