"""The image holds the seats' CLIs: one install line a binary, at the host's version, and no credential.

Both walks run under the kit's home with PATH holding only the kit's bin (spec 006's walk), so no real CLI, login or
runtime of the host shows through. A fake `podman` records every call and knows the images it built.
"""

import dataclasses
import hashlib
import importlib
import json
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
for path in (ROOT, HERE):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

walk = importlib.import_module("test_seats")
kit = importlib.import_module("kit")

# Found before a walk leaves PATH only the kit's bin; the project walk links it in there.
GIT = shutil.which("git")

# Imported at the top, so the gate's load records name rudnik/image.py.
try:
    from rudnik import image as _image
except ImportError:
    # Before the module exists its tests fail one by one, not the whole file's collection.
    _image = None

SHIPPED = ROOT / "rudnik" / "vendors.toml.d"

# split: a whole one is a secret to tools/privacy.py
CLAUDE_TOKEN = "sk-" + "ant-oat01-kit-image-token-0123456789"
KIMI_KEY = "sk-" + "kit-image-kimi-key-0123456789"
DEEPSEEK_KEY = "sk-" + "kit-image-deepseek-key-0123456789"
CODEX_ACCESS = "kit-image-codex-access-0123456789"
CODEX_REFRESH = "kit-image-codex-refresh-0123456789"
MINE_TOKEN = "kit-image-mine-token-0123456789"

DEFAULT_BASE = "debian:stable-slim"
A_BASE = "node:22-bookworm"
A_MOVED = "node:24-bookworm"

CLAUDE_LINE = "@anthropic-ai/claude-code@2.1.0"
CODEX_LINE = "@openai/codex@0.9.0"

# The fake runtime. Every call appends {"argv", "stdin"} to calls.jsonl; `build` with -t/--tag keeps the tag in
# images.json. It answers `image exists`, `image inspect`/`inspect` and `images`/`image ls` from what it built,
# as podman does: a missing image is exit 1 for `exists`, 125 for `inspect`, no line for `images`.
FAKE_RUNTIME = r"""#!{python}
import json, re, sys
from pathlib import Path

HOME = Path({home!r})
IMAGES, CALLS = HOME / "images.json", HOME / "calls.jsonl"
argv = sys.argv[1:]
SUBS = ("build", "image", "images", "inspect", "exists", "ls", "list", "rmi", "rm", "ps", "run", "info", "version")


def values(args, *flags):
    found, i = [], 0
    while i < len(args):
        a = args[i]
        for f in flags:
            if a == f and i + 1 < len(args):
                found.append(args[i + 1])
                i += 1
                break
            if a.startswith(f + "="):
                found.append(a[len(f) + 1:])
                break
        i += 1
    return found


def positional(args):
    out, i = [], 0
    while i < len(args):
        a = args[i]
        if a in ("-t", "--tag", "-f", "--file", "--format", "--filter", "--build-arg", "--layers", "--pull"):
            i += 2
            continue
        if not a.startswith("-") or a == "-":
            out.append(a)
        i += 1
    return out


stdin = sys.stdin.read() if "-" in argv else ""
with open(CALLS, "a") as calls:
    calls.write(json.dumps({{"argv": argv, "stdin": stdin}}) + "\n")
images = json.loads(IMAGES.read_text()) if IMAGES.exists() else {{}}

sub, rest = "", []
for i, a in enumerate(argv):
    if a in SUBS:
        sub, rest = a, argv[i + 1:]
        break
if sub == "image" and rest:
    words = positional(rest)
    if words:
        sub = words[0]
        rest = rest[rest.index(sub) + 1:]


def known(ref):
    for tag in images:
        if ref in (tag, "localhost/" + tag, "docker.io/library/" + tag) or ref == images[tag]["Id"] or (
                len(ref) >= 6 and images[tag]["Id"].startswith(ref)):
            return tag
    return None


def fields(tag):
    repo, _, version = tag.partition(":")
    box = images[tag]
    return {{"ID": box["Id"][:12], "Id": box["Id"], "Repository": repo, "Tag": version,
             "RepoTags": [tag, "localhost/" + tag], "Names": [tag, "localhost/" + tag]}}


def render(fmt, tag):
    if fmt in ("json", "{{{{json .}}}}"):
        return json.dumps(fields(tag))
    return re.sub(r"\{{\{{\s*(?:json\s+)?\.(\w+)\s*\}}\}}", lambda m: str(fields(tag).get(m.group(1), "")), fmt)


if sub == "build":
    for tag in values(rest, "-t", "--tag"):
        images[tag] = {{"Id": "f" * 64}}
    IMAGES.write_text(json.dumps(images))
    print("STEP 1/1: built by the fake runtime")
    sys.exit(0)
if sub == "exists":
    sys.exit(0 if all(known(r) for r in positional(rest)) else 1)
if sub == "inspect":
    refs = positional(rest)
    tags = [known(r) for r in refs]
    if not refs or None in tags:
        print("Error: no such image", file=sys.stderr)
        sys.exit(125)
    fmt = (values(rest, "--format", "-f") or [""])[-1]
    if fmt:
        print("\n".join(render(fmt, t) for t in tags))
    else:
        print(json.dumps([fields(t) for t in tags]))
    sys.exit(0)
if sub in ("images", "ls", "list"):
    refs = positional(rest)
    filters = [f.partition("=")[2] for f in values(rest, "--filter") if f.startswith("reference=")]
    wanted = refs + filters
    tags = [t for t in images if not wanted or any(known(r) == t for r in wanted)]
    fmt = (values(rest, "--format") or [""])[-1]
    if fmt == "json":
        print(json.dumps([fields(t) for t in tags]))
    elif "-q" in rest or "--quiet" in rest:
        print("\n".join(fields(t)["ID"] for t in tags))
    elif fmt:
        print("\n".join(render(fmt, t) for t in tags))
    else:
        print("REPOSITORY TAG IMAGE ID")
        print("\n".join(" ".join((fields(t)["Repository"], fields(t)["Tag"], fields(t)["ID"])) for t in tags))
    sys.exit(0)
sys.exit(0)
"""


