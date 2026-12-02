"""Answer the planner's question from the command line (spec 323): `rudnik answer <project> [--line N] [words...]`.

With no words it lists the project's open questions, numbered, as the board shows them. With words it answers question
N, or the only one, as the board's answer button does (spec 240): the line takes `(answer: <words>)`, the comment goes."""

import re

from rudnik import cli, project

from . import _tables, answer, entry  # pyright: ignore[reportPrivateUsage]

USAGE = "usage: rudnik answer <project> [--line N] [words...]"


def main(args: list[str]) -> int:
    """List the project's open questions, or answer one with the words."""
    name, rest = (args[0], args[1:]) if args else ("", [])
    told = rest[:1] == ["--line"]
    line, words = ("".join(rest[1:2]), rest[2:]) if told else ("", rest)
    if not name or told and not (re.fullmatch(r"[0-9]{1,6}", line) and words):
        raise cli.Refused(USAGE)
    if name not in project.projects():
        raise cli.Refused(f"{name}: no such project")
    asked = [each for each in _tables(entry(name).get("plan")) if each.get("asks")]
    if not words:
        for number, each in enumerate(asked, 1):
            print(f"{number}. {each['text']}: {each['asks']}")
        if not asked:
            print(f"{name}: no open question")
        return 0
    number = int(line) if line else 1 if len(asked) == 1 else 0
    if not 1 <= number <= len(asked):
        many = f"{len(asked)} questions are open; `rudnik answer {name}` lists them, --line N answers one"
        raise cli.Refused(f"{name}: {many if asked else 'no open question'}")
    chosen = asked[number - 1]
    answer(name, str(chosen["text"]), str(chosen["asks"]), " ".join(words))
    print(f"{name}: answered {chosen['text']}")
    return 0
