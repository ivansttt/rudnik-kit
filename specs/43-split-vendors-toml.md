# Split rudnik/vendors.toml into one fragment per feature

## Size: ~45 lines

## What
Specs 006, 013 and 032 each add an entry to rudnik/vendors.toml, so they would land one a round. Main has no `rudnik/` package yet; spec 001 builds it. Main also has no vendors.toml, no entries and no code that reads it. This spec therefore starts the vendor table already split, so there are no entries to move.

- `rudnik/vendors.toml.d/` holds the fragments. There is one fragment per spec that adds vendors, named `<spec>.toml`. Each holds one TOML table per vendor, written `[<vendor>]`. The folder ships with `README.md`, which says this in two lines, and with no fragment.
- `rudnik/vendors.py` has `load(folder: Path | None = None) -> dict[str, dict]`. It is "rudnik/vendors.toml", the assembled list: it reads `*.toml` in the folder (the shipped `rudnik/vendors.toml.d/` when `folder` is None) in file-name order, with `tomllib`, and returns one dict from vendor name to its table. Files that do not end in `.toml` are ignored. If the folder is missing or holds no fragment, `load` returns `{}`.
- A vendor named in two fragments raises `ValueError`, and the message names both files. A fragment that is not valid TOML raises `ValueError`, and the message names that file.
- No file `rudnik/vendors.toml` exists. Every later reader of the vendor table calls `vendors.load()`. Specs 006, 013, 032, 041 and 042 already read "vendors.toml" as this assembled list.

## Acceptance
- [x] `test_vendors_assembled_from_fragments` (tests/test_split_vendors_toml.py) writes two fragments to a temporary folder, `a.toml` with `[x]` and `b.toml` with `[y]`. `load(folder)` returns both tables. The test then adds a third fragment, `c.toml` with `[z]`, and `load(folder)` returns all three. A `notes.txt` in the same folder changes nothing.
- [x] `test_vendors_shipped_list_unchanged` (tests/test_split_vendors_toml.py): `load()` equals the merge, done in the test with `tomllib`, of every file in rudnik/vendors.toml.d/*.toml. Today that merge is `{}`, because no fragment exists. The test does not hard-code that value, so it stays green when 006, 013 and 032 add their fragments. The test also checks that rudnik/vendors.toml does not exist.
- [x] `test_vendors_duplicate_and_bad_fragment_refused` (tests/test_split_vendors_toml.py): if the same `[x]` is in two fragments, `ValueError` names both files. If a fragment holds `[x` (not valid TOML), `ValueError` names that file. If the folder is missing, `load` returns `{}`.
- [x] `just check` is green on tests/test_split_vendors_toml.py.

## Inputs
- what: TOML files in rudnik/vendors.toml.d/, each holding one table per vendor
- from: the specs that add vendors (006, 013, 032), one file each
- outputs: `vendors.load()`, read by 006 (`seats.table()`), 013, 032, 041, 042

## Files
- rudnik/vendors.py
- rudnik/vendors.toml.d/README.md
- tests/test_split_vendors_toml.py

## Depends on
001-a-package-that-installs-and-names-its-verbs
# the rudnik package (rudnik/__init__.py) that vendors.py lives in

## Out of scope
- What goes into a vendor's table (family, login, CLI): specs 006, 013 and 032 decide that, each in its own fragment.
- Installing the fragments with the package: pyproject.toml is spec 001's, and it already installs the package's `*.toml` data files.
- A user's own vendors: spec 006 handles them.
