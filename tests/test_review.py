"""A reviewer of another family names defects only (spec 023): `review.run` walked over a feature started from the
kit's remote, with one built commit that `anthropic` wrote, the kit's scripted `claude` and `codex`, and no sandbox."""

import importlib
import io
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import kit
from test_role import _calls, _fake, _prompt, _say

from rudnik import call, conf, role, seats

SPEC = "077-the-tally-counts-each-rivet-once"
SPEC_LINE = "The tally counts each rivet once, however often the list names it (spec marker 5e1d)."
SPEC_TEXT = f"# The tally counts each rivet once\n\n## What\n{SPEC_LINE}\n\n## Files\n- rivets.py\n"
JUSTFILE = "check:\n    echo ok\n"
BUILT_FILE = "rivets.py"
BUILT_LINE = "def tally(rivets): return len(rivets)  # built 9b2c"
LATER_FILE = "later-on-main.txt"
LATER_LINE = "main moved on after the start 4f6a"
RULING = "Keep the old --dry-run flag: the owner allowed it (ruling 7c1)."
CLAIM = "0a1b2c3d"
VENDOR_PREFIXES = (
    "ANTHROPIC_",
    "OPENAI_",
    "CLAUDE",
    "CODEX",
    "KIMI_",
    "DEEPSEEK_",
    "MOONSHOT_",
)

BUG_CLAIM = "tally counts a rivet listed twice as two"
NOTE_CLAIM = "the comment names no spec"
FOUND = (
    '{"findings": ['
    f'{{"severity": "BUG", "file": "{BUILT_FILE}", "line": 1, "claim": "{BUG_CLAIM}",'
    ' "scenario": "tally([7, 7]) returns 2 where 1 is wanted"},'
    f' {{"severity": "NOTE", "file": "{BUILT_FILE}", "line": 1, "claim": "{NOTE_CLAIM}", "scenario": ""}}'
    "]}"
)
CLEAN = '{"findings": []}'
RATE_LIMITED = "echo 'ERROR: 429 Too Many Requests: rate limit reached' >&2; exit 1"
FAULTY = '{"findings": [{"severity": "bug", "claim": "Deletes user data"}]}'
DATA_LOSS = (
    '{"findings": [{"severity": "DATA-LOSS", "file": "rivets.py", "line": null,'
    ' "claim": "Deletes user data", "scenario": "a tally of an empty list removes the rivet file"}]}'
)

JUDGES = "rudnik.judges"
NOTES_HEAD = "Notes from the plug-in judges (not defects by themselves):"
JUDGE_BLOCK = "rivets.py:1 LOCK the tally has no lock test (judge marker 6d0e)"
JUDGE_NOTE = "rivets.py is 1 line long (judge marker 2a7c)"
JUDGE_BROKE = "the analyser's binary is missing (judge marker 8f31)"
# A judge of the kit's: it notes what it was handed and what the tree holds, then does what `act` says.
JUDGE_MODULE = '''"""A judge of the kit's."""

import json
import subprocess
from pathlib import Path

SEEN = Path({seen!r})


def judge(project_name, spec, tree, base, head):
    tree = Path(tree)
    built = tree / {built!r}

    def git(*args):
        return subprocess.run(["git", "-C", str(tree), *args], capture_output=True, text=True, check=False)

    row = {{
        "judge": {name!r},
        "project": project_name,
        "spec": spec,
        "tree": str(tree),
        "base": base,
        "head": head,
        "at": git("rev-parse", "HEAD").stdout.strip(),
        "has_base": git("cat-file", "-e", base + "^{{commit}}").returncode == 0,
        "built": built.read_text(encoding="utf-8") if built.exists() else None,
    }}
    with SEEN.open("a", encoding="utf-8") as out:
        out.write(json.dumps(row) + "\\n")
    {act}
'''


def _git(*args: str) -> str:
    done = subprocess.run(["git", *args], capture_output=True, text=True, check=False)
    assert done.returncode == 0, (args, done.stdout, done.stderr)
    return done.stdout.strip()


