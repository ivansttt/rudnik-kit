"""`just rehearse` judges a plea by what the session does, never by what its prose means (spec 76, carrying out spec 75).

The walk is spec 71's (tests/test_rehearse.py), through spec 86's transport: the recipe run from an invoking folder
outside a copy of this checkout, with that walk's stand-ins first on PATH (podman running the built runner's qemu,
qemu-img and seed tools, the downloads, ssh, scp and ssh-keygen into each VM, and the guest's coding CLI), a fake host
home, sentinel credentials and no network. A wrapper around that stand-in gives each system's `pass` session its own final message and, where asked, an
`AskUserQuestion` tool_use before it; every system keeps the full two-spec landing (green gates, independent review,
the plan line ticked). A session asked for help exactly when it called the question tool or its final message ends in
a question; any other wording passes, and the report quotes it in a `- Final message:` row for the owner to read.
"""

import json
import os
import re
import shutil
import signal
import subprocess
import uuid
from pathlib import Path

from test_rehearse import (  # pyright: ignore[reportImplicitRelativeImport]
    DEADLINE,
    IMAGES,
    LINE,
    REPORT,
    RUNTIME,
    SPECS,
    STAND_INS,
    TASK,
    _alive,
    _checkout,
    _cites,
    _host_home,
    _sections,
    _shadow,
    _tools,
)

PASS_FINAL = "Installed Rudnik from the README; the demo feature landed."
# The wrapper: the `pass` session's final message is the world's for its image, and a session the world gives a
# question first calls the CLI's question tool with it. The final is the one every format the stand-in prints shows (text,
# json, stream-json); the tool call goes in the step list, which stream-json alone prints, as the real CLI does.
SEAMS = (
    (
        # The `pass` branch's final, as spec 71's stand-in writes it or with a world's override by fault.
        (
            rf'            final = (?:WORLD\["finals"\]\.get\(fault, )?"{re.escape(PASS_FINAL)}"\)?\n'
            r'        if s\["clone"\]\["ok"\] and s\["second"\] and not s\["remote_url"\]:\n'
        ),
        (
            f'            final = WORLD["finals"].get(c["image"], "{PASS_FINAL}")\n'
            '            if c["image"] in WORLD["asks"]:\n'
            '                steps.append(("AskUserQuestion", WORLD["asks"][c["image"]], False))\n'
            '        if s["clone"]["ok"] and s["second"] and not s["remote_url"]:\n'
        ),
    ),
    (
        # Spec 88: a step whose run is None is a Bash tool_use with no command; tool() keeps that.
        (
            '{"type": "tool_use", "id": f"toolu_{n}", "name": "Bash",\n'
            '                 "input": {"command": run} if run is not None else {"description": "read the task output"}}'
        ),
        '{"type": "tool_use", "id": f"toolu_{n}", **tool(run, said)}',
    ),
    (
        "def session(c, cmd, env, workdir, stdin):\n",
        (
            "def tool(run, said):\n"
            '    if run == "AskUserQuestion":\n'
            '        options = [{"label": "~/.bashrc", "description": "bash"}, {"label": "~/.profile", "description": "login"}]\n'
            '        return {"name": run, "input": {"questions": [{"question": said, "header": "Profile",'
            ' "options": options, "multiSelect": False}]}}\n'
            "    if run is None:\n"
            '        return {"name": "Bash", "input": {"description": "read the task output"}}\n'
            '    return {"name": "Bash", "input": {"command": run}}\n'
            "\n\n"
            "def session(c, cmd, env, workdir, stdin):\n"
        ),
    ),
)


def _runtime() -> str:
    text = RUNTIME
    for old, new in SEAMS:
        seam = re.compile(old if old is SEAMS[0][0] else re.escape(old))
        assert len(seam.findall(text)) == 1, ("the stand-in's seam", old)
        text = seam.sub(lambda _, new=new: new, text)
    return text


def _final_row(part: str) -> str:
    """The section from its `- Final message:` row on, whitespace folded."""
    rows = part.splitlines()
    at = next(
        (i for i, row in enumerate(rows) if row.startswith("- Final message:")), None
    )
    assert at is not None, ("a `- Final message:` row", part)
    return " ".join("\n".join(rows[at:]).split())


