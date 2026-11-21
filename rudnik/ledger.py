"""The ledger's contract (spec 64): the version every record carries and the fields each kind of record must carry.

A record may carry more fields than its kind's; those are not the contract and change without a new `V`."""

V = 1
KINDS: dict[str, tuple[str, ...]] = {
    "take": ("claim",),
    "freed": ("claim",),
    "call": ("role", "seat", "model", "family", "state", "seconds"),
    "gate": ("verdict", "seconds"),
    "review": ("verdict", "blocking", "model", "family"),
    "wait": ("code", "why", "until"),
    "stop": ("code", "why", "round"),
    "landed": ("commit", "claim", "rounds", "authors", "reviewer", "waited"),
    "cut": ("specs", "question"),
}
# The codes a stop and a wait record carry; stops.py and loop.py read them from here.
STOPS = (
    "blocked",
    "no-commit",
    "no-review",
    "no-verdict",
    "cannot-check",
    "rounds",
    "by-hand",
    "cannot-land",
    "waited",
    "kit",
    "moved",  # the third move of main under a gated feature (spec 186)
)
# A wait: the step runs again by itself, at its `until` or after the backoff (spec 63).
WAITS = ("paused", "one-family", "no-reviewer", "remote", "killed", "out-of-time")
PAST_WAITS = ("gate-busy",)  # no producer: a past record's `waited` only (spec 185)
# Each wait code's clock in hours, past it a stop `waited`; each kind of turn's cap, no-commit to rounds (spec 185).
WAIT_HOURS = {
    "paused": 168,
    "one-family": 24,
    "no-reviewer": 24,
    "remote": 6,
    "killed": 6,
    "out-of-time": 6,
}
CAPS: dict[str, int] = dict.fromkeys((*STOPS[1:6], "moved"), 3)


def check(kind: str, fields: dict[str, object]) -> None:
    """Raise ValueError when a record of kind with fields is off the contract."""
    if kind not in KINDS:
        raise ValueError(f"the ledger holds no kind {kind!r}: one of {sorted(KINDS)}")
    missing = [field for field in KINDS[kind] if field not in fields]
    if missing:
        raise ValueError(f"a {kind} record lacks {', '.join(missing)}")
    codes: dict[str, tuple[str, ...]] = {"stop": STOPS, "wait": WAITS}
    if kind in codes and fields["code"] not in codes[kind]:
        raise ValueError(
            f"a {kind} record's code {fields['code']!r} is not one of {codes[kind]}"
        )