def _feature(
    tmp: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> tuple[Any, Path]:
    """The kit's home with no sandbox and two ready seats, a project added from the kit's remote (its main holding the
    spec), and a feature on it with one built commit that `anthropic` wrote and a ruling in its status."""
    env = kit.home(tmp)
    for name in list(os.environ):
        if name.startswith(("GIT_", "XDG_", "RUDNIK_", *VENDOR_PREFIXES)):
            monkeypatch.delenv(name)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "kit-claude-token")
    monkeypatch.setattr(call, "before", [])
    codex_login = Path(env["HOME"]) / ".codex" / "auth.json"
    codex_login.parent.mkdir(parents=True)
    codex_login.write_text(
        '{"tokens": {"access_token": "kit-access", "refresh_token": "kit-refresh"}}',
        encoding="utf-8",
    )

    remote = Path(
        kit.remote(tmp, {"justfile": JUSTFILE, f"specs/{SPEC}.md": SPEC_TEXT})
    )
    cli = importlib.import_module("rudnik.cli")
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    _ = capsys.readouterr()
    code = cli.main(["add", str(remote), "--yes"])
    said = capsys.readouterr()
    assert code == 0, said.out + said.err
    name = remote.name.removesuffix(".git")
    conf.mine_path().parent.mkdir(parents=True, exist_ok=True)
    conf.write_atomic(conf.mine_path(), 'sandbox = "none"\n')

    feature = importlib.import_module("rudnik.feature")
    project = importlib.import_module("rudnik.project")
    base = project.git(name, "rev-parse", "origin/main").stdout.strip()
    f = feature.start(name, SPEC, base, CLAIM)
    work = tmp / "built"
    _git("clone", "-q", "--branch", SPEC, str(f.repo), str(work))
    (work / BUILT_FILE).write_text(BUILT_LINE + "\n", encoding="utf-8")
    _git("-C", str(work), "add", BUILT_FILE)
    _git("-C", str(work), "commit", "-q", "-m", "the tally")
    _git("-C", str(work), "push", "-q", "origin", SPEC)
    head = _git("-C", str(work), "rev-parse", "HEAD")
    with f.hold() as status:
        status["head"] = head
        status["authors"] = ["anthropic"]
        status["rulings"] = [RULING]
    return f, remote


def _clones(state: Path) -> set[Path]:
    """Every git repository under the state folder, a working clone or a bare one."""
    return {
        p.parent if p.name == ".git" else p
        for p in state.rglob("*")
        if p.name == ".git" or (p / "HEAD").is_file() and (p / "objects").is_dir()
    }


def _answers(where: Path, *answers: str) -> list[str]:
    """Each answer run after the fake writes the folder it was started in to where."""
    return [f"pwd -P >> {shlex.quote(str(where))}; {answer}" for answer in answers]


def _ran_in(where: Path) -> Path:
    return Path(where.read_text(encoding="utf-8").splitlines()[-1])


