"""generate.py: what each agent gets, and the files it refuses to overwrite."""
import contextlib
import io
import json
import shlex
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
import generate as G  # noqa: E402


class Generate(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(setattr, G, "ROOT", G.ROOT)
        G.ROOT = Path(folder.name) / "my folder"
        (G.ROOT / "shared").mkdir(parents=True)
        for name in ("instructions.md", "settings.json"):
            shutil.copy(REPO / "shared" / name, G.ROOT / "shared" / name)

    def run_tool(self, *args):
        """(exit code, everything printed)"""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = G.main(list(args))
        return code, out.getvalue()

    def text(self, name):
        return (G.ROOT / name).read_text(encoding="utf-8")

    def put(self, name, text):
        (G.ROOT / name).parent.mkdir(exist_ok=True)
        (G.ROOT / name).write_text(text, encoding="utf-8")

    def servers(self, **servers):
        self.put("shared/mcp-servers.json", json.dumps(servers))

    def test_each_agent_gets_the_shared_rules_and_its_own(self):
        self.assertEqual(self.run_tool("--check")[0], 1)
        self.assertEqual(self.run_tool()[0], 0)
        self.assertEqual(self.run_tool("--check")[0], 0)
        titles = {"CLAUDE.md": "## For Claude Code", "AGENTS.md": "## For Cursor", ".hermes.md": "## For Hermes"}
        for name in titles:
            text = self.text(name)
            self.assertIn("## Before you stop", text)
            self.assertEqual([t for t in titles.values() if t in text], [titles[name]])
            self.assertNotIn("{{", text)
            self.assertNotIn("<!-- only", text)

    def test_a_hand_edit_fails_the_check_and_is_not_overwritten(self):
        self.run_tool()
        self.put("AGENTS.md", self.text("AGENTS.md") + "\nA new rule.\n")
        code, said = self.run_tool("--check")
        self.assertEqual((code, "AGENTS.md: edited by hand" in said), (1, True))
        self.put("shared/instructions.md", "# New\n")
        code, said = self.run_tool()
        self.assertEqual((code, "REFUSED AGENTS.md" in said), (1, True))
        self.assertIn("A new rule.", self.text("AGENTS.md"))
        self.assertIn("# New", self.text("CLAUDE.md"))
        self.assertIn("AGENTS.md: edited by hand", self.run_tool("--check")[1])
        (G.ROOT / "AGENTS.md").unlink()
        self.assertEqual(self.run_tool()[0], 0)
        self.assertEqual(self.run_tool("--check")[0], 0)

    def test_a_changed_source_is_out_of_date_and_not_a_hand_edit(self):
        self.run_tool()
        self.put("shared/instructions.md", "# New\n")
        self.assertIn("CLAUDE.md: out of date", self.run_tool("--check")[1])

    def test_line_endings_changed_by_git_are_not_an_edit(self):
        self.run_tool()
        path = G.ROOT / "CLAUDE.md"
        path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
        self.assertEqual(self.run_tool("--check")[0], 0)

    def test_a_file_that_was_here_first_is_kept(self):
        self.put("CLAUDE.md", "mine\n")
        self.put(".claude/settings.json", "{}\n")
        code, said = self.run_tool()
        self.assertEqual((code, "REFUSED CLAUDE.md" in said), (1, True))
        self.assertEqual((self.text("CLAUDE.md"), self.text(".claude/settings.json")), ("mine\n", "{}\n"))
        self.put("shared/settings.json", json.dumps({"written_by_hand": ["CLAUDE.md", ".claude/settings.json"]}))
        self.assertEqual(self.run_tool()[0], 0)
        self.assertEqual(self.run_tool("--check")[0], 0)
        self.assertEqual(self.text("CLAUDE.md"), "mine\n")

    def test_broken_parts_in_the_instructions(self):
        for text in ("<!-- only: cursor -->\na\n", "a\n<!-- end -->\n", "<!-- only: curser -->\na\n<!-- end -->\n",
                     "<!-- only: cursor -->\n<!-- only: claude -->\n<!-- end -->\n"):
            self.put("shared/instructions.md", text)
            self.assertEqual(self.run_tool()[0], 2, text)
        self.assertFalse((G.ROOT / "CLAUDE.md").exists())

    def test_the_hook_files_name_adapters_that_exist(self):
        self.put("shared/settings.json", json.dumps({"python": "python", "large_read_limit_kb": 40}))
        self.run_tool()
        claude = json.loads(self.text(".claude/settings.json"))["hooks"]["PreToolUse"][0]["hooks"][0]
        cursor = json.loads(self.text(".cursor/hooks.json"))["hooks"]["beforeReadFile"][0]["command"].split()
        self.assertEqual(claude["args"][1:], ["--limit-kb", "40"])
        self.assertEqual(cursor[0], "python")
        for script in (claude["args"][0].replace("${CLAUDE_PROJECT_DIR}/", ""), cursor[1]):
            self.assertTrue((REPO / script).is_file(), script)

    def test_one_server_list_in_three_forms(self):
        shutil.copy(REPO / "shared" / "mcp-servers.example.json", G.ROOT / "shared" / "mcp-servers.json")
        self.assertEqual(self.run_tool()[0], 0)
        claude = json.loads(self.text(".mcp.json"))["mcpServers"]
        cursor = json.loads(self.text(".cursor/mcp.json"))["mcpServers"]
        self.assertEqual((claude["example-local"]["type"], claude["example-remote"]["type"]), ("stdio", "http"))
        self.assertEqual(claude["example-remote"]["headers"]["Authorization"], "Bearer ${EXAMPLE_TOKEN}")
        self.assertEqual(cursor["example-remote"]["headers"]["Authorization"], "Bearer ${env:EXAMPLE_TOKEN}")
        self.assertEqual(cursor["example-local"]["env"], {"EXAMPLE_API_KEY": "${env:EXAMPLE_API_KEY}"})
        (G.ROOT / "shared" / "mcp-servers.json").unlink()
        self.assertIn(".mcp.json: no longer needed", self.run_tool("--check")[1])
        self.run_tool()
        self.assertFalse((G.ROOT / ".mcp.json").exists())

    def test_a_key_in_the_server_list_is_refused_and_not_repeated(self):
        for server in ({"command": "x", "env": {"KEY": "abc123"}}, {"command": "x", "env": {"KEY": "abc123${KEY}"}},
                       {"url": "https://mcp.example.com", "headers": {"Authorization": "Bearer abc123"}}):
            self.servers(one=server)
            code, said = self.run_tool()
            self.assertEqual((code, "abc123" in said), (2, False))
        self.servers(one={"args": ["x"]})
        self.assertEqual(self.run_tool()[0], 2)

    def test_the_hermes_part(self):
        shutil.copy(REPO / "shared" / "mcp-servers.example.json", G.ROOT / "shared" / "mcp-servers.json")
        text = G.hermes_config()
        command = json.loads(next(line for line in text.splitlines() if "command:" in line and "hermes.py" in line)
                             .split("command: ", 1)[1])
        self.assertEqual(shlex.split(command)[1:], [(G.ROOT / "hooks" / "hermes.py").as_posix(), "--limit-kb", "25"])
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML is not installed, so the YAML is not parsed")
        data = yaml.safe_load(text)
        self.assertEqual(data["hooks"]["pre_tool_call"], [{"matcher": "read_file", "command": command, "timeout": 10}])
        self.assertEqual(data["mcp_servers"]["example-local"],
                         {"command": "python3", "args": ["/path/to/your_server.py"],
                          "env": {"EXAMPLE_API_KEY": "${EXAMPLE_API_KEY}"}})
        self.assertEqual(set(data["mcp_servers"]["example-remote"]), {"url", "headers"})


if __name__ == "__main__":
    unittest.main()
