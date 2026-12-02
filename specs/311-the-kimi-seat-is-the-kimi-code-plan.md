# The kimi seat is the Kimi Code plan: the key it is given reaches the endpoint it calls

## What
The kimi row in rudnik/vendors.toml.d/006-seats-are-found-not-listed.toml is two products at once. Its `command` calls
Moonshot's pay-as-you-go platform (`ANTHROPIC_BASE_URL = "https://api.moonshot.ai/anthropic"`, model
`kimi-k2-0905-preview`), but it says `metered = false`, and rudnik/probe.py's READERS reads the Kimi Code plan's usages
(`https://api.kimi.com/coding/v1/usages`). A Kimi Code key, the flat-priced one `metered = false` describes, fails on that
endpoint. A Moonshot platform key has no usages to read. So no key makes the seat both work and read.

A trial on 1 Dec 2026 measured this with one Kimi Code key:
- `POST https://api.moonshot.ai/anthropic/v1/messages` gives 401;
- `POST https://api.kimi.com/coding/v1/messages` with model `kimi-for-coding` gives 200;
- `GET https://api.kimi.com/coding/v1/usages` gives `limits[].detail{limit,remaining,resetTime}`, the shape `_kimi` reads;
- `claude -p --model kimi-for-coding` with `ANTHROPIC_BASE_URL=https://api.kimi.com/coding/` and the key as
  `ANTHROPIC_AUTH_TOKEN` answers.

The rehearsal of the README on fresh Arch (the same day) held its review because its only second family was out of
money (DeepSeek, 402). A box with a Kimi Code key, a flat second family, could not use it.

After this spec the kimi seat is the Kimi Code plan, exactly the diff below (tried on rudnik-core main 64806768):
- The row calls `https://api.kimi.com/coding/` with model `kimi-for-coding` for every role.
- Its `hosts` is `["api.kimi.com"]`, so the sandbox's egress (spec 209) lets the call out.
- It says `pinned = false`. The plan publishes one name and moves it to each new model, as DeepSeek does.
  `test_every_shipped_vendor_has_its_command_models_login_and_words` already allows a moving id only there.
- `[kimi.login] make` and the README's seat table name a Kimi Code key from kimi.com/code. README.md stays the same number
  of lines.
- The family stays `moonshot`, the login stays `KIMI_API_KEY`, and the words (`throttle`, `quota`, `logged_out`,
  `refused`) are unchanged.

### The exception to spec 006's pinning, written down
Spec 006 (landed) says: where a vendor publishes no fixed id, its table says `pinned = false`, the seat carries `pinned`
false and `rudnik seats` marks the line `unpinned`. It names DeepSeek as that case and says every other shipped table
is pinned. That sentence was true of the tables 006 shipped; it is the rule, not the list, that binds. The Kimi Code
plan publishes no fixed id (its one model name is `kimi-for-coding`, which it moves), so it falls under 006's own rule.
From this spec on, the shipped tables that say `pinned = false` are exactly two: DeepSeek's and Kimi's. Every other
shipped table stays pinned (the default). This spec is the later word on that one sentence of 006; 006's other rules
(no floating alias where a fixed id exists, the `unpinned` mark) are unchanged and apply to the kimi row as written.

## Acceptance
- [x] tests/test_seats_table.py's new `test_the_kimi_seat_calls_the_kimi_code_plan_whose_usages_the_probe_reads` passes:
  the host of the kimi row's `ANTHROPIC_BASE_URL` is the host of `probe.READERS["kimi"]["url"]`, the row's `hosts` is
  exactly that host, `metered` and `pinned` are false, and every role's model is `kimi-for-coding`. It fails at the base.
- [x] `test_every_shipped_vendor_has_its_command_models_login_and_words` (unchanged) passes.
- [x] Of the shipped tables, only `deepseek` and `kimi` say `pinned = false` (the exception above; read off the diff).
- [x] README.md's seat table row for kimi reads `| kimi | a Kimi Code API key from kimi.com/code (in \`KIMI_API_KEY\`) |`.
- [ ] `just check` is green.

## Inputs
- what: the shipped vendor fragments in rudnik/vendors.toml.d/ and probe.py's READERS; nothing reads the network in the tests.

## Files
rudnik/vendors.toml.d/006-seats-are-found-not-listed.toml
README.md
tests/test_seats_table.py

## Depends on
-

## Out of scope
- A second Kimi vendor for Moonshot platform keys. That would be a metered seat in its own row, with a reader of its own.
  This spec adds none.
- Several logins for one vendor (several Claude seats), and the probe's missing Claude reader. Those belong to the seat
  safety specs.
- tests/test_route.py and tests/test_route_why.py build their own fake tables with `kimi-k2-0905-preview` and do not read
  the shipped row. They are unchanged.
- The text of specs/006-seats-are-found-not-listed.md. It is landed; the exception above is this spec's, and the
  builder does not edit 006.

