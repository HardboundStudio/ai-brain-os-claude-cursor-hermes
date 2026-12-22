# One AI brain (AI OS) for Claude Code, Cursor and Hermes Agent

People call a shared setup like this a brain or an AI operating system (AI OS). It is a set of small Python tools that lets Claude Code, Cursor and Hermes Agent work in one folder with the same instructions, the same shared files and the same guard. You write each thing once, and the tools turn it into the format each agent reads.

It is for people who run two or more coding agents on the same project and are tired of keeping their settings in step by hand. You need Python 3.9 or later. There is nothing else to install.

## Quick start

On macOS and Linux, type `python3` where these steps say `python`.

1. Download or clone this repository, copy its `shared`, `hooks` and `tools` folders into the folder your agents work in, and add the lines of its `.gitignore` to yours.
2. In that folder, put your own rules in `shared/instructions.md`. On Windows, also change `python3` to `python` in `shared/settings.json`.
3. Write the files for each agent: `python tools/generate.py`.
4. Make a list of open work for your project: `python tools/handover.py create my-project --name "My project"`.
5. Start Claude Code or Cursor in the folder. For Hermes, first do the one extra step under [Hermes](#hermes).

To check the tools on your computer first, run `python -m unittest discover tests` in this repository.

## What each agent supports

| | Claude Code | Cursor | Hermes Agent |
|---|---|---|---|
| Instruction file written here | `CLAUDE.md` ([docs](https://code.claude.com/docs/en/memory)) | `AGENTS.md` ([docs](https://docs.grok.com/build/agents-window/rules)) | `.hermes.md` ([docs](https://hermesagent.com/docs/user-guide/features/context-files)) |
| Hook that can refuse a read | `PreToolUse` in `.claude/settings.json` ([docs](https://code.claude.com/docs/en/hooks)) | `beforeReadFile` in `.cursor/hooks.json` ([docs](https://docs.grok.com/build/agents-window/hooks)) | `pre_tool_call` in its `config.yaml` ([docs](https://hermesagent.com/docs/user-guide/features/hooks)) |
| How the hook says no | `permissionDecision: "deny"` | `permission: "deny"` | `action: "block"` |
| MCP servers | `.mcp.json` ([docs](https://code.claude.com/docs/en/mcp)) | `.cursor/mcp.json` ([docs](https://docs.grok.com/build/agents-window/mcp)) | `mcp_servers` in its `config.yaml` ([docs](https://hermesagent.com/docs/reference/mcp-config-reference)) |
| Names an environment variable as | `${NAME}` | `${env:NAME}` | `${NAME}` or `${env:NAME}` |
| Where its settings live | in the folder | in the folder | in your Hermes home folder, for every folder |

Cursor's documentation has moved to docs.grok.com, where the desktop app is called the Agents Window of Grok Build. It still reads the `.cursor` folder. This repository covers that app. The terminal program described there, `grok`, has a different hook format and is not covered.

## One source of instructions

`shared/instructions.md` holds the rules. Most of them are for every agent. A part that is only for one goes between two markers:

```
<!-- only: cursor -->
Your name in the handover files is `cursor`.
<!-- end -->
```

`python tools/generate.py --check` writes nothing and exits with code 1 if a generated file was changed by hand, is out of date or is missing. Run it in your tests or before a commit. A file that was changed by hand, or that was there before you started, is not overwritten. The tool says what to do with it.

If you already keep a file such as `.claude/settings.json` with other settings in it, add its path to `written_by_hand` in `shared/settings.json`. Then print the generated version and copy the part you need:

```
python tools/generate.py --print .claude/settings.json
```

You may not need this part. All three agents can read an `AGENTS.md`: Claude Code reads it when there is no `CLAUDE.md` (version 2.1.277 or later), and Hermes when there is no `.hermes.md`. If your rules are the same for every agent, one `AGENTS.md` written by hand is simpler. The generator is for rules that differ between agents.

## One guard

`hooks/large_read.py` refuses a whole read of a text file over 25 KB and tells the agent to search it and read a part. For a Markdown file it also lists the headings and their line numbers. The limit is in `shared/settings.json`.

The guard is written once and knows nothing about any agent. Each agent has a short adapter, `hooks/claude_code.py`, `hooks/cursor.py` or `hooks/hermes.py`, that turns the agent's JSON into one form and turns the guard's answer back. To add a guard of your own, write a function that takes the same form and add it to the list in `hooks/adapter.py`.

If a guard breaks, the read goes through and a line is written to `hooks/hook-errors.log`. That suits a guard that saves context. It does not suit one that protects something, so do not use this one for security.

Cursor can also load the hooks in `.claude/settings.json`, and does so by default ([docs](https://docs.grok.com/build/agents-window/reference/third-party-hooks)). The Claude Code adapter makes no decision when the call comes from Cursor. To stop the second call, turn off the import in Cursor's settings under Agents, Third-Party Imports. That switch also covers plugins, skills and other settings.

## One list of MCP servers

Copy `shared/mcp-servers.example.json` to `shared/mcp-servers.json`, put your servers in it and run `python tools/generate.py`.

Keys stay in environment variables. The list holds only their names, such as `${EXAMPLE_API_KEY}`, and the generator refuses a value in `env` or `headers` that is anything else. It cannot recognise a key that you paste into `args` or a web address.

## Shared files

`tools/handover.py` keeps one list of open work for each project, and `tools/safe_edit.py` changes any other shared file. Both make each writer wait its turn, whichever agent it is, so two agents cannot save over each other's change.

```
python tools/handover.py index my-project
python tools/handover.py add my-project --from my-project --task "Add a sign-up link to the footer" --done "the link opens the sign-up page"
python tools/handover.py set my-project 1 --waits "cursor is working on it"
python tools/handover.py close my-project 1 --result "the link opens the sign-up page on the live site"
python tools/safe_edit.py append notes.md --text "..."
```

These two tools come from [claude-code-brain-ai-os](https://github.com/HardboundStudio/claude-code-brain-ai-os), which explains them in full and adds a memory for Claude Code.

## Hermes

[Hermes Agent](https://github.com/NousResearch/hermes-agent) by Nous Research joins the folder as a second worker. It reads the same rules, takes rows from the same handover files and saves through the same tools as the other agents.

1. Print its part of the configuration: `python tools/generate.py --print hermes-config`.
2. Merge that into `config.yaml` in your Hermes home folder. If the file already has a `hooks` or `mcp_servers` section, add the entries to it. Do not add the section twice.
3. Start `hermes chat` in this folder. The first time, it asks you to approve the hook. `hermes hooks list` shows whether it is approved.

- In the terminal, Hermes works in the folder you start it from. Sessions that come through its messaging gateway start in `terminal.cwd` from `config.yaml`, so set that to this folder if you use them ([docs](https://hermesagent.com/docs/user-guide/configuration)).
- Hermes loads only one kind of instruction file, and `.hermes.md` comes first. It does not also load the `AGENTS.md` that is here for Cursor.
- Its hooks apply in every folder, so the adapter judges only files inside this one.
- Hermes already limits one read to about 100,000 characters. This guard sets a lower limit.
- Hermes keeps its own [memory](https://hermesagent.com/docs/user-guide/features/memory) in its home folder, where the other agents do not look. The example instructions tell each agent to put what it learns about the project in a shared file.
- Hermes finds the names of MCP keys in its own `.env` file first, then in the environment.

## Limits

- The adapters are tested with sample input built from each agent's documentation. The tests do not start any of the agents. After setup, ask each one to read a long file and see that it is refused.
- Cursor's hook receives the text of a read and no line numbers. The adapter treats text that is shorter than the file as a part. The documentation says the hook gets the full contents. If Cursor sends the whole file even when the agent asked for a part, the guard refuses that too. In that case raise the limit.
- Cursor's documentation shows no way for this hook to give its reason to the agent, only to the user. The adapter sends the reason in both fields.
- Only Claude Code says when a read comes from a subagent, so only there may a subagent read a whole file.
- The guard sees the agent's read tool. It does not see a file that is printed with a shell command.
- The instruction files are guidance. An agent normally follows them, but only the hook is enforced.
- Marking a row as yours is a convention. If two agents mark one row at the same moment, the second mark stays.
- The locks work between programs that use these tools, on one computer. An editor, or an agent's own edit tool, does not wait for them.

## Licence

MIT. See [LICENSE](LICENSE).

Made by [Hardbound Studio](https://hardboundstudio.com/?utm_source=github&utm_medium=readme&utm_campaign=ai-brain-os-claude-cursor-hermes), private apps bought once.