def fake_runtime(tmp: Path, bin_dir: Path) -> Path:
    """bin_dir/podman, recording into tmp/podman; returns that folder."""
    home = Path(tmp).resolve() / "podman"
    home.mkdir(parents=True, exist_ok=True)
    runtime = bin_dir / "podman"
    runtime.write_text(
        FAKE_RUNTIME.format(python=sys.executable, home=str(home)), encoding="utf-8"
    )
    runtime.chmod(0o755)
    return home


def calls(home: Path) -> list[dict[str, object]]:
    path = home / "calls.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def builds(home: Path) -> list[list[str]]:
    return [
        [str(a) for a in call["argv"]]  # type: ignore[union-attr]
        for call in calls(home)
        if "build" in call["argv"]  # type: ignore[operator]
    ]


def box(
    tmp: Path, monkeypatch: pytest.MonkeyPatch, keys: dict[str, str]
) -> tuple[dict[str, str], Path, Path]:
    """The kit's home with podman as its runtime, keys in keys.env and a codex login; (env, bin, runtime home)."""
    env = walk.enter_home(tmp, monkeypatch)
    monkeypatch.chdir(tmp)
    bin_dir = Path(env["PATH"])
    conf = importlib.import_module("rudnik.conf")
    seats = importlib.import_module("rudnik.seats")
    walk.write_private(
        seats.keys_path(), "".join(f"{name}={value}\n" for name, value in keys.items())
    )
    walk.write_private(
        Path(env["HOME"]) / ".codex" / "auth.json",
        json.dumps(
            {"tokens": {"access_token": CODEX_ACCESS, "refresh_token": CODEX_REFRESH}}
        ),
    )
    conf.write_found({"machine": {"runtime": "podman"}})
    return env, bin_dir, fake_runtime(tmp, bin_dir)


