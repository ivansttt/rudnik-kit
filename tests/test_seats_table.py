"""Beyond the locked walks: every shipped vendor table is whole, its ids are fixed, and a broken user table is a seat."""

import importlib
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
for path in (ROOT, HERE):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

walk = importlib.import_module("test_seats")

ROLES = {"build", "review", "plan"}
WORDS = ("throttle", "quota", "logged_out", "refused")
VERSIONED = re.compile(r"\d")


def is_fixed(model: object) -> bool:
    """A fixed id by its form: it carries a version number and is no `latest`. `opus` or `deepseek-chat` is not."""
    return (
        isinstance(model, str)
        and VERSIONED.search(model) is not None
        and model != "latest"
        and not model.endswith("-latest")
    )


def test_a_fixed_id_is_judged_by_its_form_not_by_a_list_of_names() -> None:
    for alias in (
        "opus",
        "latest",
        "kimi-latest",
        "deepseek-chat",
        "deepseek-reasoner",
        "gpt-5-latest",
    ):
        assert not is_fixed(alias), alias
    for fixed in (
        "claude-opus-5-5",
        "gpt-5.1-codex",
        "gpt-6.1-sol",
        "kimi-k2-0905-preview",
    ):
        assert is_fixed(fixed), fixed


def test_every_shipped_vendor_has_its_command_models_login_and_words() -> None:
    table = importlib.import_module("rudnik.vendors").load()
    assert {"claude", "codex", "kimi", "deepseek"} <= set(table), table
    # A ChatGPT login runs the Codex seat's default for every role (spec 85).
    codex = table["codex"]["models"]
    assert codex == dict.fromkeys(ROLES, "gpt-6.1-sol"), codex
    for name, entry in table.items():
        assert entry["writes"] is True, name
        command = entry["command"]
        assert isinstance(command, list), name
        assert "{model}" in command, name
        models = entry["models"]
        assert isinstance(models, dict), name
        assert set(models) == ROLES, name
        # Every pinned table names fixed ids; only a table that says pinned = false may name a moving one.
        if entry.get("pinned", True) is not False:
            for role, model in models.items():
                assert is_fixed(model), (name, role, model)
        login = entry["login"]
        assert isinstance(login, dict), name
        assert login["kind"] in {"token", "file", "key"}, name
        assert login["make"], name
        for word in WORDS:
            re.compile(str(entry[word]))


def test_a_user_table_that_lacks_or_mistypes_keys_is_a_seat_that_names_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = walk.enter_home(tmp_path, monkeypatch)
    seats = importlib.import_module("rudnik.seats")
    conf = importlib.import_module("rudnik.conf")
    walk.fake_cli(Path(env["PATH"]), "odd", "odd 1.2.3")
    odd = {
        "family": "oddity",
        "command": ["odd"],
        "pinned": "no",
        "writes": "yes",
        "login": {"kind": "pass", "make": "odd login"},
    }
    conf.mine_path().write_text(
        conf.dump({"vendors": {"odd": odd, "flat": "not a table"}}), encoding="utf-8"
    )
    found = seats.found(env)
    assert "flat" not in found, found
    seat = found["odd"]
    assert seat.state == "needs", seat
    for key in ("pinned", "writes", "login.kind"):
        assert key in seat.need, (key, seat.need)
    assert seat.version == "1.2.3", seat


WRONG_VALUES: tuple[object, ...] = ([], {}, 3, 1.5, True, "", "  ")
# Every key found() reads from a vendor table, and the shipped table each is broken in.
READ_KEYS = {
    "claude": (
        "family",
        "writes",
        "metered",
        "pinned",
        "login",
        "login.kind",
        "login.name",
        "login.make",
        "login.refused",
        "login.refused_as",
    ),
    "codex": ("login.path", "login.holds"),
    "deepseek": ("command",),
}


def broken(table: dict[str, object], dotted: str, value: object) -> dict[str, object]:
    """A copy of table with the key at dotted set to value."""
    copy = json.loads(json.dumps(table))
    *parents, last = dotted.split(".")
    inner = copy
    for part in parents:
        inner = inner[part]
    inner[last] = value
    return copy


@pytest.mark.parametrize(
    ("base", "dotted"),
    [(base, dotted) for base, keys in READ_KEYS.items() for dotted in keys],
)
def test_every_key_found_reads_is_named_when_a_user_table_mistypes_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, base: str, dotted: str
) -> None:
    env = walk.enter_home(tmp_path, monkeypatch)
    seats = importlib.import_module("rudnik.seats")
    conf = importlib.import_module("rudnik.conf")
    shipped = walk.renamed(seats.table()[base], base, "mine")
    assert isinstance(shipped, dict)
    # The seat is here whatever breaks: its binary is on PATH and its key, if it has one, is in env.
    walk.fake_cli(Path(env["PATH"]), "mine", "mine 1.2.3")
    walk.fake_cli(Path(env["PATH"]), "claude", "claude 1.2.3")
    env["DEEPSEEK_API_KEY"] = "kit-example-key"
    walk.sync(env, monkeypatch)
    for value in WRONG_VALUES:
        if dotted in {"writes", "metered", "pinned"} and isinstance(value, bool):
            continue
        conf.mine_path().write_text(
            conf.dump({"vendors": {"mine": broken(shipped, dotted, value)}}),
            encoding="utf-8",
        )
        found = seats.found(env)
        assert "mine" in found, (dotted, value, found)
        seat = found["mine"]
        assert seat.state == "needs", (dotted, value, seat)
        assert dotted in seat.need, (dotted, value, seat.need)
        assert "[" not in seat.need.split("]", 1)[-1], (dotted, value, seat.need)
