"""Print where configuration lives, the effective configuration, and which keys are yours."""

from rudnik import cli, conf


def main(args: list[str]) -> int:
    if args:
        raise cli.Refused(f"config takes no arguments, got {' '.join(args)!r}")
    effective = conf.load()
    print(f"found:  {conf.found_path()}\nconfig: {conf.mine_path()}\n")
    nothing = "nothing set yet: rudnik init writes found.toml"
    print(conf.dump(effective) if effective else nothing)
    if yours := conf.dotted_keys(conf.mine()):
        print("yours:", ", ".join(yours))
    return 0
