# 392 — a company box gets its Ubuntu lines beside Arch's

## What
The README's **A company box** sentences say "run a model server on the box", and the box of 10 Dec 2026's install rehearsals also took
the reviewer `rudnik-review` and an Android emulator. The README gives no package line for any of the three. On Arch every piece is one
pacman package, so an installing agent guesses right. On a fresh Ubuntu 24.04 (rehearsed 10 Dec 2026, 34 pieces, 13 of 13 probes)
the obvious lines are wrong and the agent works each out again: Ubuntu packages no ollama, its own gradle is 4.4 and its kotlin 1.3,
dotnet comes as `dotnet-sdk-<version>` (8.0 and 10.0 are there), and the emulator's libraries carry other names (`libasound2t64`).

After this change the same README line (README.md stays 152 lines) gives, after "doctor fails on one family." and before "Then clone
the kit", three sentences, each Arch's line then Ubuntu's: the ollama, what the reviewer asks for Java, Kotlin and C#, and an
emulator's libraries. Every package line holds `curl` and `-y` or `--noconfirm`, as tests/test_readme_report.py's
`test_the_readme_installs_with_one_command_and_no_terminal` asks of each. The analysers line above it already gives Ubuntu's ruff,
gitleaks and osv-scanner (spec 303) and is unchanged. install.sh's one table of package managers (`os_words`) names only python,
git and podman, already has Ubuntu's row, and is unchanged: no second copy of that rule is made.

The lock is the existing walk `tests/test_readme.py::test_the_readme_gets_the_analysers_on_ubuntu_and_fedora_too`, extended: no new
test. Write no other test.

