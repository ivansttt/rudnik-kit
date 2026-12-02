"""A plan line is cut into specs, or one question (spec 035): `plan.cut(project)` walked end to end.

Each walk runs with no sandbox, the kit's home as the host's, a bare remote as the project's and the kit's
scripted `claude` as the one plan seat. A fake's answer may push to the remote first, which is how a test
changes main "while the model answers".
"""

import importlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
for path in (ROOT, HERE):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit

from rudnik import call, conf, order, project, seats, spec

ORDER = "specs/ORDER.md"
PLAN = "PLAN.md"
HEADING = "## The field notebook"
FIRST = "- [ ] search the notes by tag"
SECOND = "- [ ] export the notes as one zip file"
PLAN_TEXT = (
    "# Plan\n"
    "\n"
    f"{HEADING}\n"
    "\n"
    f"{FIRST}\n"
    f"{SECOND}\n"
    "\n"
    "The notebook stays plain text;  two spaces here, and a tab\there, are the user's own.\n"
)
ONE_LINE = "- [ ] pick a store for the notes"
ONE_PLAN = f"# Plan\n\n{HEADING}\n\n{ONE_LINE}\n\nWords of the user's own.\n"
SETTINGS = 'check = "true"\n'
VENDOR_PREFIXES = (
    "ANTHROPIC_",
    "OPENAI_",
    "CLAUDE",
    "CODEX",
    "DEEPSEEK",
    "KIMI",
    "MOONSHOT",
)
IDENTITY = "-c user.name=kit -c user.email=kit@example.invalid"
FOUR_FILES = "names 4 files, more than 3"
FIVE_FILES = "names 5 files, more than 3"


def _plan() -> ModuleType:
    return importlib.import_module("rudnik.plan")


def _text(slug: str, files: list[str]) -> str:
    """A spec text inside every bound unless files push it out."""
    return "\n".join(
        [
            f"# The {slug}",
            "",
            "## Size: ~40 lines",
            "",
            "## What",
            f"The {slug} does one thing, because the user asked for it.",
            "",
            "## Acceptance",
            f"- [ ] `test_{slug.replace('-', '_')}` passes.",
            "- [ ] `just check` is green.",
            "",
            "## Files",
            *[f"- {p}" for p in files],
            "",
        ]
    )


def _spec(sid: str, slug: str, needs: list[str], files: list[str]) -> dict[str, object]:
    return {"id": sid, "slug": slug, "needs": needs, "text": _text(slug, files)}


def _pair(slug: str) -> list[str]:
    stem = slug.replace("-", "_")
    return [f"rudnik/{stem}.py", f"tests/test_{stem}.py"]


def _say(answer: object) -> str:
    """A scripted answer that prints answer as JSON on stdout and exits 0."""
    return f"printf '%s\\n' {shlex.quote(json.dumps(answer))}"


def _specs_answer(*specs: dict[str, object]) -> str:
    return _say({"specs": list(specs)})


def _git(cwd: Path | None, *args: str) -> str:
    done = subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, f"git {args}: {done.stderr}"
    return done.stdout


def _show(bare: Path, path: str, ref: str = "main") -> str | None:
    done = subprocess.run(
        ["git", "--git-dir", str(bare), "show", f"{ref}:{path}"],
        capture_output=True,
        text=True,
        check=False,
    )
    return done.stdout if done.returncode == 0 else None


def _head(bare: Path) -> str:
    return _git(None, "--git-dir", str(bare), "rev-parse", "main").strip()


def _subject(bare: Path, ref: str = "main") -> str:
    return _git(None, "--git-dir", str(bare), "log", "-1", "--format=%s", ref).strip()


def _tree(bare: Path, ref: str = "main") -> list[str]:
    out = _git(None, "--git-dir", str(bare), "ls-tree", "-r", "--name-only", ref)
    return sorted(out.splitlines())


def _changed(bare: Path) -> list[str]:
    """The paths main's last commit changed."""
    out = _git(None, "--git-dir", str(bare), "diff", "--name-only", "main~1", "main")
    return sorted(out.splitlines())


def _order(bare: Path) -> order.Order:
    text = _show(bare, ORDER)
    assert text is not None, "main has no order file"
    return order.Order(text)


