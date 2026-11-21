# A plug-in holds a ready spec and names its start

## Size: ~80 lines
Bounded growth: rudnik/loop.py grows by at most 55 lines.

## What
Re-cut by 109-split-plugins-md (chain split): whatever this spec adds to docs/plugins.md goes into docs/plugins.md.d/97-a-plug-in-holds-a-ready-spec-and-names-its-start.md, a new file; that is the file the text below means.
After this, a plug-in can keep a ready spec from being taken on this box, and can name the commit a feature's branch starts from.
The lock plug-in needs both: a spec waits until its tests are locked, and its build starts from the locked tests. The gpu
plug-in needs the first: a spec that needs a GPU is never taken by a box without one. Today `loop._first_ready` takes the first
free ready spec and every branch starts at origin/main; a tick cannot stop a take that happens in the same tick.

- **Holds.** `cli.PLUGIN_HOLDS = "rudnik.holds"`. Each entry point resolves to a module or object with
  `hold(project_name: str, spec: str) -> str | None`: a reason this box must not take the spec now, or None. `_first_ready`
  asks every hold, sorted by (package, entry point name), for each ready spec that `_free` passed, and skips a spec any of them
  holds. Holds are asked there only, never inside the order commit's `make`, which stays pure.
- **Starts.** `cli.PLUGIN_STARTS = "rudnik.starts"`. Each entry point resolves to an object with
  `start(project_name: str, spec: str) -> str | None`: a ref on the project's remote to start the branch from, or None. Starts
  are asked in `_first_ready` too, for a spec no hold held, and resolved there: when one answers, the ref is fetched into the
  kit's clone and peeled with `rev-parse --verify <fetched>^{commit}`; `_first_ready` returns the spec with that commit, and
  `_take_one` starts the feature at it instead of origin/main (the status's `base` is that commit). When none answers the base
  is origin/main as today.
- **A start that cannot be used skips the spec, like a hold.** Two or more starts answering (one stderr line naming the
  packages), a ref that cannot be fetched, or a fetched ref that does not peel to a commit (a tag on a blob or tree; one stderr
  line each) make `_first_ready` pass over that spec and go on to the next ready spec in order. A skipped spec never consumes a
  take slot and never stops a later ready spec from being taken in the same tick.
- **Once per tick.** `_take` keeps the set of specs held or skipped in this tick and passes it to `_first_ready`, which does
  not ask about them again for the remaining slots: each hold and start is asked at most once per spec per tick, and each
  stderr line is written once per tick.
- **A plug-in that fails** (it fails to load, raises, or answers anything but a string or None) holds the spec, with one stderr
  line `rudnik: <project>: hold <package> <entry name>: <error>` (or `start ...`): a broken plug-in never lets through a spec it
  was meant to hold.
- A held or skipped spec is not a stop and writes nothing: it stays `ready` on the order for a box (or a later tick) that does
  not hold it.
- docs/plugins.md gains a section for the two groups, saying that a start that cannot be used is a hold for that tick.

## Acceptance
- [x] Test first: extend
  `tests/test_loop.py::test_a_spec_waits_for_what_it_depends_on_for_a_file_it_shares_and_for_a_second_family` with a plug-in
  package (made by `kit.package`) that holds one spec and names a start ref for another, the ref pushed to the test's remote
  with one commit on top of main. The walk checks that the held spec stays `ready` after a tick that takes the other; that the
  other's feature status has `base` equal to the ref's commit; that a hold that raises keeps its spec `ready` and leaves one
  stderr line; that two packages answering a start for the first ready spec skip it and the same tick, with one free slot,
  takes the next ready spec; and that a start naming a tag on a blob skips its spec with one stderr line. On the code as it
  is the new cases fail.
- [x] `just check` is green.

## Files
- rudnik/loop.py
- rudnik/cli.py
- docs/plugins.md.d/97-a-plug-in-holds-a-ready-spec-and-names-its-start.md
- tests/test_loop.py

## Depends on
- 89-a-plug-in-judges-the-branch-before-the-review
