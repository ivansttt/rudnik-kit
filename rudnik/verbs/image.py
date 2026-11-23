"""Print the sandbox image's Containerfile and build it unless the runtime has it: `rudnik image [project]`."""

from rudnik import cli, image, sandbox, seats


def main(args: list[str]) -> int:
    if len(args) > 1:
        raise cli.Refused(f"image takes one project at most, got {' '.join(args)!r}")
    name = args[0] if args else None
    base, node = (
        (sandbox.base_of(name), sandbox.node_of(name)) if name else (None, None)
    )
    print(image.containerfile(seats.found(), base, node), end="")
    _ = image.ensure(base, name, node)
    return 0