Apply exactly this diff (paths from the repository root; it carries no index lines, so apply it by content):
```diff
diff --git i/README.md w/README.md
--- i/README.md
+++ w/README.md
@@ -142,7 +142,7 @@ rudnik report                   # rudnik-report.md here: numbers and the kit's w
 **More boxes**: clone the kit on a second Linux box and run `./install.sh --yes --join <git url>...` in the checkout.
 It needs uv: it installs the kit with every plug-in of `plugins/`, runs init and doctor, adds each url with `--yes`
 (the proposed `.rudnik.toml` and `specs/ORDER.md` pushed without a prompt), then installs the service, and stops at
-the first step that fails. The remote refuses the second pusher, so two boxes never take the same spec. **A company box**: a plain Linux box on the company network, with no tailnet, one subscription login, and code that goes off the box only to that subscription's vendor. First have the subscription's token, the git url of each project and the name the box answers to on the company network. Before the installer, put the token in `~/.config/rudnik/keys.env` and run a model server on the box with a model pulled: an ollama on 127.0.0.1:11434, which `rudnik init` finds, or `url` and `model` under `[seats.local]` in `~/.config/rudnik/config.toml` (init writes only its own found file, so that table stays); install.sh runs doctor before it adds a project, and doctor fails on one family. Then clone the kit, `git checkout` the newest `v*` tag (a release, not main) and run `./install.sh --yes --join <git url>...`: without `--join` the loop has no project to tick. Then put the board on the company's name with `[board] listen`, `names`, and `ca_cert` with `ca_key` (or `cert` with `key`), as Plug-ins says. Last, `rudnik doctor` ends with no line that says missing and `rudnik service status` says it runs. The subscription seat builds, so the source it reads goes to that vendor under the company's subscription; the local seat only reviews (`writes = false`), and its review sends no code off the box. **Update**:
+the first step that fails. The remote refuses the second pusher, so two boxes never take the same spec. **A company box**: a plain Linux box on the company network, with no tailnet, one subscription login, and code that goes off the box only to that subscription's vendor. First have the subscription's token, the git url of each project and the name the box answers to on the company network. Before the installer, put the token in `~/.config/rudnik/keys.env` and run a model server on the box with a model pulled: an ollama on 127.0.0.1:11434, which `rudnik init` finds, or `url` and `model` under `[seats.local]` in `~/.config/rudnik/config.toml` (init writes only its own found file, so that table stays); install.sh runs doctor before it adds a project, and doctor fails on one family. An ollama comes on Arch by `sudo pacman -S --needed --noconfirm ollama curl` and `sudo systemctl enable --now ollama`, on Ubuntu, which packages none, by `sudo apt install -y zstd curl` and `curl -fsSL https://ollama.com/install.sh | sh`; then `ollama pull <model>`. The reviewer beside the kit, `rudnik-review` (`uv tool install git+https://github.com/ivansttt/rudnik-review@<its newest v* tag>`, then `rudnik-review setup` in a project), asks for a JDK, Maven, Gradle, Kotlin, a .NET SDK and jq: on Arch `sudo pacman -S --needed --noconfirm jdk-openjdk maven gradle kotlin dotnet-sdk jq curl`; on Ubuntu `sudo apt install -y default-jdk-headless maven jq unzip curl` and the newest `dotnet-sdk-<version>` that `apt-cache pkgnames dotnet-sdk-` lists, with `gradle` and `kotlin` from their release zips as `pmd` is (`gradle-<version>-bin.zip` of services.gradle.org/distributions, `kotlin-compiler-<version>.zip` of github.com/JetBrains/kotlin/releases, each unzipped under `~/.local/share`, its `bin/gradle`, or `bin/kotlin` and `bin/kotlinc`, linked into `~/.local/bin`; Ubuntu's own are gradle 4.4 and kotlin 1.3). An Android emulator (Google's command-line tools and their `sdkmanager`, the same on both) needs `sudo pacman -S --needed --noconfirm libpulse nss libxcomposite libxcursor libxdamage libxi libxtst libxkbfile alsa-lib curl` on Arch and `sudo apt install -y libpulse0 libnss3 libxcomposite1 libxcursor1 libxdamage1 libxi6 libxtst6 libxkbfile1 libasound2t64 curl` on Ubuntu. Then clone the kit, `git checkout` the newest `v*` tag (a release, not main) and run `./install.sh --yes --join <git url>...`: without `--join` the loop has no project to tick. Then put the board on the company's name with `[board] listen`, `names`, and `ca_cert` with `ca_key` (or `cert` with `key`), as Plug-ins says. Last, `rudnik doctor` ends with no line that says missing and `rudnik service status` says it runs. The subscription seat builds, so the source it reads goes to that vendor under the company's subscription; the local seat only reviews (`writes = false`), and its review sends no code off the box. **Update**:
 `git pull` in the checkout, then the same `./install.sh --yes --join <git url>...`: a project it holds has nothing to add. **Uninstall**: if you installed the service,
 `systemctl --user show -p Environment rudnik.service` prints the `RUDNIK_CONFIG` and `RUDNIK_STATE` it used (if any), then
 `rudnik service remove`; else stop `rudnik run`. End the sandboxes it left: `podman ps -aq --filter label=rudnik.owner |
diff --git i/tests/test_readme.py w/tests/test_readme.py
--- i/tests/test_readme.py
+++ w/tests/test_readme.py
@@ -536,6 +536,35 @@ def test_the_readme_gets_the_analysers_on_ubuntu_and_fedora_too() -> None:
     ):
         assert prerequisite not in analysers, (prerequisite, analysers)
         assert sum(prerequisite in line for line in lines) == 1, prerequisite
+    # Spec 392: what a company box takes beside the analysers (a model server, the reviewer's build tools, an emulator's
+    # libraries), Arch's line then Ubuntu's, each run as written on a fresh Arch and a fresh Ubuntu 24.04.
+    company = next(line for line in lines if "**A company box**:" in line)
+    for arch_line, ubuntu_line in (
+        (
+            "sudo pacman -S --needed --noconfirm ollama curl",
+            "curl -fsSL https://ollama.com/install.sh | sh",
+        ),
+        (
+            "sudo pacman -S --needed --noconfirm jdk-openjdk maven gradle kotlin dotnet-sdk jq curl",
+            "sudo apt install -y default-jdk-headless maven jq unzip curl",
+        ),
+        (
+            "sudo pacman -S --needed --noconfirm libpulse nss libxcomposite libxcursor libxdamage libxi libxtst libxkbfile alsa-lib curl",
+            "sudo apt install -y libpulse0 libnss3 libxcomposite1 libxcursor1 libxdamage1 libxi6 libxtst6 libxkbfile1 libasound2t64 curl",
+        ),
+    ):
+        assert f"`{arch_line}`" in company, (arch_line, company)
+        assert company.index(f"`{ubuntu_line}`") > company.index(arch_line), (
+            ubuntu_line,
+            company,
+        )
+    for named in (
+        "apt-cache pkgnames dotnet-sdk-",
+        "gradle-<version>-bin.zip",
+        "kotlin-compiler-<version>.zip",
+    ):
+        assert f"`{named}`" in company, (named, company)
+    assert company.index("ollama pull") < company.index("--join"), company
 
 
 def test_the_readmes_board_row_gives_three_ways_in_and_what_web_push_needs() -> None:
```

## Acceptance
- [x] `tests/test_readme.py::test_the_readme_gets_the_analysers_on_ubuntu_and_fedora_too` is extended as the diff says; with main's
  README.md it fails at the base (the company line does not hold `sudo pacman -S --needed --noconfirm ollama curl`), with the diff's README.md it passes.
- [x] `wc -l < README.md` prints 152.
- [x] tests/test_readme.py, tests/test_readme_report.py and tests/test_privacy.py pass (test_privacy's `test_this_repository_passes_its_own_check` runs the privacy check over the whole tree, README.md and tests/test_readme.py with it).

## Inputs
- what: the README's **A company box** sentences and its analysers line
- from: README.md

## Files
- README.md
- tests/test_readme.py

## Depends on
-

## Size
0 lines under rudnik/ and tools/. README.md: one line grows, none is added. tests/test_readme.py about +29. Nothing is deleted: the README
had no line for these pieces on any system.

## Out of scope
- A setup script in the kit, and install.sh installing any of this: install.sh never runs sudo.
- Fedora's lines for the three: no rehearsal ran them.
- The Android SDK's own steps (Google's command-line tools, `sdkmanager`): the same on every system.
- The reviewer's own README.
