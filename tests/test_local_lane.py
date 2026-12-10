"""A local reviewer's finding blocks only as its verifier confirms it (spec 334): `review.run` over tests/test_review.py's
feature (one commit `anthropic` wrote), reviewed by tests/test_local_seat.py's model server as the seat `local`."""

import json
import sys
from collections import deque
from pathlib import Path
from typing import cast

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from test_local_seat import BIG, CHAT, SMALL, Posted, _server
from test_review import BUG_CLAIM, CLEAN, FOUND, NOTE_CLAIM, _feature

from rudnik import conf, review

CONFIRMED = json.dumps({"findings": [json.loads(FOUND)["findings"][0]]})
# The BUG kept, then the findings named again as none: a key named twice is no answer, so it clears nothing.
TWICE = CONFIRMED[:-1] + ', "findings": []}'


def test_a_local_finding_blocks_only_when_the_verifier_confirms_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    f, _ = _feature(tmp_path, capsys, monkeypatch)
    replies: deque[tuple[int, str]] = deque()
    posted: Posted = []
    server = _server(replies, posted)
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}/v1"
        seat = f'[roles]\nreview = ["local"]\n\n[seats.local]\nurl = "{url}"\nmodel = "{SMALL}"\n'

        def reviewed(verifier: str, *said: tuple[int, str]) -> str:
            """The review's line with config.toml naming verifier, the server replying said; its posts start anew."""
            conf.write_atomic(conf.mine_path(), f'sandbox = "none"\n{seat}{verifier}')
            replies.extend(said)
            posted.clear()
            line, record = review.run(f)
            assert (record is not None) == (line == "clean"), (line, record)
            return line

        def asked(n: int) -> tuple[str, str]:
            """The model and the prompt of the n-th chat the review posted."""
            path, body = posted[n]
            assert path == CHAT, posted
            messages = cast("list[dict[str, str]]", body["messages"])
            return str(body["model"]), messages[0]["content"]

        # The small finder's BUG goes to the verifier, named in [seats.local], with the findings; it finds none: clean.
        verifier = f'verifier = "{BIG}"\n'
        assert reviewed(verifier, (200, FOUND), (200, CLEAN)) == "clean"
        assert [asked(n)[0] for n in range(len(posted))] == [SMALL, BIG], posted
        prompt = asked(1)[1]
        assert review.CONFIRM in prompt and BUG_CLAIM in prompt, prompt
        assert asked(0)[1] in prompt, prompt
        # A small verifier left them all out and answered {} (spec 389): the prompt names the answer for none.
        assert 'When none holds, answer {"findings": []}.' in prompt, prompt

        # The verifier keeps the BUG: it blocks.
        line = reviewed(verifier, (200, FOUND), (200, CONFIRMED))
        assert line.startswith("findings\n") and BUG_CLAIM in line, line
        assert NOTE_CLAIM not in line, line

        # The verifier gives no answer, or none that fits: nothing blocks, and nothing is clean.
        line = reviewed(verifier, (200, FOUND), (503, "loading model"))
        assert line.startswith(
            "failed unconfirmed: the verifier kit-big:8b: HTTP 503"
        ), line
        line = reviewed(verifier, (200, FOUND), (200, "the diff looks wrong"))
        assert (
            line
            == "failed unconfirmed: the verifier kit-big:8b: no answer that fits whole"
        ), line
        line = reviewed(verifier, (200, FOUND), (200, TWICE))
        assert line == (
            "failed unconfirmed: the verifier kit-big:8b: the answer names the key 'findings' twice"
        ), line

        # No verifier named: the seat's own model verifies; a clean first answer asks nothing more.
        assert reviewed("", (200, FOUND), (200, CLEAN)) == "clean"
        assert [asked(n)[0] for n in range(len(posted))] == [SMALL, SMALL], posted
        assert reviewed(verifier, (200, CLEAN)) == "clean"
        assert [asked(n)[0] for n in range(len(posted))] == [SMALL], posted
    finally:
        server.shutdown()
        server.server_close()
