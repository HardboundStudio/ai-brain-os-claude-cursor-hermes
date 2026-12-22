# Working in this folder

More than one coding agent works in this folder, sometimes at the same time. Everything here
applies to each of them. Replace the example lines with your own.

## About this project

- Example: this is the website of a community garden. The pages are in `site/`.
- Example: run the tests with `npm test` before you say that something works.

## At the start of a session

1. Run `{{python}} tools/handover.py index <project>` and read the result. It lists the open work.
2. Open only the rows you will work, with `{{python}} tools/handover.py show <project> <no>`.
3. If a row waits on another agent, choose a different row. Otherwise mark it as yours:
   `{{python}} tools/handover.py set <project> <no> --waits "<your name> is working on it"`

## While you work

1. Other agents may be writing here now. Change files that several agents share with
   `{{python}} tools/safe_edit.py`, and read the part you will change just before you change it.
   `handovers/` is written only by `{{python}} tools/handover.py`.
2. This file is generated. To change a rule, change `shared/instructions.md` and run
   `{{python}} tools/generate.py`.
3. Put what you learn about the project in a shared file. Your own memory is not visible to the
   other agents.

## Before you stop

1. Close a finished row with the proof:
   `{{python}} tools/handover.py close <project> <no> --result "what was done, and how you know"`
2. For a row that is still open, clear your name with `--waits none` and write where you stopped:
   `{{python}} tools/handover.py resume <project> --text "..."`

<!-- only: claude -->
## For Claude Code

- When a question means reading many files, send a subagent and ask it for the answer only.
<!-- end -->

<!-- only: cursor -->
## For Cursor

- Your name in the handover files is `cursor`.
<!-- end -->

<!-- only: hermes -->
## For Hermes

- Your name in the handover files is `hermes`.
- Run the tools above with your terminal tool, from this folder.
<!-- end -->