def needs(seat: object) -> object:
    return dataclasses.replace(seat, state="needs", need="no login it can use")  # type: ignore[type-var]


def test_the_image_text_follows_the_seats_and_is_built_once(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    secrets = {
        "CLAUDE_CODE_OAUTH_TOKEN": CLAUDE_TOKEN,
        "KIMI_API_KEY": KIMI_KEY,
        "DEEPSEEK_API_KEY": DEEPSEEK_KEY,
    }
    env, bin_dir, runtime = box(tmp_path, monkeypatch, secrets)
    walk.fake_cli(bin_dir, "claude", "2.1.0 (Claude Code)")
    walk.fake_cli(bin_dir, "codex", "codex-cli 0.9.0")
    seats = importlib.import_module("rudnik.seats")
    conf = importlib.import_module("rudnik.conf")
    cli = importlib.import_module("rudnik.cli")
    image = importlib.import_module("rudnik.image")

    found = seats.found(env)
    for name, version in (
        ("claude", "2.1.0"),
        ("codex", "0.9.0"),
        ("kimi", "2.1.0"),
        ("deepseek", "2.1.0"),
    ):
        assert (found[name].state, found[name].version) == ("ready", version), found

    # Ready claude and codex, and two key seats that run claude: one line a binary, sorted, at the host's version.
    text = image.containerfile(found)
    assert text.startswith("FROM debian:stable-slim"), text
    # procps brings `ps`, which the kit's own walks of the loop run (spec 340).
    for word in (r"\bpython3\b", r"\bvenv\b", r"\bjust\b", r"\bnpm\b", r"\bprocps\b"):
        assert re.search(word, text), (word, text)
    assert text.count(CLAUDE_LINE) == 1, text
    assert text.count(CODEX_LINE) == 1, text
    assert text.index(CLAUDE_LINE) < text.index(CODEX_LINE), text
    assert "{version}" not in text and "@?" not in text, text

    # A key seat brings its binary though the vendor of that name needs a login; it is installed once.
    claude_out = {
        "deepseek": found["deepseek"],
        "claude": needs(found["claude"]),
    }
    assert image.containerfile(claude_out).count(CLAUDE_LINE) == 1
    both = {**claude_out, "kimi": found["kimi"]}
    assert image.containerfile(both).count(CLAUDE_LINE) == 1

    # A seat that needs a login adds no line, even one whose version could not be read; a base given is the FROM.
    codex_out = {
        "claude": found["claude"],
        "codex": dataclasses.replace(needs(found["codex"]), version="?"),
    }
    lone = image.containerfile(codex_out)
    assert CLAUDE_LINE in lone and "@openai/codex" not in lone and "@?" not in lone
    assert "anthropic-ai/claude-code" not in image.containerfile(
        {"claude": needs(found["claude"]), "codex": found["codex"]}
    )
    based = image.containerfile(found, base="node:22-bookworm")
    assert based.startswith("FROM node:22-bookworm"), based
    assert "debian:stable-slim" not in based, based

    # The tag is the text's: the same for the same seats in another order, another when a version moves.
    tag = image.tag(text)
    assert tag == "rudnik:" + hashlib.sha256(text.encode()).hexdigest()[:12], tag
    assert image.tag(image.containerfile(dict(reversed(list(found.items()))))) == tag
    moved = {**found, "codex": dataclasses.replace(found["codex"], version="0.9.1")}
    assert image.tag(image.containerfile(moved)) != tag

    # Before init (no found.toml) `rudnik image` names the step that is missing, not a runtime to install; it calls none.
    aside = tmp_path / "found.toml.aside"
    _ = conf.found_path().rename(aside)
    _ = capsys.readouterr()
    assert cli.main(["image"]) == cli.EXIT_REFUSED
    err = capsys.readouterr().err
    assert len(err.strip().splitlines()) == 1 and "rudnik init" in err, err
    assert calls(runtime) == [], calls(runtime)
    _ = aside.rename(conf.found_path())

    # ensure() builds that tag once and keeps it in found.toml; asked again, the runtime has it, so no build.
    assert image.ensure() == tag
    built = builds(runtime)
    assert len(built) == 1, calls(runtime)
    assert any(tag in arg for arg in built[0]), built
    assert conf.found()["image"] == tag, conf.found()
    assert conf.found()["machine"] == {"runtime": "podman"}, conf.found()
    assert image.ensure() == tag
    assert len(builds(runtime)) == 1, calls(runtime)

    # `rudnik image` prints the text and builds nothing more.
    _ = capsys.readouterr()
    assert cli.main(["image"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("FROM debian:stable-slim") and CLAUDE_LINE in out, out
    assert len(builds(runtime)) == 1, calls(runtime)

    # Two projects cloned under the state folder: a names its own base at origin/main, b names none.
    assert GIT is not None
    (bin_dir / "git").symlink_to(GIT)
    sandbox = importlib.import_module("rudnik.sandbox")
    project = importlib.import_module("rudnik.project")
    check = 'check = "just check"\n'
    trees: dict[str, Path] = {}
    for name, settings in (("a", f'{check}from = "{A_BASE}"\n'), ("b", check)):
        origin = kit.remote(tmp_path / f"remote-{name}", {".rudnik.toml": settings})
        _ = kit.clone(origin, project.main(name), env)
        trees[name] = conf.state_dir() / name / "features" / "one"
        trees[name].mkdir(parents=True)
    limited = conf.found()
    limited["limits"] = {"gate": {"mem_gb": 2, "cpus": 1}}
    conf.write_found(limited)

    # `rudnik image a` builds a's image from a's base and records it under a alone; the default stays as it was.
    a_tag = image.tag(image.containerfile(seats.found(env), A_BASE))
    assert a_tag != tag
    assert cli.main(["image", "a"]) == 0
    out_a = capsys.readouterr().out
    assert out_a.startswith(f"FROM {A_BASE}"), out_a
    table = conf.found()
    assert table["images"] == {"a": {"from": A_BASE, "tag": a_tag}}, table
    assert (table["image"], table["image_from"]) == (tag, DEFAULT_BASE), table
    built = builds(runtime)
    assert len(built) == 2 and any(a_tag in arg for arg in built[1]), built

    # `rudnik image b` builds the default (the runtime has it) and leaves a's record as it was.
    assert cli.main(["image", "b"]) == 0
    out_b = capsys.readouterr().out
    assert out_b.startswith(f"FROM {DEFAULT_BASE}"), out_b
    table = conf.found()
    assert table["images"] == {"a": {"from": A_BASE, "tag": a_tag}}, table
    assert (table["image"], table["image_from"]) == (tag, DEFAULT_BASE), table
    assert len(builds(runtime)) == 2, calls(runtime)

    # A sandbox of a tree of a runs a's image; one of a tree of b runs the default.
    line_a = sandbox.command(["true"], trees["a"], "gate")
    assert a_tag in line_a and tag not in line_a, line_a
    line_b = sandbox.command(["true"], trees["b"], "gate")
    assert tag in line_b and a_tag not in line_b, line_b

    # a's base moves on origin/main: its sandbox is refused with the command that fixes it, builds nothing and
    # never falls back to the default.
    clone_a = project.main("a")
    _ = (clone_a / ".rudnik.toml").write_text(
        f'{check}from = "{A_MOVED}"\n', encoding="utf-8"
    )
    for args in (
        ["commit", "-q", "-am", "a moves its base"],
        ["push", "-q", "origin", "HEAD:main"],
    ):
        _ = subprocess.run(
            ["git", "-C", str(clone_a), *args], env=env, check=True, capture_output=True
        )
    project.fetch("a")
    assert project.show("a", ".rudnik.toml") == f'{check}from = "{A_MOVED}"\n'
    with pytest.raises(cli.Refused) as refused:
        _ = sandbox.command(["true"], trees["a"], "gate")
    assert "rudnik image a" in str(refused.value), str(refused.value)
    assert len(builds(runtime)) == 2, calls(runtime)
    # b, with no base of its own, still runs the default.
    assert tag in sandbox.command(["true"], trees["b"], "gate")

    # A found.toml from before: `image` with no `image_from` may be a custom tag, so b's sandbox is refused.
    table = conf.found()
    del table["image_from"]
    conf.write_found(table)
    with pytest.raises(cli.Refused) as refused:
        _ = sandbox.command(["true"], trees["b"], "gate")
    assert "rudnik image" in str(refused.value), str(refused.value)
    assert len(builds(runtime)) == 2, calls(runtime)

    # No token or key reaches the text, the build's arguments or what was handed to the build.
    handed = json.dumps(calls(runtime))
    for secret in (*secrets.values(), CODEX_ACCESS, CODEX_REFRESH):
        for where in (text, based, out, out_a, out_b, handed):
            assert secret not in where, secret


def test_a_seat_with_no_version_or_no_line_is_refused(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # The shipped lines live in 006's tables: 013 adds no fragment, so vendors.load() holds each vendor once.
    vendors = importlib.import_module("rudnik.vendors")
    shipped = vendors.load()
    assert (
        shipped["claude"]["install"]
        == "npm install -g @anthropic-ai/claude-code@{version}"
    )
    assert shipped["codex"]["install"] == "npm install -g @openai/codex@{version}"
    fragments = sorted(path.name for path in SHIPPED.glob("*.toml"))
    assert not [name for name in fragments if "013" in name], fragments

    env, bin_dir, runtime = box(
        tmp_path,
        monkeypatch,
        {"CLAUDE_CODE_OAUTH_TOKEN": CLAUDE_TOKEN, "MINE_TOKEN": MINE_TOKEN},
    )
    walk.fake_cli(bin_dir, "claude", "2.1.0 (Claude Code)")
    walk.fake_cli(bin_dir, "codex", "codex-cli (no version here)")
    seats = importlib.import_module("rudnik.seats")
    conf = importlib.import_module("rudnik.conf")
    cli = importlib.import_module("rudnik.cli")
    image = importlib.import_module("rudnik.image")

    def refused_everywhere(*words: str) -> None:
        found = seats.found(env)
        with pytest.raises(cli.Refused) as refused:
            text = image.containerfile(found)
            assert "@?" not in text, text
        for word in words:
            assert word in str(refused.value), (word, str(refused.value))
        _ = capsys.readouterr()
        assert cli.main(["image"]) == cli.EXIT_REFUSED
        said = capsys.readouterr()
        for word in words:
            assert word in said.err, (word, said.err)
        assert "@?" not in said.out, said.out
        assert builds(runtime) == [], calls(runtime)
        assert "image" not in conf.found(), conf.found()

    # A ready codex whose --version printed none: the image never installs a floating version.
    found = seats.found(env)
    assert (found["codex"].state, found["codex"].version) == ("ready", "?"), found
    refused_everywhere("codex", "--version")

    # A ready vendor of the user's own whose binary has no install line, by its table or one named as the binary.
    walk.fake_cli(bin_dir, "codex", "codex-cli 0.9.0")
    walk.fake_cli(bin_dir, "mine", "mine 3.4.5")
    mine = {
        "family": "mine",
        "writes": True,
        "command": ["mine", "-p", "{model}"],
        "models": {"build": "mine-1.0", "review": "mine-1.0", "plan": "mine-1.0"},
        "login": {"kind": "token", "name": "MINE_TOKEN", "make": "mine login"},
    }
    conf.write_atomic(conf.mine_path(), conf.dump({"vendors": {"mine": mine}}))
    found = seats.found(env)
    assert (found["mine"].state, found["mine"].version) == ("ready", "3.4.5"), found
    refused_everywhere("mine", "install")

    # The line set in [vendors.mine] is laid over the shipped tables and installs the host's version.
    mine["install"] = "pip install mine-cli=={version}"
    conf.write_atomic(conf.mine_path(), conf.dump({"vendors": {"mine": mine}}))
    text = image.containerfile(seats.found(env))
    assert "pip install mine-cli==3.4.5" in text, text
    assert CLAUDE_LINE in text and CODEX_LINE in text, text


# Spec 276: what a project's package.json or .nvmrc says, and the sed that names Node's tarball for Debian's arch.
NODE_22 = json.dumps({"engines": {"node": ">=22.11 <23"}})
NODE_24 = json.dumps({"engines": {"node": "^24.2"}})
NODE_SED = "sed 's/amd64/x64/;s/armhf/armv7l/;s/ppc64el/ppc64le/'"
NPM_TEST = 'check = "npm test"\n'

# A runtime whose every build fails: it notes the build's argv in tries and hands any other call to the fake runtime.
FAILING_RUNTIME = r"""#!{python}
import os, sys
if "build" in sys.argv[1:]:
    with open({tries!r}, "a") as tries:
        tries.write(" ".join(sys.argv[1:]) + "\n")
    print("STEP 1/1: failed by the fake runtime")
    sys.exit(1)
os.execv({real!r}, [{real!r}, *sys.argv[1:]])
"""


def _commit(clone: Path, path: str, text: str, env: dict[str, str]) -> None:
    """Commit path holding text in clone and push it to its remote's main."""
    _ = (clone / path).write_text(text, encoding="utf-8")
    for args in (
        ["add", path],
        ["commit", "-q", "-m", f"{path} moves"],
        ["push", "-q", "origin", "HEAD:main"],
    ):
        _ = subprocess.run(
            ["git", "-C", str(clone), *args], env=env, check=True, capture_output=True
        )


def test_a_node_project_runs_the_node_it_asks_for(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    env, bin_dir, runtime = box(
        tmp_path, monkeypatch, {"CLAUDE_CODE_OAUTH_TOKEN": CLAUDE_TOKEN}
    )
    walk.fake_cli(bin_dir, "claude", "2.1.0 (Claude Code)")
    seats = importlib.import_module("rudnik.seats")
    conf = importlib.import_module("rudnik.conf")
    cli = importlib.import_module("rudnik.cli")
    image = importlib.import_module("rudnik.image")
    tag = image.ensure()
    limited = conf.found()
    limited["limits"] = {"gate": {"mem_gb": 2, "cpus": 1}}
    conf.write_found(limited)

    # Four projects cloned under the state folder: c asks by engines.node, d by .nvmrc, e names no number, f nothing.
    assert GIT is not None
    (bin_dir / "git").symlink_to(GIT)
    sandbox = importlib.import_module("rudnik.sandbox")
    mounts = importlib.import_module("rudnik.mounts")
    project = importlib.import_module("rudnik.project")
    asks = {
        "c": {"package.json": NODE_22},
        "d": {".nvmrc": "v24.1.0\n"},
        "e": {"package.json": json.dumps({"engines": {"node": "lts/*"}})},
        "f": {},
    }
    trees: dict[str, Path] = {}
    for name, files in asks.items():
        origin = kit.remote(
            tmp_path / f"remote-{name}", {".rudnik.toml": NPM_TEST, **files}
        )
        _ = kit.clone(origin, project.main(name), env)
        trees[name] = conf.state_dir() / name / "features" / "one"
        trees[name].mkdir(parents=True)
    assert [mounts.node_of(n) for n in "cdef"] == ["22", "24", None, None]

    # `rudnik image c` prints the default base, the distribution's Node and then the newest 22.x from nodejs.org, its
    # sum checked; it records c's image under c alone, and c's sandbox runs it.
    c_tag = image.tag(image.containerfile(seats.found(env), None, "22"))
    assert c_tag != tag
    _ = capsys.readouterr()
    assert cli.main(["image", "c"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("FROM debian:stable-slim\n"), out
    for word in ("https://nodejs.org/dist/latest-v22.x", "sha256sum -c", NODE_SED):
        assert word in out, (word, out)
    assert out.index("nodejs npm") < out.index("latest-v22.x"), out
    assert conf.found()["images"] == {"c": {"node": "22", "tag": c_tag}}, conf.found()
    assert conf.found()["image"] == tag, conf.found()
    line_c = sandbox.command(["true"], trees["c"], "gate")
    assert c_tag in line_c and tag not in line_c, line_c

    # d has no image yet: its sandbox is refused naming its Node and the command; for_project builds it once.
    with pytest.raises(cli.Refused) as refused:
        _ = sandbox.command(["true"], trees["d"], "gate")
    for word in ("with Node 24", "rudnik image d"):
        assert word in str(refused.value), (word, str(refused.value))
    before = len(builds(runtime))
    image.for_project("d")
    image.for_project("d")
    assert len(builds(runtime)) == before + 1, calls(runtime)
    d_tag = conf.found()["images"]["d"]["tag"]
    assert conf.found()["images"]["d"] == {"node": "24", "tag": d_tag}, conf.found()
    assert d_tag not in (tag, c_tag), d_tag
    assert any(d_tag in arg for arg in builds(runtime)[-1]), builds(runtime)
    line_d = sandbox.command(["true"], trees["d"], "gate")
    assert d_tag in line_d and tag not in line_d, line_d

    # e and f name no Node: nothing is built or recorded for them, and they run the default.
    before = len(builds(runtime))
    image.for_project("e")
    image.for_project("f")
    assert len(builds(runtime)) == before, calls(runtime)
    assert sorted(conf.found()["images"]) == ["c", "d"], conf.found()
    for name in "ef":
        line = sandbox.command(["true"], trees[name], "gate")
        assert tag in line and c_tag not in line and d_tag not in line, line

    # c's main moves to Node 24: its sandbox is refused until for_project records d's image, the same text built.
    _commit(project.main("c"), "package.json", NODE_24, env)
    project.fetch("c")
    with pytest.raises(cli.Refused) as refused:
        _ = sandbox.command(["true"], trees["c"], "gate")
    assert "with Node 24" in str(refused.value), str(refused.value)
    before = len(builds(runtime))
    image.for_project("c")
    assert conf.found()["images"]["c"] == {"node": "24", "tag": d_tag}, conf.found()
    assert len(builds(runtime)) == before, calls(runtime)
    line_c = sandbox.command(["true"], trees["c"], "gate")
    assert d_tag in line_c and c_tag not in line_c, line_c

    # Every build exited 0, so each removed its own log; the one shared log is never written.
    assert sorted(conf.state_dir().glob("image-build-*.log")) == []
    assert not (conf.state_dir() / "image-build.log").exists()


def test_a_step_builds_its_projects_image_from_the_main_it_fetched(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    env, bin_dir, runtime = box(
        tmp_path, monkeypatch, {"CLAUDE_CODE_OAUTH_TOKEN": CLAUDE_TOKEN}
    )
    walk.fake_cli(bin_dir, "claude", "2.1.0 (Claude Code)")
    seats = importlib.import_module("rudnik.seats")
    conf = importlib.import_module("rudnik.conf")
    cli = importlib.import_module("rudnik.cli")
    image = importlib.import_module("rudnik.image")
    tag = image.ensure()
    limited = conf.found()
    limited["limits"] = {"gate": {"mem_gb": 2, "cpus": 1}}
    conf.write_found(limited)

    # Project c asks for Node 22 at main and has a feature at the gated step.
    assert GIT is not None
    (bin_dir / "git").symlink_to(GIT)
    sandbox = importlib.import_module("rudnik.sandbox")
    project = importlib.import_module("rudnik.project")
    feature = importlib.import_module("rudnik.feature")
    loop = importlib.import_module("rudnik.loop")
    step = importlib.import_module("rudnik.verbs.step")
    origin = kit.remote(
        tmp_path / "remote-c", {".rudnik.toml": NPM_TEST, "package.json": NODE_22}
    )
    _ = kit.clone(origin, project.main("c"), env)
    spec = "001-one"
    f = feature.Feature("c", spec)
    f.work.mkdir(parents=True)
    f.tree.mkdir(parents=True)
    result = f.work / loop.RESULT

    def at(name: str) -> None:
        (f.work / feature.STATUS).write_text(
            json.dumps({"step": name}) + "\n", encoding="utf-8"
        )
        result.unlink(missing_ok=True)

    # Each step's own work is a stand-in that notes it ran and what the gate's sandbox would run then.
    ran: list[str] = []
    lines: list[str] = []

    def stand_in(name: str) -> Callable[[object], str]:
        def run(_: object) -> str:
            ran.append(name)
            if name != "landing":
                lines.append(sandbox.command(["true"], f.tree, "gate"))
            return f"{name} ran"

        return run

    for name in ("building", "gated", "landing"):
        monkeypatch.setitem(step.STEPS, name, stand_in(name))

    # Another clone moves c's main to Node 24; this clone has not fetched it, so the step's own fetch must bring it.
    _commit(
        kit.clone(origin, tmp_path / "elsewhere", env), "package.json", NODE_24, env
    )
    assert project.show("c", "package.json") == NODE_22
    node_24 = image.tag(image.containerfile(seats.found(env), None, "24"))

    # Every build fails: the gated step answers `raised`, the building step `failed`, each naming the build's own log
    # in the state folder, and neither step's work runs.
    real = bin_dir / "podman.real"
    _ = (bin_dir / "podman").rename(real)
    tries = tmp_path / "tries"
    failing = bin_dir / "podman"
    _ = failing.write_text(
        FAILING_RUNTIME.format(python=sys.executable, tries=str(tries), real=str(real)),
        encoding="utf-8",
    )
    failing.chmod(0o755)
    logs: set[Path] = set()
    for name, word in (("gated", "raised"), ("building", "failed")):
        at(name)
        assert cli.main(["step", "c", spec]) == 0
        answer = result.read_text(encoding="utf-8").strip()
        assert answer.startswith(f"{word} building {node_24} failed"), answer
        named = re.search(r"the log is (\S+)$", answer)
        assert named is not None, answer
        log = Path(named[1])
        assert log.parent == conf.state_dir() and log.is_file(), answer
        assert log.name.startswith("image-build-") and log.suffix == ".log", answer
        assert "failed by the fake runtime" in log.read_text(encoding="utf-8")
        logs.add(log)
        assert ran == [], ran
    assert len(tries.read_text(encoding="utf-8").splitlines()) == 2
    assert "images" not in conf.found(), conf.found()

    # The landing runs no sandbox: it neither fetches nor builds, so it lands with the remote out of reach.
    aside = tmp_path / "remote-aside"
    _ = origin.rename(aside)
    at("landing")
    assert cli.main(["step", "c", spec]) == 0
    assert result.read_text(encoding="utf-8") == "landing ran\n"
    assert ran == ["landing"], ran
    assert len(tries.read_text(encoding="utf-8").splitlines()) == 2

    # A refused fetch is no failed build: it raises out of the step, which answers nothing and runs nothing.
    at("gated")
    assert cli.main(["step", "c", spec]) == cli.EXIT_REFUSED
    assert not result.exists()
    assert ran == ["landing"], ran
    _ = aside.rename(origin)

    # The runtime builds again: the gated step builds Node 24's image and records it before its work, whose
    # sandbox runs it. The failed builds' log was left; the build that exits 0, of the same tag in this same
    # process, writes that log again and removes it.
    assert set(conf.state_dir().glob("image-build-*.log")) == logs
    _ = real.replace(bin_dir / "podman")
    at("gated")
    assert cli.main(["step", "c", spec]) == 0
    assert result.read_text(encoding="utf-8") == "gated ran\n"
    assert ran == ["landing", "gated"], ran
    assert conf.found()["images"] == {"c": {"node": "24", "tag": node_24}}, conf.found()
    assert len(lines) == 1 and node_24 in lines[0] and tag not in lines[0], lines
    built = builds(runtime)
    assert len(built) == 2 and any(node_24 in arg for arg in built[1]), built
    assert sorted(conf.state_dir().glob("image-build-*.log")) == []
