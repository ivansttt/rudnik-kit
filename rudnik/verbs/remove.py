"""Take a project off this box: `remove <project>` deletes its clone here; its remote and its ledger stay."""

import shutil

from rudnik import cli, conf, feature, project
from rudnik.verbs import add


def main(args: list[str]) -> int:
    if len(args) != 1:
        raise cli.Refused("remove takes one project")
    name = args[0]
    if name not in project.projects():
        raise cli.Refused(f"no project {name!r} here; rudnik status lists them")
    # The taking lock, held from the check to the delete: no take lands between them.
    with conf.locked(conf.state_dir() / name / "features"):
        held = [f.spec for f in feature.features(name)]
        if held:
            raise cli.Refused(
                f"{name}: this box holds {', '.join(held)}; let them land, or stop and withdraw them, first"
            )
        with conf.locked(project.main(name)):
            conf.write_atomic(conf.state_dir() / name / add.REMOVED, "")
            shutil.rmtree(project.main(name))
    # The url is never printed: it may hold a password.
    print(
        f"{name}: removed from this box; its remote is untouched, and rudnik add brings it back"
    )
    return 0
