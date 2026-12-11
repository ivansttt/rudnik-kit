# 394 — a company box restarts its board and joins kvm

## What
Spec 392 gave the README's **A company box** sentences Ubuntu's lines. Two steps of the 10 Dec 2026 install rehearsal on a fresh
Ubuntu 24.04 are still in no sentence, so an agent that follows the README alone stops at each:

- The board. `./install.sh --yes --join` installs and starts `rudnik-board.service`, and only the next sentence writes `[board]`
  into `config.toml`. A running board reads that table only as it starts, so it stays on 127.0.0.1 and the company's name answers
  nothing until `systemctl --user restart rudnik-board.service`.
- The emulator. Ubuntu's `/dev/kvm` is `root:kvm` mode 0660 and a new user is not in the group, so the emulator refuses to start
  with acceleration; `sudo usermod -aG kvm $USER` and a new login give it. (Arch's is mode 0666.)

After this change the same README line (README.md stays 152 lines) says both, each joined to the sentence it belongs to.

The lock is the existing walk `tests/test_readme.py::test_the_readme_gets_the_analysers_on_ubuntu_and_fedora_too`, extended below
spec 392's asserts: no new test. Write no other test.

Apply exactly this diff (paths from the repository root; it carries no index lines, so apply it by content; it is cut against
main with spec 392 landed):
```diff
diff --git i/README.md w/README.md
--- i/README.md
+++ w/README.md
@@ -142,7 +142,7 @@ rudnik report                   # rudnik-report.md here: numbers and the kit's w
 **More boxes**: clone the kit on a second Linux box and run `./install.sh --yes --join <git url>...` in the checkout.
 It needs uv: it installs the kit with every plug-in of `plugins/`, runs init and doctor, adds each url with `--yes`
 (the proposed `.rudnik.toml` and `specs/ORDER.md` pushed without a prompt), then installs the service, and stops at
-the first step that fails. The remote refuses the second pusher, so two boxes never take the same spec. **A company box**: a plain Linux box on the company network, with no tailnet, one subscription login, and code that goes off the box only to that subscription's vendor. First have the subscription's token, the git url of each project and the name the box answers to on the company network. Before the installer, put the token in `~/.config/rudnik/keys.env` and run a model server on the box with a model pulled: an ollama on 127.0.0.1:11434, which `rudnik init` finds, or `url` and `model` under `[seats.local]` in `~/.config/rudnik/config.toml` (init writes only its own found file, so that table stays); install.sh runs doctor before it adds a project, and doctor fails on one family. An ollama comes on Arch by `sudo pacman -S --needed --noconfirm ollama curl` and `sudo systemctl enable --now ollama`, on Ubuntu, which packages none, by `sudo apt install -y zstd curl` and `curl -fsSL https://ollama.com/install.sh | sh`; then `ollama pull <model>`. The reviewer beside the kit, `rudnik-review` (`uv tool install git+https://github.com/ivansttt/rudnik-review@<its newest v* tag>`, then `rudnik-review setup` in a project), asks for a JDK, Maven, Gradle, Kotlin, a .NET SDK and jq: on Arch `sudo pacman -S --needed --noconfirm jdk-openjdk maven gradle kotlin dotnet-sdk jq curl`; on Ubuntu `sudo apt install -y default-jdk-headless maven jq unzip curl` and the newest `dotnet-sdk-<version>` that `apt-cache pkgnames dotnet-sdk-` lists, with `gradle` and `kotlin` from their release zips as `pmd` is (`gradle-<version>-bin.zip` of services.gradle.org/distributions, `kotlin-compiler-<version>.zip` of github.com/JetBrains/kotlin/releases, each unzipped under `~/.local/share`, its `bin/gradle`, or `bin/kotlin` and `bin/kotlinc`, linked into `~/.local/bin`; Ubuntu's own are gradle 4.4 and kotlin 1.3). An Android emulator (Google's command-line tools and their `sdkmanager`, the same on both) needs `sudo pacman -S --needed --noconfirm libpulse nss libxcomposite libxcursor libxdamage libxi libxtst libxkbfile alsa-lib curl` on Arch and `sudo apt install -y libpulse0 libnss3 libxcomposite1 libxcursor1 libxdamage1 libxi6 libxtst6 libxkbfile1 libasound2t64 curl` on Ubuntu. Then clone the kit, `git checkout` the newest `v*` tag (a release, not main) and run `./install.sh --yes --join <git url>...`: without `--join` the loop has no project to tick. Then put the board on the company's name with `[board] listen`, `names`, and `ca_cert` with `ca_key` (or `cert` with `key`), as Plug-ins says. Last, `rudnik doctor` ends with no line that says missing and `rudnik service status` says it runs. The subscription seat builds, so the source it reads goes to that vendor under the company's subscription; the local seat only reviews (`writes = false`), and its review sends no code off the box. **Update**:
+the first step that fails. The remote refuses the second pusher, so two boxes never take the same spec. **A company box**: a plain Linux box on the company network, with no tailnet, one subscription login, and code that goes off the box only to that subscription's vendor. First have the subscription's token, the git url of each project and the name the box answers to on the company network. Before the installer, put the token in `~/.config/rudnik/keys.env` and run a model server on the box with a model pulled: an ollama on 127.0.0.1:11434, which `rudnik init` finds, or `url` and `model` under `[seats.local]` in `~/.config/rudnik/config.toml` (init writes only its own found file, so that table stays); install.sh runs doctor before it adds a project, and doctor fails on one family. An ollama comes on Arch by `sudo pacman -S --needed --noconfirm ollama curl` and `sudo systemctl enable --now ollama`, on Ubuntu, which packages none, by `sudo apt install -y zstd curl` and `curl -fsSL https://ollama.com/install.sh | sh`; then `ollama pull <model>`. The reviewer beside the kit, `rudnik-review` (`uv tool install git+https://github.com/ivansttt/rudnik-review@<its newest v* tag>`, then `rudnik-review setup` in a project), asks for a JDK, Maven, Gradle, Kotlin, a .NET SDK and jq: on Arch `sudo pacman -S --needed --noconfirm jdk-openjdk maven gradle kotlin dotnet-sdk jq curl`; on Ubuntu `sudo apt install -y default-jdk-headless maven jq unzip curl` and the newest `dotnet-sdk-<version>` that `apt-cache pkgnames dotnet-sdk-` lists, with `gradle` and `kotlin` from their release zips as `pmd` is (`gradle-<version>-bin.zip` of services.gradle.org/distributions, `kotlin-compiler-<version>.zip` of github.com/JetBrains/kotlin/releases, each unzipped under `~/.local/share`, its `bin/gradle`, or `bin/kotlin` and `bin/kotlinc`, linked into `~/.local/bin`; Ubuntu's own are gradle 4.4 and kotlin 1.3). An Android emulator (Google's command-line tools and their `sdkmanager`, the same on both) needs `sudo pacman -S --needed --noconfirm libpulse nss libxcomposite libxcursor libxdamage libxi libxtst libxkbfile alsa-lib curl` on Arch and `sudo apt install -y libpulse0 libnss3 libxcomposite1 libxcursor1 libxdamage1 libxi6 libxtst6 libxkbfile1 libasound2t64 curl` on Ubuntu, where `/dev/kvm` is the group `kvm`'s alone: `sudo usermod -aG kvm $USER`, then log in again. Then clone the kit, `git checkout` the newest `v*` tag (a release, not main) and run `./install.sh --yes --join <git url>...`: without `--join` the loop has no project to tick. Then put the board on the company's name with `[board] listen`, `names`, and `ca_cert` with `ca_key` (or `cert` with `key`), as Plug-ins says, and `systemctl --user restart rudnik-board.service`: a running board reads `[board]` only as it starts. Last, `rudnik doctor` ends with no line that says missing and `rudnik service status` says it runs. The subscription seat builds, so the source it reads goes to that vendor under the company's subscription; the local seat only reviews (`writes = false`), and its review sends no code off the box. **Update**:
 `git pull` in the checkout, then the same `./install.sh --yes --join <git url>...`: a project it holds has nothing to add. **Uninstall**: if you installed the service,
 `systemctl --user show -p Environment rudnik.service` prints the `RUDNIK_CONFIG` and `RUDNIK_STATE` it used (if any), then
 `rudnik service remove`; else stop `rudnik run`. End the sandboxes it left: `podman ps -aq --filter label=rudnik.owner |
diff --git i/tests/test_readme.py w/tests/test_readme.py
--- i/tests/test_readme.py
+++ w/tests/test_readme.py
@@ -565,6 +565,13 @@ def test_the_readme_gets_the_analysers_on_ubuntu_and_fedora_too() -> None:
     ):
         assert f"`{named}`" in company, (named, company)
     assert company.index("ollama pull") < company.index("--join"), company
+    # Spec 394: the two steps an Ubuntu box still took by hand: the emulator's /dev/kvm, and the board started before its table.
+    assert company.index("`sudo usermod -aG kvm $USER`") > company.index(
+        "libasound2t64"
+    ), company
+    assert company.index(
+        "`systemctl --user restart rudnik-board.service`"
+    ) > company.index("`[board] listen`"), company
 
 
 def test_the_readmes_board_row_gives_three_ways_in_and_what_web_push_needs() -> None:
```

## Acceptance
- [x] `tests/test_readme.py::test_the_readme_gets_the_analysers_on_ubuntu_and_fedora_too` is extended as the diff says; with main's
  README.md it fails at the base (the company line does not hold `sudo usermod -aG kvm $USER`), with the diff's README.md it passes.
- [x] `wc -l < README.md` prints 152.
- [x] tests/test_readme.py, tests/test_readme_report.py and tests/test_privacy.py pass.

## Inputs
- what: the README's **A company box** sentences as spec 392 left them
- from: README.md

## Files
- README.md
- tests/test_readme.py

## Depends on
- 392-a-company-box-gets-its-ubuntu-lines-beside-archs

## Size
0 lines under rudnik/ and tools/. README.md: one line grows, none is added. tests/test_readme.py +7. Nothing is deleted.

## Out of scope
- `rudnik service install` or the board watching `config.toml` and restarting itself.
- install.sh or doctor checking `/dev/kvm`: the kit runs no emulator.
- Fedora's `/dev/kvm`.
