"""What the three adapters share: read the agent's JSON, ask every guard, print the agent's answer.

An adapter supplies two functions:

    to_call(payload)    turns the agent's JSON into a `call` (see large_read.py), or returns None
                        when the guards have nothing to say about it
    to_answer(reason)   turns a refusal, or None for "allowed", into the agent's JSON, or returns
                        None to print nothing

A guard that breaks must not stop the work, so an error allows the call and writes a line to
hook-errors.log. A hook that fails silently looks the same as one that works.
"""
import argparse
import json
import os
import sys

import large_read

GUARDS = [large_read.check]
HERE = os.path.dirname(os.path.abspath(__file__))


def log_error(name, error):
    try:
        with open(os.path.join(HERE, "hook-errors.log"), "a", encoding="utf-8") as f:
            f.write("%s: allowed a call it could not judge (%r)\n" % (name, error))
    except OSError:
        pass


def names_a_part(offset, limit):
    """True when a read asks for part of a file. Starting at line 1 with no limit is the whole file."""
    return bool(limit) or offset not in (None, 0, 1)


def run(name, to_call, to_answer):
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit-kb", type=int, default=25)
    options = vars(parser.parse_args())
    reason = None
    try:
        call = to_call(json.loads(sys.stdin.buffer.read().decode("utf-8-sig")))
        if call:
            reason = next(filter(None, (guard(call, options) for guard in GUARDS)), None)
    except Exception as error:
        log_error(name, error)
    answer = to_answer(reason)
    if answer is not None:
        print(json.dumps(answer))
    return 0
