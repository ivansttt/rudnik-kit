"""Print what this box is and the limits the kit puts on it, as TOML; writes nothing."""

from rudnik import cli, conf, detect


def main(args: list[str]) -> int:
    if args:
        raise cli.Refused(f"machine takes no arguments, got {' '.join(args)!r}")
    found = detect.machine()
    print(conf.dump({"machine": found, "limits": detect.limits(found)}), end="")
    return 0