def _cutting(bare: Path) -> list[str]:
    return [line for line in _order(bare).lines if line.startswith("cutting")]


def _push(
    bare: Path, edit: Callable[[dict[str, str | None]], None], message: str
) -> None:
    """Commit edit's change to main's files from a clone of the test's own and push it."""
    with tempfile.TemporaryDirectory() as scratch:
        work = Path(scratch) / "w"
        _git(None, "clone", "-q", str(bare), str(work))
        files: dict[str, str | None] = {}
        edit(files)
        for name, text in files.items():
            target = work / name
            if text is None:
                target.unlink()
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(text, encoding="utf-8")
        _git(work, "add", "-A")
        _git(work, *IDENTITY.split(), "commit", "-qm", message)
        _git(work, "push", "-q", "origin", "HEAD:main")


def _first(bare: Path, then: str, work: Path, edit: str, message: str) -> str:
    """A fake's answer that first pushes edit (shell, run in a clone of bare) to main, then runs then."""
    w, b = shlex.quote(str(work)), shlex.quote(str(bare))
    return (
        f"( set -e; rm -rf {w}; git clone -q {b} {w}; cd {w}; {edit}; git add -A; "
        f"git {IDENTITY} commit -qm {shlex.quote(message)}; git push -q origin HEAD:main ) >&2 || exit 9\n"
        f"{then}"
    )