## Exactly
```diff
diff --git a/README.md b/README.md
index b03a967b..42aab3a1 100644
--- a/README.md
+++ b/README.md
@@ -91,7 +91,7 @@ A seat is one model account. The kit uses exactly one login per vendor, made lik
 |---|---|
 | claude | `claude setup-token` (a token in `CLAUDE_CODE_OAUTH_TOKEN`) |
 | codex | `codex login` (the file `~/.codex/auth.json`) |
-| kimi | an API key from platform.moonshot.ai (in `KIMI_API_KEY`) |
+| kimi | a Kimi Code API key from kimi.com/code (in `KIMI_API_KEY`) |
 | deepseek | an API key from platform.deepseek.com (in `DEEPSEEK_API_KEY`) |
 | gemini | `gemini`, signed in with Google (the file `~/.gemini/oauth_creds.json`) |
 | local | a model server, family `local`, that reviews: `url = "http://127.0.0.1:11434/v1" and model = "<name>" under [seats.local] in config.toml`; `rudnik init` finds an ollama that answers |
diff --git a/rudnik/vendors.toml.d/006-seats-are-found-not-listed.toml b/rudnik/vendors.toml.d/006-seats-are-found-not-listed.toml
index bccb4247..a444f6dc 100644
--- a/rudnik/vendors.toml.d/006-seats-are-found-not-listed.toml
+++ b/rudnik/vendors.toml.d/006-seats-are-found-not-listed.toml
@@ -50,14 +50,17 @@ holds = ["tokens.access_token", "tokens.refresh_token"]
 make = "codex login"
 refused_as = "an API-key login, or a sign-in with no refresh token,"
 
+# The Kimi Code plan, flat-priced like a subscription (spec 311): a key whose usages probe.py reads.
 [kimi]
 family = "moonshot"
 writes = true
 metered = false
 command = ["claude", "-p", "--dangerously-skip-permissions", "--model", "{model}"]
-env = { ANTHROPIC_BASE_URL = "https://api.moonshot.ai/anthropic", ANTHROPIC_AUTH_TOKEN = "{key}" }
-hosts = ["api.moonshot.ai"]
-models = { build = "kimi-k2-0905-preview", review = "kimi-k2-0905-preview", plan = "kimi-k2-0905-preview" }
+env = { ANTHROPIC_BASE_URL = "https://api.kimi.com/coding/", ANTHROPIC_AUTH_TOKEN = "{key}" }
+hosts = ["api.kimi.com"]
+# The plan publishes one model name and moves it to each new Kimi model, so the seat is unpinned.
+pinned = false
+models = { build = "kimi-for-coding", review = "kimi-for-coding", plan = "kimi-for-coding" }
 session = { start = ["--session-id", "{id}"], resume = ["--resume", "{id}"] }
 throttle = '(?i)rate.?limit|\b429\b|overloaded|engine is currently overloaded'
 quota = '(?i)insufficient balance|exceeded_current_quota|quota'
@@ -67,7 +70,7 @@ refused = '(?i)content_filter|high risk|refused to'
 [kimi.login]
 kind = "key"
 name = "KIMI_API_KEY"
-make = "an API key from platform.moonshot.ai"
+make = "a Kimi Code API key from kimi.com/code"
 
 [deepseek]
 family = "deepseek"
diff --git a/tests/test_seats_table.py b/tests/test_seats_table.py
index 5f8931f5..79bd02df 100644
--- a/tests/test_seats_table.py
+++ b/tests/test_seats_table.py
@@ -5,6 +5,7 @@ import json
 import re
 import sys
 from pathlib import Path
+from urllib.parse import urlsplit
 
 import pytest
 
@@ -76,6 +77,18 @@ def test_every_shipped_vendor_has_its_command_models_login_and_words() -> None:
             re.compile(str(entry[word]))
 
 
+def test_the_kimi_seat_calls_the_kimi_code_plan_whose_usages_the_probe_reads() -> None:
+    # One key, one plan (spec 311): a Kimi Code key reaches neither api.moonshot.ai nor its models, and a Moonshot
+    # platform key has no usages, so the row's endpoint, its egress hosts and the probe name one host.
+    kimi = importlib.import_module("rudnik.vendors").load()["kimi"]
+    usages = importlib.import_module("rudnik.probe").READERS["kimi"]["url"]
+    host = urlsplit(usages).hostname
+    assert urlsplit(kimi["env"]["ANTHROPIC_BASE_URL"]).hostname == host, kimi["env"]
+    assert kimi["hosts"] == [host], kimi["hosts"]
+    assert kimi["metered"] is False and kimi["pinned"] is False, kimi
+    assert set(kimi["models"].values()) == {"kimi-for-coding"}, kimi["models"]
+
+
 def test_a_user_table_that_lacks_or_mistypes_keys_is_a_seat_that_names_them(
     tmp_path: Path, monkeypatch: pytest.MonkeyPatch
 ) -> None:
```
