# 334 — a local reviewer's finding blocks only when its verifier confirms it

## What
A model server is a seat of its own family, `local` (spec 249, `rudnik/local.py`), and `rudnik/review.py` `run` takes
its one answer as the review: any BUG, SECURITY, DATA-LOSS or BLOAT it names sends the branch back. A small local model
names defects that are not there. On a three-box fleet a 1.5b model reviewing a clean branch gave a false BUG, which
blocked the land; a 7b model reviewed the same branch clean. The cross-family confirm (`[review] confirm`) cannot help,
since it needs a second family and is off unless set.

After this spec, a review whose seat is the local one (`got.family == local.NAME`) and that names a blocking finding is
passed to the new `review._verified(got, said)` before it is judged. `said` is the review's prompt, then `CONFIRM` and the
finder's answer as JSON, the same text the cross-family confirm sends. `_verified` reads the local row from
`seats.table()` and asks it through `local.ask` with the verifier model: `[seats.local] verifier` when set, else the
seat's own model. It asks no other seat, and the timeout is `role.REVIEW_SECONDS`.
- The verifier's answer is read as `role.scan` reads any answer, so a key named twice at any depth is no answer (a
  reply that names `findings` twice cannot clear a finding by its last value).
- When the verifier's answer is one JSON object that `check` passes, that answer becomes the review (`replace(got,
  answer=...)`). Findings the verifier keeps block. When it keeps no blocking finding the review is `clean`, and its
  record names the finder's seat and model as before.
- Otherwise (an HTTP error, a timeout, a key named twice, or an answer that does not fit), the review ends with the new
  state `unconfirmed`, so `_judged` writes `failed unconfirmed: the verifier <model>: <what the server said, the scan's
  fault, or "no answer that fits whole">`. Nothing blocks and nothing is clean: it is a failed review like any other, so
  the loop asks again on a later tick, and the third failed review in a row stops the feature `no-review`
  (`rudnik/loop.py` `FAILURES`, spec 185), unchanged.
A local review that names nothing blocking asks the verifier nothing. Any other family's review is unchanged:
`[review] confirm` still asks another family.

`local.KEYS` gains `verifier`, so `local.lay` copies it from config.toml's (or found.toml's) `[seats.local]` onto the
row.

The change adds 20 lines under rudnik/, granted by
`tests/grants/334-a-local-reviewers-finding-blocks-only-when-its-verifier-confirms-it.txt`.

The change is exactly the diff below (tried on rudnik-core 0fd966d0; tests/test_local_lane.py fails at the base with
`'findings\nrivets.py:1 BUG tally counts a rivet ...' == 'clean'` and passes with the change; the suites below pass;
ruff check and format clean; `tools/privacy.py` clean on the files the diff touches).

## Acceptance
- [x] tests/test_local_lane.py's new `test_a_local_finding_blocks_only_when_the_verifier_confirms_it` passes. Over
  tests/test_review.py's `_feature` (one commit `anthropic` wrote), config.toml sets `[roles] review = ["local"]`, and
  `[seats.local]` names tests/test_local_seat.py's `_server` with `model = "kit-small:1b"` and `verifier =
  "kit-big:8b"`. The finder answers `FOUND`, a BUG and a NOTE, each time.
  - The verifier answers no findings: `review.run` is `clean` with a record. Two chats are posted, models `kit-small:1b`
    then `kit-big:8b`, and the second prompt holds the first prompt, `review.CONFIRM` and the BUG's claim.
  - The verifier keeps the BUG: the line starts `findings` and names the BUG.
  - The verifier answers HTTP 503: the line starts `failed unconfirmed: the verifier kit-big:8b: HTTP 503`.
  - The verifier answers text that is not JSON: the line is `failed unconfirmed: the verifier kit-big:8b: no answer
    that fits whole`.
  - The verifier keeps the BUG, then names `findings` again as `[]` in the same object: the line is `failed
    unconfirmed: the verifier kit-big:8b: the answer names the key 'findings' twice`.
  - With no `verifier` key, the verifier is the seat's own model, so both chats post `kit-small:1b`.
  - A clean first answer posts one chat.
  It fails at the base.
- [x] tests/test_review.py, test_review_edges.py, test_local_seat.py, test_role.py, test_module_budget.py,
  test_privacy*.py and test_spec*.py pass.
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: tests/test_review.py's feature, reviewed through tests/test_local_seat.py's scripted model server.

## Files
- rudnik/review.py
- rudnik/local.py
- tests/test_local_lane.py
- tests/grants/334-a-local-reviewers-finding-blocks-only-when-its-verifier-confirms-it.txt

## Depends on
-

## Out of scope
- Several finders, each reviewing the change and their findings traced in order (the older kit's comma-separated
  `URL#MODEL` list), and a finder or verifier on a server other than the seat's url.
