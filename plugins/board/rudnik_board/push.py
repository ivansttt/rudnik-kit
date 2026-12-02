"""The phone's push subscriptions (spec 322): what a browser's `PushManager.subscribe` gives, kept on the box, one per
endpoint, in the state folder's board/push.json (0600: an endpoint is a capability to push to that phone)."""

import json
import re

from rudnik import conf

FILE = "push.json"
KEYS = ("p256dh", "auth")
ENDPOINT = re.compile(r"https://[A-Za-z0-9.-]+(:[0-9]{1,5})?/[!-~]*")
Subscription = dict[str, object]


def subscription(sent: dict[str, object]) -> Subscription | None:
    """sent as a subscription to keep: an https endpoint and the keys p256dh and auth, printable ASCII; else None."""
    endpoint, keys = sent.get("endpoint"), sent.get("keys")
    held = {key: keys.get(key) for key in KEYS} if conf.is_table(keys) else {}
    words = [endpoint, *held.values()]
    if len(words) != 1 + len(KEYS) or not all(
        isinstance(w, str) and w and w.isascii() and w.isprintable() for w in words
    ):
        return None
    return (
        {"endpoint": endpoint, "keys": held}
        if ENDPOINT.fullmatch(str(endpoint))
        else None
    )


def kept() -> list[Subscription]:
    path = conf.state_dir() / "board" / FILE
    held: object = json.loads(path.read_bytes()) if path.is_file() else []
    listed: list[object] = held if isinstance(held, list) else []  # pyright: ignore[reportUnknownVariableType]
    return [each for each in listed if conf.is_table(each)]


def keep(sub: Subscription) -> None:
    """sub kept in place of any kept one with its endpoint."""
    path = conf.state_dir() / "board" / FILE
    path.parent.mkdir(mode=conf.PRIVATE_DIR_MODE, parents=True, exist_ok=True)
    with conf.locked(path):
        others = [each for each in kept() if each.get("endpoint") != sub["endpoint"]]
        conf.write_atomic(path, json.dumps([*others, sub]) + "\n")
