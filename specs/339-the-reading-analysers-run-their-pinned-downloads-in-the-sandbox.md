# 339 — the reading analysers run their pinned downloads in the sandbox

## What
Since spec 324 every analyser runs in the sandbox over a copy of the branch, but the sandbox image holds none of the
tools the reading tables name: ruff, shellcheck, basedpyright, gitleaks, osv-scanner, actionlint, hadolint, biome,
squawk and trivy each give "could not run: <tool> is not on PATH" on a three-box fleet's gate, so every reading
analyser is off in practice.

After this spec each of those ten tables pins its own release, as spec 309's `fetch` does for a building table, and the
sandbox finds it on PATH:
- `fetch` may be a table of lists keyed by `platform.machine()` (`x86_64`, `aarch64`): `_tool` takes this machine's list;
  a machine the table does not name fetches nothing (the tool is then looked for on the image's PATH, as today).
- A new `bin` table names each command and a glob, relative to the tool's fetched folder, matching the one fetched file
  that is it. `Tool` gains `bins`; `_tool` refuses a `bin` that is not a table of globs.
- `_fetched` keeps a `bin` folder among the tool's files and unpacks `.tar.xz` as well as `.tgz`/`.tar.gz`.
- New `_bin(tool)`: `_fetched`, then in `<state>/analysers-tools/<tool>/bin` a relative link for each `bin` name to the
  one file its glob matches, made executable (zip-less archives and raw downloads lose no mode, npm's tarballs carry
  none); a glob matching none or several is "could not run: its bin <name> <glob> matches <n> fetched files, not one".
  Links are swapped in whole (`os.replace`), as another judge may read them at once.
- `_contained` passes `tools=_bin(tool)` to `sandbox.run` for a table with a fetch (the folder is mounted read-only at
  `mounts.TOOLS`, no change to rudnik/) and runs `sh -c 'PATH="$1:$PATH" && shift && <SHELL>' sh
  /opt/rudnik-tools/<tool>/bin <words>`, where SHELL is main's `command -v "$1" ... exec "$@" > OUT`; a table with no
  fetch, or `sandbox = "none"`, runs as before (no empty PATH entry, which would be the branch's copy).
- An OSError while `_bin` fetches, unpacks, chmods or links (a full disk, an unwritable state) is the reading analyser's
  note "could not run: its fetched tools gave: <error>", never a crashed judge: `judge` catches only CouldNotRunError
  for a reading table.

The pins in `tools.toml`, each downloaded and hashed (sha256) for this spec, static builds and musl where a release offers
one: ruff 0.16.10 (musl), shellcheck 0.10.0, gitleaks 8.28.0, osv-scanner 2.2.4, actionlint 1.7.8, hadolint 2.14.0,
biome 2.6.6 (npm's musl CLI package), squawk 2.71.0 and trivy 0.76.2, each x86_64 and aarch64. Each of the ten x86_64
links ran `--version` in the rudnik image, read-only, with no network.

basedpyright is a Node program; the route here is npm's `basedpyright-1.32.1.tgz` (its `package/index.js` starts with
`#!/usr/bin/env node`) with Node's own linux build, both pinned, `bin` linking `basedpyright` and `node` into the one
folder so `env` finds that node. PyPI's basedpyright wheel is not cleaner: it needs a Python in the image, the
`nodejs-wheel` package for its Node, and a console script no wheel holds. Node is 24.23.0 (the LTS): 26 needs
`libatomic.so.1`, which the image lacks. ruff is the release's static musl binary, needing no Python at all.

The change is in plugins/ alone (no grant). It is exactly the diff below, on rudnik-core main afda594f (after specs 324 and
325); the new test fails at the base with `['analyser shellcheck could not run: its fetch is not a list of [URL,
sha256] pairs'] != ['run.sh:2 ANALYSER shellcheck SC2086 Double quote to prevent globbing.']` and passes with the change.

## Acceptance
- [x] tests/test_analysers_sandbox.py's new
  `test_a_reading_analyser_runs_its_pinned_download_for_this_machine_in_the_sandbox` passes. With the fake runtime, a
  project whose `run.sh` has a shellcheck finding, and shellcheck's `fetch.<this machine>` a file URL to an xz tarball
  holding a stand-in `shellcheck-v0.10.0/shellcheck` (mode 0644) pinned by its sha256: judging twice (the tarball deleted
  after the first) notes `run.sh:2 ANALYSER shellcheck SC2086` both times; the shipped table pins `x86_64` and `aarch64`;
  each run is the `bin/shellcheck` link, which resolves into the unpacked release; every run has `--network none`, the
  state's `analysers-tools` mounted read-only, and `/opt/rudnik-tools/shellcheck/bin` before `shellcheck` in its words.
  It fails at the base.
- [x] Spec 324's `test_a_reading_analyser_runs_in_the_sandbox_not_over_the_branchs_tree` sets `fetch = []` on its stand-in
  table in both configs it writes (the reader's words, then `no-shellcheck`), so it downloads nothing and passes with no
  network; tests/test_analysers_sandbox.py, tests/test_analysers.py and
  tests/test_doctor_misses.py pass.
- [x] `ruff check` and `ruff format --check` are clean.

## Inputs
- what: each tool's release (a binary, a tar.gz or tar.xz, npm's tgz) at its pinned URL, checked against its sha256.

## Files
- plugins/analysers/rudnik_analysers/__init__.py
- plugins/analysers/rudnik_analysers/tools.toml
- tests/test_analysers_sandbox.py

## Depends on
- 324-every-analyser-runs-in-a-sandbox-none-over-the-branchs-tree-here
- 325-the-analysers-read-actionlint-hadolint-biome-sqlfluff-squawk-and-trivy

## Out of scope
- pmd and cpd: PMD 7.17.0's `https://github.com/pmd/pmd/releases/download/pmd_releases%2F7.17.0/pmd-dist-7.17.0-bin.zip`
  (sha256 `440f6855769c1a651cebd735133cba188df077881af31bd923766b869482bebd`, one zip for both machines) needs a Java
  runtime in the sandbox (a pinned JRE, or the image's) and `_fetched` unpacking zip, keeping modes.
- sqlfluff: 4.5.0's wheel `https://files.pythonhosted.org/packages/f3/de/78c2f6d023a2dada127baf9a41a7186707d500de89947dd7259d33700bb2/sqlfluff-4.5.0-py3-none-any.whl`
  (sha256 `471a9abcad8061e36b69f711a6d89393241e30f9d1e0869f79965c0ae2c889c7`, as PyPI's index gives it) is pure Python
  with eleven dependencies (click, Jinja2, pyyaml, regex and others): it needs a Python in the image and each dependency
  pinned, or a frozen build.
- doctor's check for a missing analyser still looks on this machine's PATH, not in the fetched folder.
- The aarch64 pins are hashed but were not run; a machine other than these two (macOS's arm64) fetches nothing.
- Node and squawk need glibc: an image without it would need their musl builds.

## Exactly
```diff
diff --git a/plugins/analysers/rudnik_analysers/__init__.py b/plugins/analysers/rudnik_analysers/__init__.py
index b035b99..44a9d0b 100644
--- a/plugins/analysers/rudnik_analysers/__init__.py
+++ b/plugins/analysers/rudnik_analysers/__init__.py
@@ -9,7 +9,9 @@ pinned `fetch` downloads mounted read-only; with no sandbox, or a build that fai
 Every other table builds nothing, yet its tool follows the branch's own config and paths (a `source` line, an `extend`, an
 interpreter to ask), so it too runs only in a sandbox, never over the branch's tree here (spec 324): `sandbox.run` in a
 container of the project's image with no network, no home and no credential, over a throwaway copy of the revision in the
-state; a `network` table (osv-scanner) has the network. With sandbox = "none" it runs here, as the gate does.
+state; a `network` table (osv-scanner) has the network. With sandbox = "none" it runs here, as the gate does. Its tool is
+the image's, or its own `fetch` downloads for this machine's architecture, mounted read-only with each `bin` link first on
+PATH (spec 339).
 
 Install it beside the core: `uv tool install --force <checkout> --with <checkout>/plugins/analysers`.
 """
@@ -22,6 +24,7 @@ import hashlib
 import http.client
 import json
 import os
+import platform
 import posixpath
 import re
 import shlex
@@ -39,7 +42,7 @@ from pathlib import Path
 from urllib.parse import unquote, urljoin, urlparse
 from xml.etree import ElementTree  # expat: no external entity, expansion capped
 
-from rudnik import cli, conf, gate, project, sandbox
+from rudnik import cli, conf, gate, mounts, project, sandbox
 
 TOOLS = Path(__file__).with_name("tools.toml")
 BUILD_SCRIPT = Path(__file__).with_name("build.sh")
@@ -102,6 +105,7 @@ class Tool:
     sandbox: bool
     fetch: dict[str, str]
     network: bool
+    bins: dict[str, str]
 
 
 def ruff_json(output: str) -> list[Said]:
@@ -386,7 +390,7 @@ def _tool(name: str, table: object) -> Tool:
     command, files = _words(table, "command"), _words(table, "files")
     whole, each = table.get("whole", False), table.get("each", False)
     boxed, fetch = table.get("sandbox", False), table.get("fetch", [])
-    network = table.get("network", False)
+    network, bins = table.get("network", False), table.get("bin", {})
     if not (
         isinstance(whole, bool)
         and isinstance(each, bool)
@@ -394,6 +398,11 @@ def _tool(name: str, table: object) -> Tool:
         and isinstance(network, bool)
     ):
         raise CouldNotRunError("its whole, each, sandbox or network is not a boolean")
+    # A table of lists, one for each machine (spec 339): one this machine is not named in fetches nothing.
+    if conf.is_table(fetch):
+        fetch = fetch.get(platform.machine(), [])
+    if not conf.is_table(bins) or not all(isinstance(g, str) for g in bins.values()):
+        raise CouldNotRunError("its bin is not a table of globs")
     pairs: list[object] = fetch if isinstance(fetch, list) else [None]  # pyright: ignore[reportUnknownVariableType] -- TOML's list
     pins = [
         p
@@ -414,6 +423,7 @@ def _tool(name: str, table: object) -> Tool:
         boxed,
         {str(url): str(pin) for url, pin in pins},  # pyright: ignore[reportUnknownVariableType] -- two strings each
         network,
+        {name: str(glob) for name, glob in bins.items()},
     )
 
 
@@ -560,19 +570,31 @@ def _run(tool: Tool, root: Path, paths: list[str], project_name: str) -> list[Fi
 
 def _contained(tool: Tool, words: list[str], root: Path, project_name: str) -> str:
     """The words' output, run by sandbox.run over root, a copy inside the state (spec 324): kind gate (no network, no home,
-    no credential), or build for a `network` table; with sandbox = "none" on this machine, on its PATH."""
+    no credential), or build for a `network` table, with its fetched `bin` folder first on PATH (spec 339); with
+    sandbox = "none" on this machine, on its PATH."""
     out, log = root / OUT, root.with_name(f"{root.name}.log")
     here = conf.load().get("sandbox") == "none"
+    try:  # a full disk or an unwritable state while fetching or linking is a note, as a failed download is
+        tools = None if here or not tool.fetch else _bin(tool)
+    except OSError as err:
+        raise CouldNotRunError(
+            f"its fetched tools gave: {cli.one_line(str(err))}"
+        ) from err
+    script, first = SHELL, []
+    if tools:  # its bin folder first on PATH, never an empty entry, which is the copy
+        script = f'PATH="$1:$PATH" && shift && {SHELL}'
+        first = [f"{mounts.TOOLS}/{tool.name}/bin"]
     try:  # the revision's own output name goes first: a folder there is an OSError, a note
         out.unlink(missing_ok=True)
         code = sandbox.run(
-            ["sh", "-c", SHELL, "sh", *words],
+            ["sh", "-c", script, "sh", *first, *words],
             root,
             "build" if tool.network else "gate",
             timeout=TIMEOUT_SECONDS,
             log=log,
             env={"PATH": os.environ.get("PATH", "")} if here else {},
             project=project_name,
+            tools=tools,
         )
     except (cli.Refused, sandbox.Cannot, OSError) as err:
         raise CouldNotRunError(f"its sandbox gave: {cli.one_line(str(err))}") from err
@@ -890,7 +912,7 @@ def _fetched(tool: Tool) -> Path:
     script.chmod(0o755)
     folder = root / tool.name
     pinned = {url.rsplit("/", 1)[-1]: pin for url, pin in tool.fetch.items()}
-    names = {*pinned, *(f"{name}.{pin}.d" for name, pin in pinned.items())}
+    names = {"bin", *pinned, *(f"{name}.{pin}.d" for name, pin in pinned.items())}
     for old in sorted(folder.iterdir()) if folder.is_dir() else []:
         if old.name not in names and not old.name.startswith(TEMP):
             if old.is_dir() and not old.is_symlink():
@@ -911,7 +933,10 @@ def _fetched(tool: Tool) -> Path:
             saved.parent.mkdir(parents=True, exist_ok=True)
             _publish(saved, data)
         unpacked = saved.with_name(f"{saved.name}.{pin}.d")
-        if saved.name.endswith((".tgz", ".tar.gz")) and not unpacked.is_dir():
+        if (
+            saved.name.endswith((".tgz", ".tar.gz", ".tar.xz"))
+            and not unpacked.is_dir()
+        ):
             made = tempfile.mkdtemp(dir=saved.parent, prefix=TEMP)
             try:
                 with tarfile.open(saved) as archive:
@@ -929,6 +954,29 @@ def _fetched(tool: Tool) -> Path:
     return root
 
 
+def _bin(tool: Tool) -> Path:
+    """The fetched tools with tool's `bin` folder, each name a link to the one fetched file its glob matches, executable
+    (spec 339): a reading table's run has that folder first on its PATH."""
+    root = _fetched(tool)
+    folder = root / tool.name
+    made = folder / "bin"
+    made.mkdir(exist_ok=True)
+    for name, glob in tool.bins.items():
+        found = [p for p in folder.glob(glob) if p.is_file() and made not in p.parents]
+        if len(found) != 1:
+            raise CouldNotRunError(
+                f"its bin {name} {glob} matches {len(found)} fetched files, not one"
+            )
+        found[0].chmod(found[0].stat().st_mode | 0o555)
+        link, target = made / name, os.path.relpath(found[0], made)
+        if not link.is_symlink() or os.readlink(link) != target:
+            staged = made / f"{TEMP}{name}.{os.getpid()}"
+            staged.unlink(missing_ok=True)
+            staged.symlink_to(target)
+            os.replace(staged, link)
+    return root
+
+
 def _publish(path: Path, data: bytes) -> None:
     """path holding data, whole or not at all: another judge may read it at once."""
     with tempfile.NamedTemporaryFile(
diff --git a/plugins/analysers/rudnik_analysers/tools.toml b/plugins/analysers/rudnik_analysers/tools.toml
index 2b32c18..4b94f56 100644
--- a/plugins/analysers/rudnik_analysers/tools.toml
+++ b/plugins/analysers/rudnik_analysers/tools.toml
@@ -5,6 +5,11 @@
 # whole (default false): read each revision's matching files, retaining findings only on changed files.
 # each (default false): run the command once a file, for a tool that reads only the first path it is given.
 # network (default false): its sandbox has the network (spec 324); every table without `sandbox` runs in one with none.
+# fetch.<machine> (spec 339): [URL, sha256] pairs for that architecture (x86_64, aarch64), fetched once into the state's
+# analysers-tools/<tool>, a .tgz, .tar.gz or .tar.xz unpacked beside as <name>.<sha256>.d, mounted read-only in the sandbox;
+# bin names each command's one fetched file by a glob there, linked into analysers-tools/<tool>/bin, first on the run's PATH.
+# A machine not named fetches nothing: the image's own tool runs. Each is its vendor's static build (musl where both are
+# offered), so any image runs it; squawk's and Node's (basedpyright) need the image's glibc.
 
 # --no-cache: the judge must not write the tree, and ruff writes .ruff_cache by default.
 [ruff]
@@ -13,6 +18,9 @@ files = ["*.py", "*.pyi"]
 reader = "ruff_json"
 blocks = ["F401", "F811", "F821", "F841"]  # unused import, redefined, undefined name, unused variable
 exits = [0, 1]  # ruff exits 1 on findings without --exit-zero, 2 on an error
+bin = { ruff = "*.d/*/ruff" }
+fetch.x86_64 = [["https://github.com/astral-sh/ruff/releases/download/0.16.10/ruff-x86_64-unknown-linux-musl.tar.gz", "ad1b2138407a0c53b936524df99d87211333f7bc40478d6860f42994597f7ff0"]]
+fetch.aarch64 = [["https://github.com/astral-sh/ruff/releases/download/0.16.10/ruff-aarch64-unknown-linux-musl.tar.gz", "38ebc0ec3e0de538d1c399729ca04e124749211d66aa134c24ad0c1f09a935b9"]]
 
 [shellcheck]
 command = ["shellcheck", "--format=json1", "{files}"]
@@ -20,7 +28,14 @@ files = ["*.sh", "*.bash"]
 reader = "shellcheck_json1"
 exits = [0, 1]
 blocks = []
-
+bin = { shellcheck = "*.d/shellcheck-v*/shellcheck" }
+fetch.x86_64 = [["https://github.com/koalaman/shellcheck/releases/download/v0.10.0/shellcheck-v0.10.0.linux.x86_64.tar.xz", "6c881ab0698e4e6ea235245f22832860544f17ba386442fe7e9d629f8cbedf87"]]
+fetch.aarch64 = [["https://github.com/koalaman/shellcheck/releases/download/v0.10.0/shellcheck-v0.10.0.linux.aarch64.tar.xz", "324a7e89de8fa2aed0d0c28f3dab59cf84c6d74264022c00c22af665ed1a09bb"]]
+
+# basedpyright is JavaScript with no binary of its own: npm's package (bundled, no dependency; its index.js starts with
+# `#!/usr/bin/env node`) and Node's own build for the machine, the 24 LTS: it needs the image's glibc and libstdc++, as a
+# slim Debian has, where Node 26 needs libatomic too. The PyPI wheel is the same JavaScript launched by a Python package of
+# Node, so it would need the image's Python as well, and a console script no wheel holds.
 [basedpyright]
 command = ["basedpyright", "--outputjson", "{files}"]
 files = ["*.py", "*.pyi"]
@@ -28,6 +43,9 @@ reader = "basedpyright_json"
 exits = [0, 1]
 whole = true
 blocks = ["reportUndefinedVariable", "reportPossiblyUnboundVariable"]
+bin = { basedpyright = "basedpyright-*.d/package/index.js", node = "node-*.d/*/bin/node" }
+fetch.x86_64 = [["https://nodejs.org/dist/v24.23.0/node-v24.23.0-linux-x64.tar.xz", "2fc22187ff0f84142061112bb34fa8e1f5161172f0735b8aa98ba45917fa2369"], ["https://registry.npmjs.org/basedpyright/-/basedpyright-1.32.1.tgz", "4432a781e7a84a54404980934c1d7f7d2a9655e8d9adcbebf34d8680ef2cd392"]]
+fetch.aarch64 = [["https://nodejs.org/dist/v24.23.0/node-v24.23.0-linux-arm64.tar.xz", "2887a787e600588c0bac69748f8544b5627aff1e6957634225e6f59940297d7b"], ["https://registry.npmjs.org/basedpyright/-/basedpyright-1.32.1.tgz", "4432a781e7a84a54404980934c1d7f7d2a9655e8d9adcbebf34d8680ef2cd392"]]
 
 # PMD and CPD read the Java files they are given and run no build; Error Prone and SpotBugs run the project's build,
 # which executes the branch's code, so they are sandbox tables (below). PMD 7 takes its files after `-d`.
@@ -60,6 +78,9 @@ files = ["*"]
 reader = "gitleaks_json"
 each = true
 blocks = ["*"]
+bin = { gitleaks = "*.d/gitleaks" }
+fetch.x86_64 = [["https://github.com/gitleaks/gitleaks/releases/download/v8.28.0/gitleaks_8.28.0_linux_x64.tar.gz", "a65b5253807a68ac0cafa4414031fd740aeb55f54fb7e55f386acb52e6a840eb"]]
+fetch.aarch64 = [["https://github.com/gitleaks/gitleaks/releases/download/v8.28.0/gitleaks_8.28.0_linux_arm64.tar.gz", "eff65261156100e5d94a6b3dec313d532fddfe19ae1590bf7a2b4f2699128356"]]
 
 # A known vulnerability of a package a changed lockfile names, at the root or in a folder (spec 279); one the base's
 # lockfile already had stays old. It asks api.osv.dev of the packages, so a box without the network notes it could not
@@ -89,6 +110,9 @@ reader = "osv_json"
 exits = [0, 1, 128]
 network = true
 blocks = ["*"]
+bin = { osv-scanner = "osv-scanner_linux_*" }
+fetch.x86_64 = [["https://github.com/google/osv-scanner/releases/download/v2.2.4/osv-scanner_linux_amd64", "7702cd1e5d9f5059dd9570f4ad967f27d3c5f5391b371ec937b384c238177f55"]]
+fetch.aarch64 = [["https://github.com/google/osv-scanner/releases/download/v2.2.4/osv-scanner_linux_arm64", "94d1c520b30a7e28b0189b2a1dd24c7b08f41887186e8ae3f811067ec9ed7043"]]
 
 # Spec 325: the rest of a three-box fleet's gate tools that read a branch's files and build nothing, each finding new
 # only where the branch added it. Their files are the fleet's detect globs, a bare name at the root or in a folder.
@@ -99,6 +123,9 @@ files = [".github/workflows/*.yml", ".github/workflows/*.yaml"]
 reader = "actionlint_json"
 exits = [0, 1]
 blocks = []
+bin = { actionlint = "*.d/actionlint" }
+fetch.x86_64 = [["https://github.com/rhysd/actionlint/releases/download/v1.7.8/actionlint_1.7.8_linux_amd64.tar.gz", "be92c2652ab7b6d08425428797ceabeb16e31a781c07bc388456b4e592f3e36a"]]
+fetch.aarch64 = [["https://github.com/rhysd/actionlint/releases/download/v1.7.8/actionlint_1.7.8_linux_arm64.tar.gz", "4c65dbb2d59b409cdd75d47ffa8fa32af8f0eee573ac510468dc2275c48bf07c"]]
 
 # A Dockerfile's or Containerfile's mistakes and unsafe habits.
 [hadolint]
@@ -107,6 +134,9 @@ files = ["Dockerfile", "*/Dockerfile", "Containerfile", "*/Containerfile", "*.Do
 reader = "hadolint_json"
 exits = [0, 1]
 blocks = []
+bin = { hadolint = "hadolint-linux-*" }
+fetch.x86_64 = [["https://github.com/hadolint/hadolint/releases/download/v2.14.0/hadolint-linux-x86_64", "6bf226944684f56c84dd014e8b979d27425c0148f61b3bd99bcc6f39e9dc5a47"]]
+fetch.aarch64 = [["https://github.com/hadolint/hadolint/releases/download/v2.14.0/hadolint-linux-arm64", "331f1d3511b84a4f1e3d18d52fec284723e4019552f4f47b19322a53ce9a40ed"]]
 
 # JavaScript and TypeScript lints; rdjson is Reviewdog's format, stable and 1-based (biome's own json is experimental).
 [biome]
@@ -115,6 +145,9 @@ files = ["*.ts", "*.tsx", "*.js", "*.mjs"]
 reader = "biome_rdjson"
 exits = [0, 1]
 blocks = []
+bin = { biome = "*.d/package/biome" }
+fetch.x86_64 = [["https://registry.npmjs.org/@biomejs/cli-linux-x64-musl/-/cli-linux-x64-musl-2.6.6.tgz", "a72fbc762d624ef8a340657ae3203d153e97fc10e6303a646734da8bf16814ec"]]
+fetch.aarch64 = [["https://registry.npmjs.org/@biomejs/cli-linux-arm64-musl/-/cli-linux-arm64-musl-2.6.6.tgz", "eff2ec994b7c8136e4a199bf8a302d5c2ca649f49cdbb12b2f91bfea4131d40c"]]
 
 # SQL's linter, read as ANSI SQL: the fleet's engine detection, which names the dialect, is not ported.
 [sqlfluff]
@@ -131,6 +164,9 @@ files = ["migrations/*.sql", "*/migrations/*.sql"]
 reader = "squawk_json"
 exits = [0, 1]
 blocks = []
+bin = { squawk = "squawk-linux-*" }
+fetch.x86_64 = [["https://github.com/sbdchd/squawk/releases/download/v2.71.0/squawk-linux-x64", "ab978cb412e5e5eb2f06aaa4c5035a1567f6eba53274d7d1e068f73169b88bbd"]]
+fetch.aarch64 = [["https://github.com/sbdchd/squawk/releases/download/v2.71.0/squawk-linux-arm64", "cc6b563f205e9d93472232ca21113c736d6e1f45a7ce700170b7e17bcecc9b7f"]]
 
 # Infrastructure config's misconfigurations (Kubernetes, Terraform, compose, Dockerfiles): `trivy config` takes one folder,
 # never a list of files, so it reads the whole revision; it fetches its checks, so it has the network. Its SARIF says
@@ -142,6 +178,9 @@ reader = "sarif"
 whole = true
 network = true
 blocks = ["*"]
+bin = { trivy = "*.d/trivy" }
+fetch.x86_64 = [["https://github.com/aquasecurity/trivy/releases/download/v0.76.2/trivy_0.76.2_Linux-64bit.tar.gz", "bc0fc726e017b8927a62b2d3531d7a84ee01769daf5c99ed866dced54089fdbf"]]
+fetch.aarch64 = [["https://github.com/aquasecurity/trivy/releases/download/v0.76.2/trivy_0.76.2_Linux-ARM64.tar.gz", "ab9d51f86e6a5fb936f605faff6b593ac51bc378fff4d3e8b9d58358b9c367c3"]]
 
 # Error Prone, SpotBugs and Roslyn's analysers build the branch, which runs its code (spec 309): a `sandbox` table runs only
 # in the gate's sandbox, through gate.check, with the project's own image (`from`: a JDK and Maven or Gradle, or the .NET SDK)
diff --git a/tests/test_analysers_sandbox.py b/tests/test_analysers_sandbox.py
index c4e1ff5..87f3838 100644
--- a/tests/test_analysers_sandbox.py
+++ b/tests/test_analysers_sandbox.py
@@ -9,10 +9,13 @@ build that writes javac's diagnostics, as Error Prone's javac does, for each `//
 import hashlib
 import http.client
 import importlib
+import io
 import json
+import platform
 import signal
 import subprocess
 import sys
+import tarfile
 import tomllib
 import urllib.request
 from importlib.metadata import entry_points
@@ -290,7 +293,8 @@ def test_a_reading_analyser_runs_in_the_sandbox_not_over_the_branchs_tree(
         [sys.executable, str(tmp_path / "reader.py"), str(ran), "{files}"]
     )
     conf.write_atomic(
-        conf.mine_path(), f"{off}[analysers.shellcheck]\ncommand = {words}\n"
+        conf.mine_path(),
+        f"{off}[analysers.shellcheck]\ncommand = {words}\nfetch = []\n",
     )
     for variable in walk.CREDENTIALS:
         monkeypatch.setenv(variable, walk.SECRET)
@@ -362,7 +366,7 @@ def test_a_reading_analyser_runs_in_the_sandbox_not_over_the_branchs_tree(
         assert notes[0].startswith(f"analyser shellcheck could not run: {why}"), notes
     conf.write_atomic(
         conf.mine_path(),
-        f'{off}[analysers.shellcheck]\ncommand = ["no-shellcheck", "{{files}}"]\n',
+        f'{off}[analysers.shellcheck]\ncommand = ["no-shellcheck", "{{files}}"]\nfetch = []\n',
     )
     assert entry.load().judge(name, SPEC, hands.branch_work, sha, head) == (
         [],
@@ -371,6 +375,109 @@ def test_a_reading_analyser_runs_in_the_sandbox_not_over_the_branchs_tree(
     assert sorted(p.name for p in held.iterdir()) == [], "the copies outlived the judge"
 
 
+# A shellcheck, as its release unpacks: json1's comment for each `# SC2086` line, and the path it was run by.
+FETCHED = """#!{python}
+import json, sys
+with open({ran!r}, "a", encoding="utf-8") as ran:
+    ran.write(sys.argv[0] + "\\n")
+said = [{{"file": p, "line": n, "code": 2086, "message": "Double quote to prevent globbing."}}
+        for p in sys.argv[2:] for n, line in enumerate(open(p, encoding="utf-8"), start=1) if "# SC2086" in line]
+print(json.dumps({{"comments": said}}))
+"""
+
+
+def test_a_reading_analyser_runs_its_pinned_download_for_this_machine_in_the_sandbox(
+    tmp_path: Path,
+    capsys: pytest.CaptureFixture[str],
+    monkeypatch: pytest.MonkeyPatch,
+) -> None:
+    """Spec 339: shellcheck's shipped words find shellcheck in its pinned download for this machine, fetched once into the
+    state, mounted read-only, its bin link first on the sandbox's PATH."""
+    files = {
+        "justfile": walk.JUSTFILE,
+        ".rudnik.toml": walk._settings("true"),
+        "specs/ORDER.md": walk.ORDER,
+        "run.sh": "echo $a # SC2086\n",
+    }
+    env, remote, name = walk._project(tmp_path, files, capsys, monkeypatch)
+    sha = project.git(name, "rev-parse", "origin/main").stdout.strip()
+    f = feature.start(name, SPEC, sha, walk.CLAIM)
+    hands = walk.Hands(env, remote, tmp_path, Path(f.repo))
+    (tmp_path / "site").mkdir()
+    assert (
+        walk.kit.plugin("analysers", tmp_path / "site", monkeypatch)
+        == "rudnik_analysers"
+    )
+    (entry,) = [
+        e for e in entry_points(group=cli.PLUGIN_JUDGES) if e.name == "analysers"
+    ]
+    calls, ran = tmp_path / "calls.jsonl", tmp_path / "ran.txt"
+    fake = tmp_path / "bin" / "podman"
+    _ = fake.write_text(
+        RUNTIME.format(python=sys.executable, calls=str(calls)), encoding="utf-8"
+    )
+    fake.chmod(0o755)
+    conf.write_found(
+        {
+            "image": "rudnik:test",
+            "image_from": "debian:stable-slim",
+            "machine": {"runtime": "podman", "cores": 8, "ram_gb": 32},
+            "limits": {"slots": 1, "gate": {"mem_gb": 4, "cpus": 2, "minutes": 60}},
+        }
+    )
+    # The release's layout, as the shipped table's bin glob reads it.
+    release = tmp_path / "release" / "shellcheck-v0.10.0.linux.x86_64.tar.xz"
+    release.parent.mkdir()
+    script = FETCHED.format(python=sys.executable, ran=str(ran)).encode()
+    with tarfile.open(release, "w:xz") as archive:
+        member = tarfile.TarInfo("shellcheck-v0.10.0/shellcheck")
+        member.size, member.mode = len(script), 0o644
+        archive.addfile(member, io.BytesIO(script))
+    pin = hashlib.sha256(release.read_bytes()).hexdigest()
+    shipped = tomllib.loads(
+        (PLUGIN / "rudnik_analysers" / "tools.toml").read_text(encoding="utf-8")
+    )
+    off = "".join(
+        f"[analysers.{n}]\nfiles = []\n" for n in shipped if n != "shellcheck"
+    )
+    mine = f'[analysers.shellcheck.fetch]\n{platform.machine()} = [["{release.as_uri()}", "{pin}"]]\n'
+    conf.write_atomic(conf.mine_path(), off + mine)
+
+    head = hands.head(sha, {"run.sh": "echo $a # SC2086\nrm $b # SC2086\n"})
+    project.fetch(name)
+    # The second judge finds the download in the state: there is none to fetch.
+    for _ in range(2):
+        assert entry.load().judge(name, SPEC, hands.branch_work, sha, head) == (
+            [],
+            ["run.sh:2 ANALYSER shellcheck SC2086 Double quote to prevent globbing."],
+        )
+        release.unlink(missing_ok=True)
+
+    assert {"x86_64", "aarch64"} <= set(shipped["shellcheck"]["fetch"])
+    tools = conf.state_dir() / "analysers-tools"
+    linked = tools / "shellcheck" / "bin" / "shellcheck"
+    assert (
+        ran.read_text(encoding="utf-8").split()
+        == [str(linked.parent.resolve() / "shellcheck")] * 4
+    )
+    assert (
+        linked.resolve()
+        == next(tools.glob("shellcheck/*.d/shellcheck-v0.10.0/shellcheck")).resolve()
+    )
+    runs = [json.loads(c) for c in calls.read_text(encoding="utf-8").splitlines()]
+    runs = [argv for argv in runs if argv[:1] == ["run"]]
+    assert len(runs) == 4, runs  # head and base, twice
+    for argv in runs:
+        assert argv[argv.index("--network") + 1] == "none", argv
+        (mount,) = [m for m in argv if f"target={mounts.TOOLS}" in m]
+        fields = dict(part.partition("=")[::2] for part in mount.split(","))
+        assert (
+            "readonly" in mount.split(",")
+            and Path(fields["source"]).resolve() == tools.resolve()
+        ), mount
+        assert f"{mounts.TOOLS}/shellcheck/bin" in argv and "shellcheck" in argv, argv
+
+
 def _plugin(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
     monkeypatch.syspath_prepend(str(PLUGIN))
     return importlib.import_module("rudnik_analysers")
```
