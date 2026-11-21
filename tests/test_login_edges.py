"""Spec 015 edges: unreadable ends, a slow renewal, a past end, the door for every caller, the user's table."""

import json
import subprocess
import sys
import time
from pathlib import Path

import pytest
from test_login import CONFIG, ROOT, Box, _ends_in, _line, _part, _rudnik, _token

from rudnik import appserver, call, conf, creds

RENEWAL_SECONDS = 20.0
IMPORT_SECONDS = 30
# A process that loads only the modules that start a model, and says which doors guard them.
DOORS = "from rudnik import {module}, call; print(*(f'{{d.__module__}}.{{d.__name__}}' for d in call.before))"
OTHER_LOGIN = ".codex/other.json"
UNREADABLE = {
    "an exp too big for a float": _token(json.dumps({"exp": 10**400}).encode()),
    "a payload with characters outside base64url": "a.!!!!"
    + _part(json.dumps({"exp": 1}).encode())
    + ".c",
}


@pytest.mark.parametrize("label", sorted(UNREADABLE))
def test_an_end_the_kit_cannot_read_is_unknown_and_the_call_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, label: str
) -> None:
    box = Box(tmp_path, monkeypatch)
    box.write_login(UNREADABLE[label])
    assert creds.expires("codex") is None, label
    got = box.attempt()
    assert got.state == "ok", got
    assert box.servers() == [], "a login with an unknown end was offered for renewal"


def test_a_login_that_ends_while_its_renewal_waits_stops_the_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    box = Box(tmp_path, monkeypatch)
    start = time.time()
    box.write_login(
        _token(json.dumps({"exp": int(start + RENEWAL_SECONDS / 2)}).encode())
    )
    clock = [time.monotonic()]

    def slow(method: str, params: object = None, *, timeout: float = 20) -> object:
        """Renews nothing and answers RENEWAL_SECONDS later, on the kit's clock."""
        del method, params, timeout
        clock[0] += RENEWAL_SECONDS
        return None

    monkeypatch.setattr(appserver, "ask", slow)
    monkeypatch.setattr(creds.time, "monotonic", lambda: clock[0])
    stopped = creds.door("codex", start)
    assert stopped is not None, (
        "the call starts on a login that ended during its renewal"
    )
    assert stopped.state == "login", stopped
    assert "codex login" in stopped.said, stopped.said


def test_a_login_past_its_end_is_shown_in_days(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    box = Box(tmp_path, monkeypatch)
    box.write_login(_ends_in(-2))
    said = _rudnik(capsys, "seats")
    assert "login ends in -2 days" in _line(said, "codex"), said
    box.write_login(_ends_in(15))
    assert "login ends" not in _line(_rudnik(capsys, "seats"), "codex")


@pytest.mark.parametrize("module", ["call", "role"])
def test_every_caller_of_a_model_passes_the_login_door(module: str) -> None:
    """In a process that never imports creds itself, call.before still holds creds.door."""
    done = subprocess.run(
        [sys.executable, "-c", DOORS.format(module=module)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=IMPORT_SECONDS,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.split() == ["rudnik.creds.door"], done.stdout


def test_the_login_the_users_table_names_is_the_one_judged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A user's [vendors.codex.login] path is the file read for its end, not the shipped default."""
    box = Box(tmp_path, monkeypatch)
    assert creds.door in call.before
    box.mode("refuse")
    box.write_login(
        _ends_in(-1)
    )  # the shipped path: ended, and the server cannot renew it
    other = box.login.parent.parent / OTHER_LOGIN
    _ = other.write_text(box.login.read_text(encoding="utf-8"), encoding="utf-8")
    nine = _ends_in(9)
    data = json.loads(other.read_text(encoding="utf-8"))
    data["tokens"]["access_token"] = nine
    _ = other.write_text(json.dumps(data), encoding="utf-8")
    other.chmod(0o600)
    table = f'\n[vendors.codex.login]\npath = "~/{OTHER_LOGIN}"\n'
    conf.write_atomic(conf.mine_path(), CONFIG + table)
    ends = creds.expires("codex")
    assert ends is not None and ends > time.time() + 8 * 24 * 60 * 60, ends
    got = box.attempt()
    assert got.state == "ok", got
    assert box.servers() == [], "a login with nine days left was offered for renewal"