def _box(tmp: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The kit's home as the host's, no sandbox, and Claude the one seat with a login."""
    env = kit.home(tmp)
    for name in ("HOME", "PATH", "RUDNIK_CONFIG", "RUDNIK_STATE"):
        monkeypatch.setenv(name, env[name])
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "0")
    for name in list(os.environ):
        if name.startswith(VENDOR_PREFIXES):
            monkeypatch.delenv(name)
    monkeypatch.setattr(call, "before", [])
    conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')
    conf.write_atomic(seats.keys_path(), "CLAUDE_CODE_OAUTH_TOKEN=kit-claude-token\n")


def _project(
    tmp: Path, name: str, plan: str, order_text: str = "next 1\n", **files: str
) -> Path:
    """A bare remote whose main holds the plan, the order and files, cloned as the kit's project `name`."""
    bare = kit.remote(
        tmp / f"remote-{name}",
        {PLAN: plan, ORDER: order_text, ".rudnik.toml": SETTINGS, **files},
    )
    main = conf.state_dir() / name / "main"
    main.parent.mkdir(parents=True, exist_ok=True)
    _ = kit.clone(bare, main, kit.home(tmp))
    return bare


def _fake(tmp: Path, *answers: str) -> None:
    """tmp/bin/claude: answers --version itself (finding a seat spends no answer), else is the kit's model."""
    models = tmp / "models"
    shutil.rmtree(models / "calls" / "claude", ignore_errors=True)
    real = kit.model(models, "claude", *answers)
    shim = tmp / "bin" / "claude"
    shim.write_text(
        "#!/bin/sh\n"
        'if [ "$1" = "--version" ]; then echo "2.0.0"; exit 0; fi\n'
        f'exec {shlex.quote(str(real))} "$@"\n',
        encoding="utf-8",
    )
    shim.chmod(0o755)


def _calls(tmp: Path) -> int:
    return len(list((tmp / "models" / "calls" / "claude").glob("*.claim")))


def _prompt(tmp: Path, n: int) -> str:
    folder = tmp / "models" / "calls" / "claude"
    return (folder / f"{n}.prompt").read_text(encoding="utf-8") + (
        folder / f"{n}.argv"
    ).read_text(encoding="utf-8")


def _answered(got: object) -> str:
    """What the run answers: the state it names."""
    return got if isinstance(got, str) else str(getattr(got, "state", got))


def _marked(before: str, after: str, line: str, names: list[str]) -> None:
    """after is before with only `line` changed: the line, then the mark of names at its end."""
    old, new = before.splitlines(keepends=True), after.splitlines(keepends=True)
    assert len(new) == len(old), after
    index = [body.rstrip("\n") for body in old].index(line)
    mark = f"<!-- spec {', '.join(names)} -->"
    for at, (was, now) in enumerate(zip(old, new, strict=True)):
        if at != index:
            assert now == was, (
                f"line {at} of the plan was rewritten: {was!r} -> {now!r}"
            )
    got = new[index]
    assert got.endswith("\n") == old[index].endswith("\n"), got
    body = got.rstrip("\n")
    assert body.startswith(line) and body.endswith(mark), body
    assert body[len(line) : -len(mark)].strip() == "", body


def _asked(before: str, after: str, line: str) -> str:
    """after is before with exactly one line added, a comment under `line`; the comment."""
    old, new = before.splitlines(keepends=True), after.splitlines(keepends=True)
    assert len(new) == len(old) + 1, after
    index = [body.rstrip("\n") for body in old].index(line)
    comment = new[index + 1]
    assert new[: index + 1] + new[index + 2 :] == old, after
    assert comment.endswith("\n"), comment
    comment = comment.rstrip("\n")
    assert comment.startswith("<!-- rudnik asks:") and comment.endswith("-->"), comment
    assert "--" not in comment[len("<!--") : -len("-->")], comment
    return comment


def test_a_third_ask_whose_answer_goes_stale_lands_the_kit_question(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two cuts of the line get no answer; the third gets a spec whose need is withdrawn meanwhile (spec 182)."""
    _box(tmp_path, monkeypatch)
    plan = _plan()
    bare = _project(
        tmp_path,
        "stale",
        ONE_PLAN,
        "next 2\n001-store ready\n",
        **{"specs/001-store.md": _text("store", _pair("store"))},
    )
    _fake(tmp_path)
    for _ in range(2):
        _ = plan.cut("stale")
    needs = _specs_answer(_spec("a", "alpha-part", ["001-store"], _pair("alpha-part")))
    withdraw = f"sed -i 's/^001-store ready$/001-store withdrawn/' {ORDER}"
    _fake(tmp_path, _first(bare, needs, tmp_path / "w-stale", withdraw, "withdrawn"))
    got = plan.cut("stale")
    assert _answered(got) == "asked", got
    after = _show(bare, PLAN)
    assert after is not None
    assert "no spec in three asks" in _asked(ONE_PLAN, after, ONE_LINE)
    assert plan.first_line(after) is None
    assert _cutting(bare) == []
    assert _show(bare, "specs/002-alpha-part.md") is None


def test_a_cut_of_another_line_keeps_the_count_of_an_unchanged_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two asks of a line, a cut of a line added above it, then the line's third ask is its last (spec 182)."""
    _box(tmp_path, monkeypatch)
    plan = _plan()
    bare = _project(tmp_path, "above", ONE_PLAN)
    _fake(tmp_path)
    for _ in range(2):
        _ = plan.cut("above")
    above = ONE_PLAN.replace(ONE_LINE, f"{FIRST}\n{ONE_LINE}")
    _push(bare, lambda files: files.update({PLAN: above}), "the user adds a line above")
    _fake(tmp_path, _specs_answer(_spec("a", "alpha-part", [], _pair("alpha-part"))))
    _ = plan.cut("above")
    cut = _show(bare, PLAN)
    assert cut is not None
    assert FIRST not in str(plan.first_line(cut)), cut
    _fake(tmp_path)
    _ = plan.cut("above")
    after = _show(bare, PLAN)
    assert after is not None
    assert "no spec in three asks" in _asked(cut, after, ONE_LINE)
    assert plan.first_line(after) is None, "the line got a fourth ask"


EXPORT = "- [ ] add export"
DESKTOP_MOBILE = f"## Desktop\n{EXPORT}\n## Mobile\n{EXPORT}\n"


def test_a_landed_line_leaves_no_asks_to_its_twin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Desktop's line gets two asks with no answer and lands specs on its third; Mobile's twin starts at one (spec 182)."""
    _box(tmp_path, monkeypatch)
    plan = _plan()
    bare = _project(tmp_path, "twins", f"# Plan\n\n{DESKTOP_MOBILE}")
    _fake(tmp_path)
    for _ in range(2):
        _ = plan.cut("twins")
    _fake(tmp_path, _specs_answer(_spec("a", "alpha-part", [], _pair("alpha-part"))))
    _ = plan.cut("twins")
    cut = _show(bare, PLAN)
    assert cut is not None
    assert plan.first_line(cut) == (5, EXPORT), cut
    _fake(tmp_path)
    for ask in (1, 2):
        _ = plan.cut("twins")
        assert _show(bare, PLAN) == cut, f"Mobile's ask {ask} became a question"
    _ = plan.cut("twins")
    after = _show(bare, PLAN)
    assert after is not None
    assert "no spec in three asks" in _asked(cut, after, EXPORT)


def test_a_claimed_line_with_a_twin_that_changes_while_the_model_answers_is_lost_for_specs_and_a_question(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The run claims Desktop's line; while the model answers, the user rewrites it or deletes it. Mobile's line
    has the same text but is not the line read: nothing is committed and the run answers lost, for specs and a question.
    """
    _box(tmp_path, monkeypatch)
    plan = _plan()
    specs = _specs_answer(_spec("a", "alpha-part", [], _pair("alpha-part")))
    question = _say({"question": "Which format?", "options": ["csv", "zip"]})
    rewritten = DESKTOP_MOBILE.replace(EXPORT, "- [ ] add CSV export", 1)
    deleted = DESKTOP_MOBILE.replace(f"{EXPORT}\n", "", 1)
    cases = [
        ("rewritten-specs", rewritten, specs),
        ("rewritten-asked", rewritten, question),
        ("deleted-specs", deleted, specs),
        ("deleted-asked", deleted, question),
    ]
    for name, edited, answer in cases:
        bare = _project(tmp_path, name, DESKTOP_MOBILE)
        message = f"the user edits Desktop's line: {name}"
        _fake(
            tmp_path,
            _first(
                bare,
                answer,
                tmp_path / f"w-{name}",
                f"printf '%s' {shlex.quote(edited)} > {PLAN}",
                message,
            ),
        )

        got = plan.cut(name)

        assert _answered(got) == "lost", (name, got)
        after = _show(bare, PLAN)
        assert after is not None, name
        mobile = after.splitlines()[after.splitlines().index("## Mobile") + 1]
        assert mobile == EXPORT, (name, after)
        assert "<!-- spec" not in after, (name, after)
        assert after == edited, (name, after)
        assert _show(bare, "specs/001-alpha-part.md") is None, name
        assert _subject(bare) == message, (name, "the run committed")


def test_a_plan_line_becomes_specs_in_one_commit_and_the_users_words_stay(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _box(tmp_path, monkeypatch)
    plan = _plan()
    bare = _project(tmp_path, "notes", PLAN_TEXT)
    a = _spec("a", "alpha-part", [], _pair("alpha-part"))
    b = _spec("b", "beta-part", ["a"], _pair("beta-part"))
    c = _spec("c", "gamma-part", [], _pair("gamma-part"))
    _fake(tmp_path, _specs_answer(a, b), _specs_answer(c))
    start = _head(bare)

    _ = plan.cut("notes")

    assert _calls(tmp_path) == 1
    asked = _prompt(tmp_path, 1)
    assert FIRST.removeprefix("- [ ] ") in asked, asked
    assert HEADING.removeprefix("## ") in asked, asked
    # The claim's commit on the start, then one commit of the specs, the mark and the order.
    assert _git(None, "--git-dir", str(bare), "rev-parse", "main~2").strip() == start, (
        "the specs, the mark and the order are not one commit on the claim's"
    )
    names = ["001-alpha-part", "002-beta-part"]
    assert _changed(bare) == sorted([PLAN, ORDER, *[f"specs/{n}.md" for n in names]]), (
        _changed(bare)
    )
    first, second = (_show(bare, f"specs/{n}.md") for n in names)
    assert first is not None and second is not None
    assert spec.files(first) == _pair("alpha-part")
    assert spec.depends(second) == ["001-alpha-part"], second
    states = _order(bare).specs()
    assert states == {"001-alpha-part": ["ready"], "002-beta-part": ["ready"]}, states
    assert "next 3" in _order(bare).lines and "next 1" not in _order(bare).lines
    assert _cutting(bare) == []
    once = _show(bare, PLAN)
    assert once is not None
    _marked(PLAN_TEXT, once, FIRST, names)

    # The second cut takes the second line; the first stays as the first cut left it.
    _ = plan.cut("notes")
    assert _calls(tmp_path) == 2
    assert SECOND.removeprefix("- [ ] ") in _prompt(tmp_path, 2)
    twice = _show(bare, PLAN)
    assert twice is not None
    _marked(once, twice, SECOND, ["003-gamma-part"])
    assert _show(bare, "specs/003-gamma-part.md") is not None
    assert "next 4" in _order(bare).lines and _cutting(bare) == []

    # A third finds no line, asks no one and commits nothing.
    done = _head(bare)
    _ = plan.cut("notes")
    assert _calls(tmp_path) == 2
    assert _head(bare) == done


def test_a_faulty_answer_becomes_a_question_and_a_stale_or_replaced_run_commits_no_spec(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _box(tmp_path, monkeypatch)
    plan = _plan()
    good = _specs_answer(_spec("a", "alpha-part", [], _pair("alpha-part")))
    four = _specs_answer(
        _spec(
            "a",
            "alpha-part",
            [],
            ["rudnik/a1.py", "rudnik/a2.py", "rudnik/a3.py", "tests/test_a.py"],
        )
    )
    five = _specs_answer(
        _spec(
            "a",
            "alpha-part",
            [],
            [
                "rudnik/b1.py",
                "rudnik/b2.py",
                "rudnik/b3.py",
                "rudnik/b4.py",
                "tests/test_b.py",
            ],
        )
    )

    # Four files, then a good spec: the role asks once more with the bound, and the good spec lands.
    bare = _project(tmp_path, "mended", ONE_PLAN)
    _fake(tmp_path, four, good)
    _ = plan.cut("mended")
    assert _calls(tmp_path) == 2
    assert FOUR_FILES in _prompt(tmp_path, 2), _prompt(tmp_path, 2)
    assert _show(bare, "specs/001-alpha-part.md") is not None
    after = _show(bare, PLAN)
    assert after is not None
    _marked(ONE_PLAN, after, ONE_LINE, ["001-alpha-part"])
    assert _cutting(bare) == []

    # Faulty twice: the kit's own question, holding the second answer's faults, and no spec.
    bare = _project(tmp_path, "faulty", ONE_PLAN)
    _fake(tmp_path, four, five)
    _ = plan.cut("faulty")
    assert _calls(tmp_path) == 2
    after = _show(bare, PLAN)
    assert after is not None
    comment = _asked(ONE_PLAN, after, ONE_LINE)
    assert "the planner's answers had faults:" in comment, comment
    assert FIVE_FILES in comment and FOUR_FILES not in comment, comment
    assert "(a) narrow the line to one feature" in comment, comment
    assert "(b) split the line into two lines" in comment, comment
    assert _tree(bare) == sorted([PLAN, ORDER, ".rudnik.toml"]), _tree(bare)
    assert _cutting(bare) == [] and _order(bare).specs() == {}

    # The CLI ends non-zero with no answer: no question, no spec, no mark; the next cut asks again.
    bare = _project(tmp_path, "crashed", ONE_PLAN)
    _fake(tmp_path)
    got = plan.cut("crashed")
    assert _answered(got) == "failed", got
    assert _calls(tmp_path) == 1
    assert _show(bare, PLAN) == ONE_PLAN
    assert _tree(bare) == sorted([PLAN, ORDER, ".rudnik.toml"]), _tree(bare)
    assert _cutting(bare) == [] and _order(bare).specs() == {}
    _fake(tmp_path, good)
    _ = plan.cut("crashed")
    assert _calls(tmp_path) == 1, "the next cut did not ask the model again"

    # A seat that never answers: three runs claim the line, then it is the kit's question and no run starts (spec 182).
    bare = _project(tmp_path, "silent", ONE_PLAN)
    _fake(tmp_path)
    for _ in range(3):
        _ = plan.cut("silent")
    assert _calls(tmp_path) == 3
    _ = plan.cut("silent")
    assert _calls(tmp_path) == 3, "a fourth run asked the planner"
    subjects = _git(None, "--git-dir", str(bare), "log", "--format=%s", "main")
    assert subjects.splitlines().count("plan: claim a line to cut") == 3, subjects
    after = _show(bare, PLAN)
    assert after is not None
    assert "(a) narrow the line to one feature" in _asked(ONE_PLAN, after, ONE_LINE)
    assert plan.first_line(after) is None, "a tick would start a cut of the line"
    assert _tree(bare) == sorted([PLAN, ORDER, ".rudnik.toml"]) and _cutting(bare) == []
    edited = ONE_PLAN.replace(ONE_LINE, f"{ONE_LINE} in sqlite")
    _push(bare, lambda files: files.update({PLAN: edited}), "the user edits the line")
    _ = plan.cut("silent")
    assert _calls(tmp_path) == 4, "the edited line was not cut"
    assert _show(bare, PLAN) == edited, "the edited line did not start its count again"

    # The model's question with three options; the line under a question is not cut again until it is deleted.
    bare = _project(tmp_path, "asked", ONE_PLAN)
    _fake(
        tmp_path,
        _say(
            {
                "question": "Which store holds the notes?",
                "options": ["sqlite", "plain files", "both"],
            }
        ),
    )
    _ = plan.cut("asked")
    after = _show(bare, PLAN)
    assert after is not None
    comment = _asked(ONE_PLAN, after, ONE_LINE)
    for shown in (
        "Which store holds the notes?",
        "(a) sqlite",
        "(b) plain files",
        "(c) both",
    ):
        assert shown in comment, comment
    assert _tree(bare) == sorted([PLAN, ORDER, ".rudnik.toml"]) and _cutting(bare) == []
    _fake(tmp_path, good)
    held = _head(bare)
    _ = plan.cut("asked")
    assert _calls(tmp_path) == 0, "a line with a question under it was cut again"
    assert _head(bare) == held
    _push(bare, lambda files: files.update({PLAN: ONE_PLAN}), "the user answers")
    _ = plan.cut("asked")
    assert _calls(tmp_path) == 1, "the line whose comment was deleted was not cut"

    # A question that tries to close the comment and add a line stays one comment on one line.
    bare = _project(tmp_path, "injected", ONE_PLAN)
    _fake(
        tmp_path,
        _say(
            {
                "question": "Which one --> now\n- [ ] injected",
                "options": ["one -- two", "three---four"],
            }
        ),
    )
    _ = plan.cut("injected")
    after = _show(bare, PLAN)
    assert after is not None
    comment = _asked(ONE_PLAN, after, ONE_LINE)
    assert "injected" in comment, comment
    _fake(tmp_path, good)
    _ = plan.cut("injected")
    assert _calls(tmp_path) == 0, "the injected text became a line to cut"

    # A live run's claim of another box, one minute old: no call.
    now = int(time.time())
    bare = _project(
        tmp_path, "busy", ONE_PLAN, f"next 1\ncutting other-box 0123abcd {now - 60}\n"
    )
    _fake(tmp_path, good)
    held = _head(bare)
    _ = plan.cut("busy")
    assert _calls(tmp_path) == 0 and _head(bare) == held

    # The run's claim replaced while its model answers: it commits nothing.
    bare = _project(tmp_path, "replaced", ONE_PLAN)
    other = f"cutting other-box 0badc0de {now}"
    _fake(
        tmp_path,
        _first(
            bare,
            good,
            tmp_path / "w-replaced",
            f"sed -i 's/^cutting .*/{other}/' {ORDER}",
            "another claim",
        ),
    )
    got = plan.cut("replaced")
    assert _answered(got) == "lost", got
    assert _subject(bare) == "another claim", "the replaced run committed"
    assert _show(bare, PLAN) == ONE_PLAN and "specs/001-alpha-part.md" not in _tree(
        bare
    )
    assert _cutting(bare) == [other]

    # A spec the answer needs is withdrawn while the model answers: stale, and one commit with no spec.
    store = _text("store", _pair("store"))
    bare = _project(
        tmp_path,
        "withdrawn",
        ONE_PLAN,
        "next 2\n001-store ready\n",
        **{"specs/001-store.md": store},
    )
    _fake(
        tmp_path,
        _first(
            bare,
            _specs_answer(_spec("a", "alpha-part", ["001-store"], _pair("alpha-part"))),
            tmp_path / "w-withdrawn",
            f"sed -i 's/^001-store ready$/001-store withdrawn/' {ORDER}",
            "store withdrawn",
        ),
    )
    got = plan.cut("withdrawn")
    assert _answered(got) == "stale", got
    assert _subject(bare, "main~1") == "store withdrawn"
    assert _changed(bare) == [ORDER], _changed(bare)
    assert _cutting(bare) == [] and _order(bare).specs() == {"001-store": ["withdrawn"]}
    assert _show(bare, PLAN) == ONE_PLAN
    _fake(tmp_path, good)
    _ = plan.cut("withdrawn")
    assert _calls(tmp_path) == 1, "the next cut did not ask the model again"

    # A spec naming one of the answer's files lands while the model answers: stale the same way.
    other_spec = _text("other", ["rudnik/alpha_part.py", "tests/test_other.py"])
    bare = _project(tmp_path, "overlap", ONE_PLAN)
    _fake(
        tmp_path,
        _first(
            bare,
            good,
            tmp_path / "w-overlap",
            f"sed -i 's/^next 1$/001-other ready\\nnext 2/' {ORDER}; "
            f"printf '%s' {shlex.quote(other_spec)} > specs/001-other.md",
            "another spec",
        ),
    )
    got = plan.cut("overlap")
    assert _answered(got) == "stale", got
    assert _subject(bare, "main~1") == "another spec"
    assert _changed(bare) == [ORDER], _changed(bare)
    assert _cutting(bare) == [] and _order(bare).specs() == {"001-other": ["ready"]}
    assert _show(bare, PLAN) == ONE_PLAN

    # That spec lands between the commit's fetch and its push: the push is refused once, make runs again, stale.
    bare = _project(tmp_path, "raced", ONE_PLAN)
    armed = tmp_path / "armed"
    _fake(tmp_path, f"touch {shlex.quote(str(armed))}\n{good}")
    seen = {"fetch": 0, "push": 0}
    real_run = project.raw

    def lands_other(files: dict[str, str | None]) -> None:
        text = _show(bare, ORDER)
        assert text is not None and "next 1" in text.splitlines(), text
        files[ORDER] = text.replace("next 1\n", "001-other ready\nnext 2\n", 1)
        files["specs/001-other.md"] = other_spec

    def run(repo: Path, *args: str, **kw: object) -> subprocess.CompletedProcess[bytes]:
        if armed.exists() and args[0] in seen:
            seen[args[0]] += 1
            if args[0] == "push" and seen["push"] == 1:
                _push(bare, lands_other, "another spec in the race")
        return real_run(repo, *args, **kw)  # pyright: ignore[reportArgumentType]

    monkeypatch.setattr(project, "raw", run)
    got = plan.cut("raced")
    assert _answered(got) == "stale", got
    assert seen == {"fetch": 2, "push": 2}, f"make ran {seen['fetch']} times: {seen}"
    assert _subject(bare, "main~1") == "another spec in the race"
    assert _changed(bare) == [ORDER], _changed(bare)
    assert _cutting(bare) == [] and _order(bare).specs() == {"001-other": ["ready"]}
    assert _show(bare, PLAN) == ONE_PLAN


TWIN = "- [ ] add export"
TWINS = f"# Plan\n\n## Desktop\n{TWIN}\n{TWIN}\n\nWords of the user's own.\n"


@pytest.mark.parametrize(
    ("edit", "edited"),
    [
        ("rewritten", TWINS.replace(TWIN, "- [ ] add CSV export", 1)),
        ("deleted", TWINS.replace(f"{TWIN}\n", "", 1)),
    ],
    ids=["rewritten", "deleted"],
)
def test_a_claimed_line_changed_while_the_model_answers_is_lost_not_its_twin_under_its_own_heading(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, edit: str, edited: str
) -> None:
    """Two lines under one heading say the same; the run reads the first. When the user rewrites or deletes one
    of them, which one is left cannot be told from the text, so the run commits nothing and answers lost."""
    _box(tmp_path, monkeypatch)
    plan = _plan()
    bare = _project(tmp_path, edit, TWINS)
    answer = _specs_answer(_spec("a", "alpha-part", [], _pair("alpha-part")))
    move = f"printf '%s' {shlex.quote(edited)} > PLAN.md"
    _fake(tmp_path, _first(bare, answer, tmp_path / f"w-{edit}", move, edit))

    got = plan.cut(edit)

    assert got.state == "lost", got
    assert _show(bare, PLAN) == edited
    assert _show(bare, "specs/001-alpha-part.md") is None
    assert _subject(bare) == edit
    assert _cutting(bare) != []
