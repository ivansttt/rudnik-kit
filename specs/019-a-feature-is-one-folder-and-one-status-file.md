# A feature is one folder and one status file

## Size: ~120 lines

## What
After this, a spec a box has taken is a folder that holds everything of it, and the loop can stop
at any instant and go on from the files. Why one folder: what the kit writes for a feature has one
owner and one remover, so a landing leaves nothing behind and a stop loses nothing.

Why a hold: the loop, a step's child and the user's `retry` are three processes on one status
file. An atomic write keeps the file whole. It does not keep a process that read the file a minute
ago from writing its old copy over what another wrote since. So nobody writes a copy: a change is
made inside a hold, on the file as it is at that moment.

`feature.Feature(project, spec)` under `conf.state_dir()/<project>/features/<spec>/`:
- `repo`: the host's bare repository of the feature, with the branch `<spec>`. Every gate, review
  and landing reads here.
- `tree`: the builder's clone. It is written only inside the sandbox. The host never runs git in
  it, because its configuration and hooks are a model's to write. Its folder `.rudnik/`, which git
  ignores, is where the host and the sandbox hand each other files.
- `work`: `status.json` and the steps' logs.
- `homes`: the sandbox homes, one a seat and a role (spec 014).
- `deps`: two folders, `deps/build` and `deps/gate` (spec 012). The builder never writes what the
  gate runs with.
- `status`: the dictionary in `status.json`, read new at every use. It is a copy to read.
- **`hold()`** is the one way to change the status: a context manager that takes the feature's
  lock (`conf.locked`), reads `status.json`, yields the dictionary, and writes it atomically on a
  clean exit. An exception inside writes nothing. There is no `save()`.
- `log(kind, **fields)` is `feature.log` for this feature.
- `remove()` deletes the folder. The landing calls it. A stopped feature is never removed.

Module functions:
- `log(project, spec, kind, **fields)` appends one JSON line to the project's `ledger.jsonl` with
  `at`, `box`, `project`, `spec` and `kind`, in one write. A torn last line, left by a crash,
  never swallows the next record.
- `start(project, spec, sha, claim)` makes the folder, the bare repository from the project's
  clone with the branch at `sha`, and the status `{"step": "building", "round": 0, "base": sha,
  "claim": claim, "authors": []}`. The claim is the take's (spec 016).
- `features(project)` lists the features this box holds.
- `records(project)` reads the ledger, skipping a line that is not a record.
- `handed(f, name, cap)` returns a file of `tree/.rudnik/` as bytes: a regular file only, never
  through a link, at most `cap` bytes; else `None`. A sandbox must not be able to make the host
  read another file.

## Acceptance
- [x] `test_a_feature_keeps_its_state_in_one_file_and_its_history_in_the_ledger`, on a project
  added from the kit's remote:
  - `start` makes the folder; the bare repository's branch `<spec>` is at the given commit, and
    the status holds the claim and an empty `authors`;
  - two `log` calls give two ledger records with the five common fields; after a half line is
    appended by hand, the next `log` is read back whole and `records` skips the torn one;
  - `handed` returns a regular file's bytes, `None` for a link to a file outside, and `None` for a
    file over its cap;
  - `remove()` leaves no folder, and `features` no longer lists it.
- [x] `test_two_writers_of_one_status_both_keep_their_change`:
  - a process reads `f.status`; a second sets `gated` in a hold; the first then sets `reviewed`
    in a hold: the file holds both keys;
  - eight processes that each add their own key in a hold leave eight keys;
  - a hold that raises leaves the file byte for byte as it was, and the next hold is not blocked;
  - `Feature` has no way to write the status but `hold`.
- [x] `just check` is green.

## Files
- rudnik/feature.py
- tests/test_feature.py

## Depends on
- 018-add-brings-a-project-in