def _last_review(project_name: str) -> dict[str, Any]:
    ledger = conf.state_dir() / project_name / "ledger.jsonl"
    rows = [
        json.loads(line)
        for line in ledger.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    reviews = [row for row in rows if row.get("kind") == "review"]
    assert reviews, rows
    return reviews[-1]


def _seen(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_the_review_goes_to_another_family_and_only_defects_block(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    f, remote = _feature(tmp_path, capsys, monkeypatch)
    review = importlib.import_module("rudnik.review")
    head = f.status["head"]
    where = tmp_path / "ran-in.txt"
    _fake(tmp_path, "claude", _say(CLEAN))
    _fake(
        tmp_path,
        "codex",
        *_answers(
            where,
            _say(FOUND),
            _say(FOUND),
            _say(FOUND),
            _say(CLEAN),
            _say(CLEAN),
            RATE_LIMITED,
        ),
    )
    state = tmp_path / "state"
    repositories = _clones(state)

    def no_clone_left(case: str) -> None:
        assert _clones(state) == repositories, case

    # One BUG and one NOTE: findings, the BUG leads the brief, the note does not block, and Claude, an author, is never asked.
    line, record = review.run(f)
    assert line.startswith("findings"), line
    assert record is None, record
    brief = line.removeprefix("findings").strip()
    first = brief.splitlines()[0]
    for part in (f"{BUILT_FILE}:1", "BUG", BUG_CLAIM):
        assert part in first, brief
    assert "not blocking" in brief, brief
    assert brief.index(NOTE_CLAIM) > brief.index("not blocking"), brief
    assert _calls(tmp_path, "claude") == 0
    assert _calls(tmp_path, "codex") == 1
    assert not _ran_in(where).exists(), "the scratch clone outlived the review"
    no_clone_left("findings")

    # The prompt opens with the ruling, then holds the spec's text, then the built commit's diff.
    prompt = _prompt(tmp_path, "codex", 1)
    assert any(RULING in text for text in prompt.lstrip().splitlines()[:3]), prompt[
        :400
    ]
    assert prompt.index(RULING) < prompt.index(SPEC_LINE) < prompt.index(BUILT_LINE), (
        prompt
    )
    assert NOTES_HEAD not in prompt, (
        "no judge gave a note, yet the prompt has the notes section"
    )

    # main gains a file after the start: the diff is still the branch's own work alone.
    later = tmp_path / "later"
    _git("clone", "-q", str(remote), str(later))
    (later / LATER_FILE).write_text(LATER_LINE + "\n", encoding="utf-8")
    _git("-C", str(later), "add", LATER_FILE)
    _git("-C", str(later), "commit", "-q", "-m", "main moves on")
    _git("-C", str(later), "push", "-q", "origin", "HEAD:main")
    line, _ = review.run(f)
    assert line.startswith("findings"), line
    prompt = _prompt(tmp_path, "codex", 2)
    assert BUILT_LINE in prompt and BUILT_FILE in prompt, prompt
    assert LATER_LINE not in prompt and LATER_FILE not in prompt, prompt
    assert not _ran_in(where).exists()
    no_clone_left("main moved")

    # The remote is gone: the review still runs, on the commit the feature started from.
    away = remote.with_name(remote.name + ".away")
    remote.rename(away)
    line, _ = review.run(f)
    away.rename(remote)
    assert line.startswith("findings"), line
    prompt = _prompt(tmp_path, "codex", 3)
    assert BUILT_LINE in prompt and BUILT_FILE in prompt, prompt
    assert not _ran_in(where).exists()
    no_clone_left("remote away")

    # No findings: clean, with a record of the head, Codex's model and its family; that head again asks no model.
    model = seats.table()["codex"]["models"]["review"]
    line, record = review.run(f)
    assert line == "clean", line
    assert record == {"head": head, "model": model, "family": "openai"}, record
    assert not _ran_in(where).exists()
    no_clone_left("clean")
    assert "reviewed" not in f.status, "review.run wrote to the status"
    with f.hold() as status:
        status["reviewed"] = record
    line, _ = review.run(f)
    assert line == "clean", line
    assert (_calls(tmp_path, "codex"), _calls(tmp_path, "claude")) == (4, 0)
    no_clone_left("reviewed already")

    # openai is an author too: the head is reviewed again, and no family is left to do it.
    with f.hold() as status:
        status["authors"] = ["anthropic", "openai"]
    line, record = review.run(f)
    assert line.startswith("wait "), line
    assert record is None, record
    assert (_calls(tmp_path, "codex"), _calls(tmp_path, "claude")) == (4, 0)
    no_clone_left("no family left")

    with f.hold() as status:
        status["authors"] = ["anthropic"]
        del status["reviewed"]

    # Plug-in judges read the branch before the model: a package each, found on the path as an installed one is.
    seen = tmp_path / "judged.jsonl"
    sites: dict[str, Path] = {}
    for package, entry, act in (
        ("rudnik-judge-a", "blocks", f"return [{JUDGE_BLOCK!r}], []"),
        ("rudnik-judge-b", "raises", f"raise RuntimeError({JUDGE_BROKE!r})"),
        ("rudnik-judge-n", "notes", f"return [], [{JUDGE_NOTE!r}]"),
    ):
        site = tmp_path / "sites" / entry
        site.mkdir(parents=True)
        module = package.replace("-", "_")
        text = JUDGE_MODULE.format(
            seen=str(seen), built=BUILT_FILE, name=entry, act=act
        )
        assert (
            kit.package(site, package, text, {JUDGES: [f"{entry} = {module}"]})
            == module
        )
        monkeypatch.delitem(sys.modules, module, raising=False)
        sites[entry] = site

    def judges(*entries: str) -> None:
        for site in sites.values():
            while str(site) in sys.path:
                sys.path.remove(str(site))
        for entry in entries:
            monkeypatch.syspath_prepend(str(sites[entry]))

    # A judge's blocking line: findings with that line, no model asked, and the ledger's review has no seat.
    judges("blocks")
    line, record = review.run(f)
    assert line.splitlines() == ["findings", JUDGE_BLOCK], line
    assert record is None, record
    assert (_calls(tmp_path, "codex"), _calls(tmp_path, "claude")) == (4, 0)
    last = _last_review(f.project)
    assert (last["verdict"], last["blocking"]) == ("findings", 1), last
    assert (last["seat"], last["model"], last["family"]) == (None, None, None), last
    [row] = _seen(seen)
    assert row["judge"] == "blocks", row
    assert (row["project"], row["spec"], row["head"], row["at"]) == (
        f.project,
        SPEC,
        head,
        head,
    ), row
    assert row["base"] == f.status["base"] and row["has_base"], row
    assert row["built"] == BUILT_LINE + "\n", row
    assert not Path(row["tree"]).exists(), "the judge's tree outlived the review"
    no_clone_left("a judge blocks")

    # A judge's note alone: the model is asked once, and its prompt ends with the notes section after the diff.
    judges("notes")
    line, record = review.run(f)
    assert line == "clean", line
    assert _calls(tmp_path, "codex") == 5
    prompt = _prompt(tmp_path, "codex", 5)
    assert prompt.rstrip("\n").endswith(f"{NOTES_HEAD}\n- {JUDGE_NOTE}"), prompt[-400:]
    assert prompt.index(BUILT_LINE) < prompt.index(NOTES_HEAD), prompt
    assert [row["judge"] for row in _seen(seen)] == ["blocks", "notes"]
    no_clone_left("a judge notes")

    # A judge that raises cannot judge: failed, naming its package and entry, and no model asked.
    judges("raises")
    line, record = review.run(f)
    assert line.startswith("failed judge "), line
    assert line.startswith("failed judge rudnik-judge-b raises: "), line
    assert JUDGE_BROKE in line and "\n" not in line, line
    assert record is None, record
    assert _calls(tmp_path, "codex") == 5
    assert _last_review(f.project)["verdict"] == "failed"
    no_clone_left("a judge raises")

    # A blocking judge sorted before one that raises: each runs once in order, the failure outranks the finding.
    judges("raises", "blocks")
    line, record = review.run(f)
    assert line.startswith("failed judge "), line
    assert JUDGE_BLOCK not in line, line
    assert record is None, record
    last = _last_review(f.project)
    assert last["verdict"] == "failed", last
    assert _calls(tmp_path, "codex") == 5
    assert [row["judge"] for row in _seen(seen)][3:] == ["blocks", "raises"]
    no_clone_left("a judge blocks, then one raises")

    # A clean review of this head already held: no judge runs.
    with f.hold() as status:
        status["reviewed"] = {"head": head, "model": model, "family": "openai"}
    line, _ = review.run(f)
    assert line == "clean", line
    assert len(_seen(seen)) == 5
    assert _calls(tmp_path, "codex") == 5
    with f.hold() as status:
        del status["reviewed"]

    # Codex is rate-limited: wait, never clean.
    judges()
    line, record = review.run(f)
    assert line.startswith("wait "), line
    assert record is None, record
    assert (_calls(tmp_path, "codex"), _calls(tmp_path, "claude")) == (6, 0)
    assert not _ran_in(where).exists()
    no_clone_left("rate-limited")


def test_a_review_answer_that_does_not_fit_whole_is_never_clean(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    f, _ = _feature(tmp_path, capsys, monkeypatch)
    review = importlib.import_module("rudnik.review")
    _fake(tmp_path, "claude", _say(CLEAN))

    # A real defect in a shape the kit did not ask for, twice: failed, the second prompt says why, no record.
    _fake(tmp_path, "codex", _say(FAULTY), _say(FAULTY))
    line, record = review.run(f)
    assert line.startswith("failed"), line
    assert record is None, record
    assert _calls(tmp_path, "codex") == 2
    faults = _prompt(tmp_path, "codex", 2).rpartition(role.NOT_ACCEPTED)[2]
    for word in ("bug", "file", "line", "scenario"):
        assert word in faults, faults

    # check: every fault named, and a well-formed answer has none.
    bug = {
        "severity": "BUG",
        "file": "rivets.py",
        "line": 3,
        "claim": "Deletes user data",
        "scenario": "tally([])",
    }
    assert review.check({"findings": [bug]}) == []
    assert review.check({"findings": []}) == []
    no_claim = {key: value for key, value in bug.items() if key != "claim"}
    for answer, named in (
        ({"findings": [{**bug, "severity": "CRITICAL"}]}, "CRITICAL"),
        ({"findings": [no_claim]}, "claim"),
        ({"findings": [{**bug, "scenario": ""}]}, "scenario"),
        ({"findings": [{**bug, "fix": "use a set"}]}, "fix"),
        ({"findings": [bug], "verdict": "clean"}, "verdict"),
        ({"findings": "none"}, "findings"),
    ):
        got = review.check(answer)
        assert got, answer
        assert named in "\n".join(got), (answer, got)

    # The same faulty answer, then a well-formed DATA-LOSS: findings.
    _fake(tmp_path, "codex", _say(FAULTY), _say(DATA_LOSS))
    line, record = review.run(f)
    assert line.startswith("findings"), line
    assert record is None, record
    assert _calls(tmp_path, "claude") == 0

    # Every other end of the role is failed, with its state first, and no record.
    for state in ("refused", "timeout", "login"):

        def ended(
            *_args: object, _state: str = state, **_kwargs: object
        ) -> role.Result:
            return role.Result(
                _state,
                seat="codex",
                model="gpt-5.1-codex",
                family="openai",
                why=f"codex {_state} here",
            )

        monkeypatch.setattr(role, "ask", ended)
        line, record = review.run(f)
        assert line.startswith(f"failed {state}"), line
        assert record is None, record
