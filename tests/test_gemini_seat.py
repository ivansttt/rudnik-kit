"""Gemini CLI is a seat of its own family (spec 253): a Google login is the second family that reviews Claude's branch.

The walk stands on tests/test_doctor.py's box (the kit's home, the fake podman, Claude's token in keys.env and the
kit's scripted `claude`) and adds a `gemini`: the kit's model behind a shim that prints 0.70.0 for `--version`. Each
scripted answer first keeps, under tmp/seen/<n>/, what its call saw: GOOGLE_GENAI_USE_GCA and the call's home's
login file. `rudnik init --yes` finds it, `rudnik doctor` proves it, and a review of Claude's branch goes to it until
it says it is logged out.
"""

import importlib
import json
import os
import re
import shlex
import sys
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for path in (HERE, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from rudnik import conf, quota, review, role

box = importlib.import_module("test_doctor")
kit = importlib.import_module("kit")

VERSION = "0.70.0"
MODEL = "gemini-3.8-flash"
REVIEW_PROMPT = "Review this diff. Answer one JSON object."
LOGIN = {
    "access_token": "kit-gemini-access",
    "refresh_token": "kit-gemini-refresh",
    "expiry_date": 1,
    "token_type": "Bearer",
}
LOGGED_OUT = (
    "Manual authorization is required but the current session is non-interactive."
)
LOGGED_OUT_EXIT = 41
NEED = "run `gemini` (it writes ~/.gemini/oauth_creds.json)"
GRANT = "tests/grants/253-gemini-cli-is-a-seat-of-its-own-family.txt"
FRAGMENT = "rudnik/vendors.toml.d/253-gemini-cli-is-a-seat.toml"
README_LINES = 152
README_GEMINI = "| gemini | `gemini`, signed in with Google (the file `~/.gemini/oauth_creds.json`) |"
README_LOCAL = "| local | a model server, family `local`"
README_ENOUGH = "One subscription and a model server on this box (ollama, llama.cpp, vLLM) are enough"


def _keeps(seen: Path, n: int, then: str) -> str:
    """Answer n: keep GOOGLE_GENAI_USE_GCA and the home's login file under seen/<n>/, then run then (sh, mkdir, cat, true)."""
    where = shlex.quote(str(seen / str(n)))
    return (
        f"mkdir -p {where}\n"
        f'printf %s "${{GOOGLE_GENAI_USE_GCA-unset}}" > {where}/gca\n'
        f'cat "$HOME/.gemini/oauth_creds.json" > {where}/oauth_creds.json 2>/dev/null || true\n'
        f"{then}"
    )


def _gemini(tmp: Path, *answers: str) -> None:
    """tmp/bin/gemini: prints VERSION for --version, else is the kit's model with these answers."""
    real = kit.model(tmp / "models", "gemini", *answers)
    shim = tmp / "bin" / "gemini"
    _ = shim.write_text(
        "#!/bin/sh\n"
        f'if [ "$1" = "--version" ]; then echo {VERSION}; exit 0; fi\n'
        f'exec {shlex.quote(str(real))} "$@"\n',
        encoding="utf-8",
    )
    shim.chmod(0o755)


def _gemini_seat() -> conf.Table:
    """found.toml's [seats.gemini], which must be a table."""
    found = conf.found()
    listed = found.get("seats")
    gemini = listed.get("gemini") if conf.is_table(listed) else None
    assert conf.is_table(gemini), found
    return gemini


def test_a_gemini_login_is_the_second_family_that_reviews_claudes_branch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    tmp = tmp_path.resolve()
    _ = box._box(tmp, monkeypatch, f"CLAUDE_CODE_OAUTH_TOKEN={box.CLAUDE_TOKEN}\n")
    box._fake(tmp, "claude", *[box.OK] * box.ANSWERS)
    # The login is chosen by the vendor row alone, never by the host's environment.
    monkeypatch.delenv("GOOGLE_GENAI_USE_GCA", raising=False)
    seen = tmp / "seen"
    logged_out = f"echo {shlex.quote(LOGGED_OUT)} >&2\nexit {LOGGED_OUT_EXIT}"
    _gemini(
        tmp,
        _keeps(seen, 1, "echo ok"),
        _keeps(seen, 2, "echo '{\"findings\": []}'"),
        _keeps(seen, 3, logged_out),
    )

    # No login file: the seat is found, of the family google, and needs the CLI's own sign-in.
    box._quiet(capsys, monkeypatch, "init", "--yes")
    gemini = _gemini_seat()
    assert gemini["state"] == "needs", gemini
    assert gemini["family"] == "google", gemini
    assert NEED in str(gemini["need"]), gemini

    # The Google login file, as Gemini CLI writes it after a sign-in: the seat is ready, and it writes.
    host_login = Path(os.environ["HOME"]) / ".gemini" / "oauth_creds.json"
    host_login.parent.mkdir(parents=True)
    _ = host_login.write_text(json.dumps(LOGIN), encoding="utf-8")
    host_login.chmod(0o600)
    box._quiet(capsys, monkeypatch, "init", "--yes")
    gemini = _gemini_seat()
    assert gemini["state"] == "ready", gemini
    assert gemini["version"] == VERSION, gemini
    assert gemini["writes"] is True, gemini

    # doctor proves it with one call, and Claude now has a reviewer of another family.
    _, lines, said = box._doctor(capsys, monkeypatch)
    assert f"ok seat-gemini: {MODEL} answered" in lines, said
    assert "ok families: claude builds, gemini reviews" in lines, said
    calls = tmp / "models" / "calls" / "gemini"
    argv = (calls / "1.argv").read_text(encoding="utf-8").splitlines()
    assert argv == ["--yolo", "--skip-trust", "--model", MODEL], argv
    # That call chose the Google login, and its home held the host's login whole: the refresh token kept, nothing added.
    assert (seen / "1" / "gca").read_text(encoding="utf-8") == "true", said
    carried = (seen / "1" / "oauth_creds.json").read_text(encoding="utf-8")
    assert json.loads(carried) == json.loads(host_login.read_text(encoding="utf-8")), (
        carried
    )
    assert json.loads(carried) == LOGIN, carried

    # A review of Claude's branch goes to Gemini, and its one JSON object is the answer.
    tree = tmp / "tree"
    tree.mkdir()
    got = role.ask(
        "review", REVIEW_PROMPT, cwd=tree, authors=("anthropic",), check=review.check
    )
    assert got.state == "ok", got
    assert (got.seat, got.family, got.model) == ("gemini", "google", MODEL), got
    assert got.answer == {"findings": []}, got

    # Gemini says it is logged out: the seat is paused with the way to sign in again, and no other family can review.
    again = role.ask(
        "review", REVIEW_PROMPT, cwd=tree, authors=("anthropic",), check=review.check
    )
    assert again.state == "wait", again
    paused = quota.paused(time.time())
    assert "gemini" in paused, paused
    assert "run `gemini`" in paused["gemini"][1], paused
    assert (seen / "3" / "gca").read_text(encoding="utf-8") == "true", paused

    # README names the seat and a model server, and says one subscription and a model server are enough.
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    rows = readme.splitlines()
    assert len(rows) == README_LINES, len(rows)
    assert README_GEMINI in rows, "README has no gemini row"
    assert any(row.startswith(README_LOCAL) for row in rows), "README has no local row"
    assert README_ENOUGH in readme, "README does not say one subscription is enough"

    # The spec's line grant is its own file: one line, granting exactly the lines it adds under rudnik/.
    added = (ROOT / FRAGMENT).read_bytes().count(b"\n") + sum(
        1
        for row in (ROOT / "rudnik" / "roles.toml")
        .read_text(encoding="utf-8")
        .splitlines()
        if re.match(r'\s*"gemini",', row)
    )
    grant = (ROOT / GRANT).read_text(encoding="utf-8").splitlines()
    assert grant == [f"rudnik +{added} Gemini CLI is a seat of its own family"], (
        grant,
        added,
    )
