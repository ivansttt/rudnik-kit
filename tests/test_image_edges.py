"""Spec 013's refusal holds for every ready seat, a seat whose binary another seat already installs included."""

import pytest

from rudnik import cli, image, seats

COMMAND = ["shared", "-p"]
LINE = "pip install shared=={version}"
ONE_LINE: dict[str, object] = {
    "a": {"command": COMMAND, "install": LINE},
    "z": {"command": COMMAND},
}
BOTH_LINES: dict[str, object] = {
    name: {"command": COMMAND, "install": LINE} for name in ("a", "z")
}


def ready(version: str) -> seats.Seat:
    return seats.Seat(
        family="test",
        writes=True,
        metered=False,
        via="cli",
        version=version,
        state="ready",
        need="",
        pinned=True,
    )


def test_a_later_seat_of_an_installed_binary_with_no_line_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(seats, "table", lambda: ONE_LINE)
    with pytest.raises(cli.Refused, match=r"seat z: .*`install` in \[vendors\.z\]"):
        _ = image.containerfile({"a": ready("1.2.3"), "z": ready("1.2.3")})


def test_a_later_seat_of_an_installed_binary_with_no_version_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(seats, "table", lambda: BOTH_LINES)
    with pytest.raises(cli.Refused, match=r"seat z: `shared --version`"):
        _ = image.containerfile({"a": ready("1.2.3"), "z": ready("?")})


def test_seats_of_one_binary_with_their_lines_install_it_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(seats, "table", lambda: BOTH_LINES)
    text = image.containerfile({"a": ready("1.2.3"), "z": ready("1.2.3")})
    assert text.count("pip install shared==1.2.3") == 1, text
