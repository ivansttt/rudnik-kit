# Gemini CLI is a seat of its own family, and the README names it and a model server

## What
Google's Gemini CLI is a coding CLI that a Google account signs in to, free within its day's quota. This spec makes it the
seat `gemini`, of the family `google`, the same way the `kimi` and `deepseek` rows exist: one vendor row, found when the
`gemini` binary is on PATH and its login file holds a login, run in the call's sandbox behind its proxy, reached only at its
hosts. It builds, reviews and plans. README's "Seats and families" names it and the model server of spec 249, and "What
you need" says one subscription and a model server are enough.

What a trial with Gemini CLI 0.70.0 settled (its `--help`, its bundle, and a headless run with an empty home):
- a prompt on stdin with no `--prompt` runs it headless; `--yolo` approves its tools, `--skip-trust` trusts the folder (the
  sandbox's `/work`), `--model` picks the model, `--session-id <uuid>` starts a session and `--resume <uuid>` resumes it;
- a headless run picks no login by itself: with no login it says "Please set an Auth method ... GOOGLE_GENAI_USE_GCA"
  (exit 41); with `GOOGLE_GENAI_USE_GCA=true` it reads the Google login from `~/.gemini/oauth_creds.json` (the default
  storage; a keychain only with `GEMINI_FORCE_ENCRYPTED_FILE_STORAGE=true`), and with none says "Manual authorization is
  required but the current session is non-interactive" (exit 41);
- the login is Google's OAuth file (`access_token`, `refresh_token`, `expiry_date`, `token_type`); the CLI renews the access
  token with the refresh token at `oauth2.googleapis.com` and calls Code Assist at `cloudcode-pa.googleapis.com`; it reads
  the account at `www.googleapis.com`. Its usage statistics go to `play.googleapis.com`, which is left out: the proxy
  refuses it;
- its latest model name is `gemini-3.8-flash` (`LATEST_GEMINI_FLASH_MODEL` in its models table); its engines need Node 20,
  which the default image's Debian stable has.

A Google refresh token is not spent by a renewal, so the call's home takes the host's file whole: the call renews in its
own home and the host's login stays good. Codex's is the one login the kit renews on the host (`creds.renew`, spec 85), and
the only one whose refresh token and API key are taken out. Today `creds._renewal_free` also writes Codex's
`OPENAI_API_KEY` and `last_refresh` into any other file; this spec keeps those two to Codex's file.

A new fragment rudnik/vendors.toml.d/253-gemini-cli-is-a-seat.toml, exactly:
```
# Gemini CLI with a Google login (spec 253): the prompt on stdin runs it headless; `--skip-trust` trusts the sandbox's folder.
# GOOGLE_GENAI_USE_GCA chooses the Google login, which a headless call cannot choose itself. `hosts` are Code Assist,
# Google's token and user-info hosts; its usage statistics host (play.googleapis.com) is left out, so the proxy refuses it.

[gemini]
family = "google"
writes = true
metered = false
command = ["gemini", "--yolo", "--skip-trust", "--model", "{model}"]
install = "npm install -g @google/gemini-cli@{version}"
env = { GOOGLE_GENAI_USE_GCA = "true" }
hosts = ["cloudcode-pa.googleapis.com", "oauth2.googleapis.com", "www.googleapis.com"]
models = { build = "gemini-3.8-flash", review = "gemini-3.8-flash", plan = "gemini-3.8-flash" }
session = { start = ["--session-id", "{id}"], resume = ["--resume", "{id}"] }
throttle = '(?i)rate.?limit|\b429\b|RESOURCE_EXHAUSTED|overloaded|\b503\b'
quota = '(?i)quota exceeded|quota reached|exhausted your (daily )?quota|QUOTA_EXCEEDED'
logged_out = '(?i)manual authorization is required|please set an auth method|invalid_grant|UNAUTHENTICATED|\b401\b'
refused = '(?i)model not found|unknown model|not (supported|available) (for|on)|refused to'

[gemini.login]
kind = "file"
path = "~/.gemini/oauth_creds.json"
holds = ["access_token", "refresh_token"]
make = "gemini"
```

rudnik/roles.toml: `"gemini",   # a Google login, free within its day's quota` directly below `"codex"` in `build`;
`"gemini",   # a fifth family, free within a Google login's day` directly below `"codex"` in `review`;
`"gemini",   # plans fairly, free within its day's quota` directly below `"codex"` in `plan`. `second` does not change
(tests/test_route_why.py holds that a box with every family on it is told none).

rudnik/creds.py `_renewal_free`: its docstring becomes
`"""The host's login file as a call's home takes it; None when unread, and the seat's CLI says it is logged out.` / (blank) /
`Codex's loses its refresh token and API key and is marked renewed now (the host renews it); any other goes as it is.` /
`"""`; the line `if conf.is_table(tokens):` gains the comment `  # Codex's alone: a Google login renews itself (spec 253)`,
and the two lines `data[API_KEY_FIELD] = None` and `data[RENEWED_FIELD] = ...` move inside that `if`. Nothing else of
creds.py changes, and it stays at 400 lines (tests/test_module_budget.py's ceiling).

README.md, three edits, and it stays at 152 lines (tests/test_creds.py `README_MAX_LINES`, tests/test_readme.py):
- the "What you need" bullet that starts `- Model accounts of **two families**` becomes exactly two lines:
  `- Model accounts of **two families**: one of them a coding CLI that builds (Claude Code, Codex or Gemini CLI), and any` /
  `  second family to review. One subscription and a model server on this box (ollama, llama.cpp, vLLM) are enough, and a key billed by use costs cents a review. With one family nothing lands, by design: a branch is never reviewed by the family that wrote it.`
- two rows directly below the `| deepseek |` row of the "Seats and families" table:
  `| gemini | `gemini`, signed in with Google (the file `~/.gemini/oauth_creds.json`) |` and
  `| local | a model server, family `local`, that reviews: `url = "http://127.0.0.1:11434/v1" and model = "<name>" under [seats.local] in config.toml`; `rudnik init` finds an ollama that answers |`
- the two lines below the table that start `A token or key goes in the environment` and `hides `CLAUDE_CODE_OAUTH_TOKEN``
  become one line, their words unchanged.

## Acceptance
- [x] A new walk `test_a_gemini_login_is_the_second_family_that_reviews_claudes_branch` in tests/test_gemini_seat.py, on
  tests/test_doctor.py's box (`_box(tmp, monkeypatch, f"CLAUDE_CODE_OAUTH_TOKEN={CLAUDE_TOKEN}\n")`, `_fake(tmp, "claude",
  *[OK] * ANSWERS)`, `_quiet`, `_doctor`, `_checks`, imported as `importlib.import_module("test_doctor")`). Its `gemini` is
  tests/kit.py's `model` behind a shim in `tmp/bin` that prints `0.70.0` for `--version`; each scripted answer first keeps,
  under `tmp/seen/<n>/`, the value of `GOOGLE_GENAI_USE_GCA` and a copy of `$HOME/.gemini/oauth_creds.json` (the box's
  PATH has only sh, mkdir, cat, true, git and python3, so the answers use those alone). The answers are `echo ok`,
  `echo '{"findings": []}'` and one that prints `Manual authorization is required but the current session is
  non-interactive.` on stderr and exits 41.
- [x] Same walk: with no login file, `rudnik init --yes` exits 0 and found.toml's `[seats.gemini]` has `state == "needs"`,
  `family == "google"` and a `need` holding ``run `gemini` (it writes ~/.gemini/oauth_creds.json)``.
- [x] Same walk: with `$HOME/.gemini/oauth_creds.json` holding `{"access_token": "kit-gemini-access", "refresh_token":
  "kit-gemini-refresh", "expiry_date": 1, "token_type": "Bearer"}`, `rudnik init --yes` exits 0 and `[seats.gemini]` has
  `state == "ready"`, `version == "0.70.0"` and `writes is True`; `rudnik doctor`'s lines hold
  `ok seat-gemini: gemini-3.8-flash answered` and `ok families: claude builds, gemini reviews`; gemini's first call's
  arguments are exactly `--yolo`, `--skip-trust`, `--model`, `gemini-3.8-flash`; that call saw `GOOGLE_GENAI_USE_GCA`
  `true`, and its home's login file, read as JSON, equals the host's (the refresh token kept, no other key added).
- [x] Same walk: `role.ask("review", "Review this diff. Answer one JSON object.", cwd=tree, authors=("anthropic",),
  check=review.check)` returns `state == "ok"`, `seat == "gemini"`, `family == "google"`, `model == "gemini-3.8-flash"` and
  `answer == {"findings": []}`; the same ask again (the logged-out answer) returns `state == "wait"`, and
  `quota.paused(time.time())["gemini"]`'s reason holds ``run `gemini```.
- [x] tests/test_route.py `test_a_role_goes_to_the_best_usable_seat_of_another_family`: its expected `"build"`, `"review"`
  and `"plan"` lists become `["claude", "codex", "gemini", "kimi", "deepseek"]`,
  `["codex", "gemini", "kimi", "deepseek", "local", "claude"]` and `["claude", "codex", "gemini", "kimi", "deepseek"]`;
  tests/test_route_ranks.py's `assert ranks["build"] == ["claude", "codex", "kimi", "deepseek"]` becomes
  `assert ranks["build"] == ["claude", "codex", "gemini", "kimi", "deepseek"]`. No other line of either file changes.
- [x] README.md: `grep -c '' README.md` prints 152; it holds the line `| gemini | `gemini`, signed in with Google (the file
  `~/.gemini/oauth_creds.json`) |`, a line that starts `| local | a model server, family `local`` and the words
  `One subscription and a model server on this box (ollama, llama.cpp, vLLM) are enough`.
- [x] tests/grants/253-gemini-cli-is-a-seat-of-its-own-family.txt (spec 262's grant file) is new and holds the one line
  `rudnik +<n> Gemini CLI is a seat of its own family`, n exactly the lines this spec adds under rudnik/ (the trial: 27).
  tests/test_module_budget.py does not change.
- [x] tests/test_gemini_seat.py, tests/test_route.py, tests/test_route_ranks.py, tests/test_route_why.py,
  tests/test_seats.py, tests/test_seats_table.py, tests/test_seats_add.py, tests/test_creds.py, tests/test_login.py,
  tests/test_doctor.py, tests/test_readme.py, tests/test_image.py and tests/test_module_budget.py pass.

## Inputs
- what: the gemini binary on PATH (Gemini CLI 0.70 or later), its version line, and its Google login file as Gemini CLI
  writes it after a sign-in with Google; the CLI's own words on stdout and stderr.
- from: npm's @google/gemini-cli, installed by the user on the host and by the image at the host's version.
- outside these: a login file that is not a JSON object is carried in as none, and the CLI says it is logged out; an API
  key login and a Vertex login are not used.

## Files
- rudnik/vendors.toml.d/253-gemini-cli-is-a-seat.toml
- rudnik/roles.toml
- rudnik/creds.py
- README.md
- tests/test_gemini_seat.py
- tests/test_route.py
- tests/test_route_ranks.py
- tests/grants/253-gemini-cli-is-a-seat-of-its-own-family.txt

## Depends on
249-a-model-server-is-a-family-of-its-own   # README's local row and the review list's "local" are 249's; both change tests/test_route.py's same line
262-a-specs-line-grant-is-a-file-of-its-own   # the line grant is its file in tests/grants/

## Size
+27 lines under rudnik/ (the fragment 24, roles.toml 3; creds.py moves two lines). A trial on top of 249's trial: `just
check` passed, 451 tests, all but tests/test_conf.py's format check, which fails the same way on main for spec and test
files this spec does not touch. About +100 in the walk. The diff only grows: a vendor is one row, as the fragment README says.

## Out of scope
- A real Gemini call: no Google login was used in the trial; the row's words are Gemini CLI 0.70.0's own, read from it.
- Gemini by API key (`GEMINI_API_KEY`) or Vertex: one login per vendor, and the Google sign-in is the free one.
- `second`'s order: a one-family box is still told DeepSeek first.
- The model server seat itself: spec 249.
