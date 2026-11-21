# Split docs/plugins.md into one fragment per feature

## What
5 ready specs (89, 93, 94, 97, 103) each add an entry to docs/plugins.md, so they can only land one per round. After this change each of them adds a new file to docs/plugins.md.d/ and none of them edits a shared file.

- docs/plugins.md.d/ holds the page as fragments. Each fragment is markdown in the same format the page has now, and each carries its own `[^cN]` footnote definitions at its end. A feature's fragment is named `<spec>.md`. The entries the page has now move unchanged, footnotes included, into `00-intro.md` (the title and opening paragraph), `01-verbs.md`, `02-ticks.md`, `03-what-happened.md` and `04-what-may-leave-the-box.md`.
- `tools/plugins_md.py [DIR]` is the assembler. DIR defaults to docs/plugins.md.d/ under the repository root. It prints the whole page on stdout: every `*.md` fragment, ordered by its leading number, then by name, so 04 < 89 < 103, with one blank line between fragments. When one footnote label is defined in two fragments it prints `plugins.md.d: footnote <label> in <a>, <b>` on stderr, prints nothing on stdout and exits 1.
- A `plugins-md` recipe in the justfile runs the assembler.
- docs/plugins.md is no longer edited by features. It keeps the title `# Plug-ins` and one paragraph: the page is the fragments in docs/plugins.md.d/, read in name order, and `just plugins-md` prints them as one page. It lists no fragment, so a new fragment never touches it. Specs that cite docs/plugins.md go on meaning the assembled page.
- No code reads docs/plugins.md at HEAD, so no reader changes. Nothing else changes.

## Acceptance
- [x] the assembler run on main's docs/plugins.md.d/ prints the opening paragraph and the four sections the page had before this change (`rudnik.verbs`, `rudnik.ticks`, What happened, What may leave the box) in that order, with the ledger table, and footnotes c1 to c23 each defined exactly once
- [x] the test copies docs/plugins.md.d/ to a temp folder, adds a fragment `89-x.md` with a `## rudnik.x` section and a footnote `[^c90]`, and finds both in the assembled page after What may leave the box; a further fragment that redefines `[^c1]` makes the assembler exit 1 naming c1 and both files

## Files
- docs/plugins.md
- docs/plugins.md.d/
- tools/plugins_md.py
- justfile
- tests/test_split_plugins_md.py