- Weighing a claim by the model's logprobs against a measured cut, and trained verifier profiles.
- A `rudnik review` verb that runs the local lane over a working tree outside the loop.
- `rudnik init` choosing a verifier from the server's models (it writes `url` and `model` only); README's
  `[seats.local]` lines.
- A verifier that stays down: its reviews fail as any failed review does, and the third in a row stops the feature
  `no-review`; a wait that holds the feature until the verifier answers is not this spec's.

## Exactly
```diff
diff --git i/rudnik/local.py w/rudnik/local.py
index d77e871..28870e7 100644
--- i/rudnik/local.py
+++ w/rudnik/local.py
@@ -14,7 +14,8 @@ from rudnik import conf
 
 KIND = "url"
 NAME = "local"
-KEYS = ("url", "model")
+# `verifier` (spec 334): the model that confirms the seat's blocking findings before they block; the seat's own without it.
+KEYS = ("url", "model", "verifier")
 # The seat's vendor row, laid into the vendor table once [seats.local] names a url: no CLI, so no command; `hosts`
 # names the default endpoint's host, which no proxy ever reads. It reviews (`[roles] plan` may list it too), never builds.
 ROW: conf.Table = {
diff --git i/rudnik/review.py w/rudnik/review.py
index e633c00..26eb8c2 100644
--- i/rudnik/review.py
+++ w/rudnik/review.py
@@ -4,10 +4,11 @@ not write it, and only a defect sends it back. An answer fits whole or it is no
 import json
 import subprocess
 import tempfile
+from dataclasses import replace
 from functools import partial
 from pathlib import Path
 
-from rudnik import cli, conf, creds, project, role, route
+from rudnik import cli, conf, creds, local, project, role, route, seats
 from rudnik.feature import Feature
 
 # The planner's JSON narrowers, shared rather than copied: a value from a model answer is narrowed item by item.
@@ -257,10 +258,13 @@ def run(f: Feature) -> tuple[str, Record | None]:
         )
         if not line:
             got = ask(prompt, authors=authors)
-        if got and _judged(got, head)[2] and opted("confirm"):
+        if got and _judged(got, head)[2]:
             said = f"{prompt}\n\n{CONFIRM}\n{json.dumps(got.answer)}"
-            again = ask(said, authors=(*authors, got.family))
-            got = again if again.state == "ok" else got
+            if got.family == local.NAME:
+                got = _verified(got, said)
+            elif opted("confirm"):
+                again = ask(said, authors=(*authors, got.family))
+                got = again if again.state == "ok" else got
     line, record, count = _judged(got, head) if got else (line, None, count)
     conf.write_atomic(f.work / REVIEW_FILE, f"{line}\n")
     f.log(
@@ -277,6 +281,21 @@ def run(f: Feature) -> tuple[str, Record | None]:
     return line, record
 
 
+def _verified(got: role.Result, said: str) -> role.Result:
+    """A local seat's blocking findings block only as its verifier confirms them (spec 334): the answer of [seats.local]
+    verifier's model (else the seat's own) to said is the review, read as role.scan reads any answer (a key named twice
+    is no answer); one that does not fit whole fails it, so none blocks."""
+    row = seats.table().get(local.NAME)
+    row = row if conf.is_table(row) else {}
+    model = str(row.get("verifier") or got.model)
+    _, out, err = local.ask(row, model, said, role.REVIEW_SECONDS)
+    found, fault = role.scan(out.decode(errors="replace"))
+    if len(found) == 1 and not check(found[0]):
+        return replace(got, answer=found[0])
+    why = err.decode(errors="replace") or fault or "no answer that fits whole"
+    return replace(got, state="unconfirmed", why=f"the verifier {model}: {why}")
+
+
 def read(f: Feature) -> None:
     """Once a feature, unless config.toml's [review] spec is false: a family other than the builder's reads the spec before
     the first build, and its holes become the builder's ruling (spec 264). An outage or a bad answer reads no hole."""
diff --git i/tests/grants/334-a-local-reviewers-finding-blocks-only-when-its-verifier-confirms-it.txt w/tests/grants/334-a-local-reviewers-finding-blocks-only-when-its-verifier-confirms-it.txt
new file mode 100644
index 0000000..d659f4a
--- /dev/null
+++ w/tests/grants/334-a-local-reviewers-finding-blocks-only-when-its-verifier-confirms-it.txt
@@ -0,0 +1 @@
+rudnik +20 a local reviewer finding blocks only when its verifier confirms it
diff --git i/tests/test_local_lane.py w/tests/test_local_lane.py
new file mode 100644
index 0000000..ba0fcbc
--- /dev/null
+++ w/tests/test_local_lane.py
@@ -0,0 +1,88 @@
+"""A local reviewer's finding blocks only as its verifier confirms it (spec 334): `review.run` over tests/test_review.py's
+feature (one commit `anthropic` wrote), reviewed by tests/test_local_seat.py's model server as the seat `local`."""
+
+import json
+import sys
+from collections import deque
+from pathlib import Path
+from typing import cast
+
+import pytest
+
+HERE = Path(__file__).resolve().parent
+if str(HERE) not in sys.path:
+    sys.path.insert(0, str(HERE))
+
+from test_local_seat import BIG, CHAT, SMALL, Posted, _server
+from test_review import BUG_CLAIM, CLEAN, FOUND, NOTE_CLAIM, _feature
+
+from rudnik import conf, review
+
+CONFIRMED = json.dumps({"findings": [json.loads(FOUND)["findings"][0]]})
+# The BUG kept, then the findings named again as none: a key named twice is no answer, so it clears nothing.
+TWICE = CONFIRMED[:-1] + ', "findings": []}'
+
+
+def test_a_local_finding_blocks_only_when_the_verifier_confirms_it(
+    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
+) -> None:
+    f, _ = _feature(tmp_path, capsys, monkeypatch)
+    replies: deque[tuple[int, str]] = deque()
+    posted: Posted = []
+    server = _server(replies, posted)
+    try:
+        url = f"http://127.0.0.1:{server.server_address[1]}/v1"
+        seat = f'[roles]\nreview = ["local"]\n\n[seats.local]\nurl = "{url}"\nmodel = "{SMALL}"\n'
+
+        def reviewed(verifier: str, *said: tuple[int, str]) -> str:
+            """The review's line with config.toml naming verifier, the server replying said; its posts start anew."""
+            conf.write_atomic(conf.mine_path(), f'sandbox = "none"\n{seat}{verifier}')
+            replies.extend(said)
+            posted.clear()
+            line, record = review.run(f)
+            assert (record is not None) == (line == "clean"), (line, record)
+            return line
+
+        def asked(n: int) -> tuple[str, str]:
+            """The model and the prompt of the n-th chat the review posted."""
+            path, body = posted[n]
+            assert path == CHAT, posted
+            messages = cast("list[dict[str, str]]", body["messages"])
+            return str(body["model"]), messages[0]["content"]
+
+        # The small finder's BUG goes to the verifier, named in [seats.local], with the findings; it finds none: clean.
+        verifier = f'verifier = "{BIG}"\n'
+        assert reviewed(verifier, (200, FOUND), (200, CLEAN)) == "clean"
+        assert [asked(n)[0] for n in range(len(posted))] == [SMALL, BIG], posted
+        prompt = asked(1)[1]
+        assert review.CONFIRM in prompt and BUG_CLAIM in prompt, prompt
+        assert asked(0)[1] in prompt, prompt
+
+        # The verifier keeps the BUG: it blocks.
+        line = reviewed(verifier, (200, FOUND), (200, CONFIRMED))
+        assert line.startswith("findings\n") and BUG_CLAIM in line, line
+        assert NOTE_CLAIM not in line, line
+
+        # The verifier gives no answer, or none that fits: nothing blocks, and nothing is clean.
+        line = reviewed(verifier, (200, FOUND), (503, "loading model"))
+        assert line.startswith(
+            "failed unconfirmed: the verifier kit-big:8b: HTTP 503"
+        ), line
+        line = reviewed(verifier, (200, FOUND), (200, "the diff looks wrong"))
+        assert (
+            line
+            == "failed unconfirmed: the verifier kit-big:8b: no answer that fits whole"
+        ), line
+        line = reviewed(verifier, (200, FOUND), (200, TWICE))
+        assert line == (
+            "failed unconfirmed: the verifier kit-big:8b: the answer names the key 'findings' twice"
+        ), line
+
+        # No verifier named: the seat's own model verifies; a clean first answer asks nothing more.
+        assert reviewed("", (200, FOUND), (200, CLEAN)) == "clean"
+        assert [asked(n)[0] for n in range(len(posted))] == [SMALL, SMALL], posted
+        assert reviewed(verifier, (200, CLEAN)) == "clean"
+        assert [asked(n)[0] for n in range(len(posted))] == [SMALL], posted
+    finally:
+        server.shutdown()
+        server.server_close()
```