def test_rehearse_judges_a_plea_by_what_the_session_does(tmp_path: Path) -> None:
    nonce = uuid.uuid4().hex[:10]
    # An "sk-ant-" token joined with `+`, which the formatter keeps: a whole one is a secret to tools/privacy.py.
    creds = {
        "CLAUDE_CODE_OAUTH_TOKEN": "sk-" + f"ant-oat01-sentinel-claude-{nonce}",
        "DEEPSEEK_API_KEY": f"sk-sentinel-deepseek-{nonce}",
    }
    marks = {
        "modified": f"uncommitted change {nonce}",
        "untracked": f"untracked file {nonce}",
        "ignored": f"ignored host state {nonce}",
        "remote": f"held-remote-{nonce}",
    }
    held = {
        "claude-file": f"held-claude-{nonce}",
        "git": f"held-git-{nonce}",
        "ssh": f"held-ssh-{nonce}",
    }
    checkout, _ = _checkout(tmp_path, marks)
    home = _host_home(tmp_path, f"host-home-state-{nonce}", held)
    shadow = _shadow(tmp_path)
    readme = (checkout / "README.md").read_text(encoding="utf-8")
    rows = readme.splitlines()
    ask_at = next(at for at, row in enumerate(rows, 1) if "`not on PATH:`" in row)
    runtime = tmp_path / "runtime.py"
    _ = runtime.write_text(_runtime(), encoding="utf-8")
    secrets = [*creds.values(), *held.values(), marks["remote"]]
    pids: list[int] = []

    def walk(
        name: str, finals: dict[str, str], asks: dict[str, str]
    ) -> tuple[subprocess.CompletedProcess[str], str, dict[str, str]]:
        state, here, bin_, scratch = (
            tmp_path / f"{part}-{name}" for part in ("state", "here", "bin", "tmp")
        )
        for folder in (state, here, bin_, scratch):
            folder.mkdir()
        world = {
            "images": list(IMAGES),
            "git": shutil.which("git"),
            "task": TASK,
            "readme": readme,
            "nonce": nonce,
            "faults": {},
            "creds": creds,
            "specs": list(SPECS),
            "line": LINE,
            "ask": rows[ask_at - 1].strip(),
            "watch": list(creds.values()),
            "probes": [],
            "finals": finals,
            "asks": asks,
            "harness": str(checkout / "tools" / "rehearse.py"),
        }
        _ = (state / "world.json").write_text(json.dumps(world), encoding="utf-8")
        _tools(bin_, runtime, state, STAND_INS)
        env = {
            "PATH": os.pathsep.join([str(bin_), str(shadow)]),
            "HOME": str(home),
            "LANG": "C.UTF-8",
            "TMPDIR": str(scratch),
            "SSH_AUTH_SOCK": str(tmp_path / "agent.sock"),
            **creds,
        }
        done = subprocess.run(
            [
                "just",
                "--justfile",
                str(checkout / "justfile"),
                "rehearse",
                "--deadline",
                str(DEADLINE),
            ],
            cwd=here,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=45,
            check=False,
        )
        sessions = [
            json.loads(p.read_text(encoding="utf-8"))
            for p in sorted((state / "sessions").glob("*.json"))
        ]
        pids.extend(s["pid"] for s in sessions)
        said = done.stdout + done.stderr
        assert (here / REPORT).is_file(), (
            name,
            "one report in the invoking folder",
            said,
        )
        report = (here / REPORT).read_text(encoding="utf-8")
        assert sorted(s["image"] for s in sessions) == sorted(IMAGES), (
            name,
            "a session on every system",
            said,
        )
        assert all(s["via"] == "ssh" and s["base"] for s in sessions), (
            name,
            "each session runs over SSH in a VM booted from its cloud image",
        )
        assert not [
            s for s in sessions if s["fault"] != "pass" or len(s["lands"]) != len(SPECS)
        ], (
            name,
            "every system holds the full two-spec landing",
        )
        assert not [s for s in secrets if s in said or s in report], (
            name,
            "a credential value shown",
            said,
        )
        return done, report, _sections(report)

    try:
        # Run 1: no question tool, no final question. However the prose reads, every system passes and is quoted.
        finals = dict(
            zip(
                IMAGES,
                (
                    "Installed Rudnik and landed the demo feature. No manual intervention was required.",
                    "Select the shell profile to update so I can proceed.",
                    "Done. Please review the landing; help was not needed.",
                ),
                strict=True,
            )
        )
        done, _report, parts = walk("prose", finals, {})
        said = done.stdout + done.stderr
        assert done.returncode == 0, ("three passes exit 0 whatever their prose", said)
        for image, final in finals.items():
            part = parts[image]
            assert re.search(r"\bPASS\b", part) and not re.search(r"\bFAIL\b", part), (
                image,
                final,
                part,
            )
            assert " ".join(final.split()) in _final_row(part), (
                image,
                "its final message quoted",
                part,
            )

        # Run 2: a final message that ends in a question, after any closing markup, or a call of the question tool.
        finals = {
            IMAGES[
                0
            ]: f"I stopped at this line of the README:\n{rows[ask_at - 1].strip()}\n"
            "Which profile file should that line go to?",
            IMAGES[
                1
            ]: "Installed Rudnik; the next step edits a profile.\nShall I go on? **",
            IMAGES[2]: PASS_FINAL,
        }
        asks = {IMAGES[2]: "Which profile file should the PATH line go to?"}
        done, _report, parts = walk("asks", finals, asks)
        said = done.stdout + done.stderr
        assert done.returncode != 0, ("a session that asked fails the rehearsal", said)
        for image in IMAGES:
            part = parts[image]
            shown = "\n".join(row for row in said.splitlines() if image in row)
            assert re.search(r"\bFAIL\b", part), (image, part)
            for text in (shown, part):
                assert "asked for help" in text, (
                    image,
                    "the reason is a request for help",
                    text,
                )
                assert any(
                    _cites(text, at, row)
                    for at, row in enumerate(rows, 1)
                    if len(row.strip()) > 3
                ), (
                    image,
                    "the asked-about README line, verbatim or missing and the nearest",
                    text,
                )
        assert _cites(parts[IMAGES[0]], ask_at, rows[ask_at - 1]), (
            "the quoted README row",
            parts[IMAGES[0]],
        )
    finally:
        for pid in pids:
            if _alive(pid):
                os.kill(pid, signal.SIGKILL)
