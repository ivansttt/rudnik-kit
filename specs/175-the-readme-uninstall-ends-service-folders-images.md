# The README's Uninstall removes the service, the sandboxes, the folders and the images

## What
Split from 161-uninstall-removes-the-service-the-folders-and-the-images, stopped the project session decides: 3 builds without a landing -- split the spec or change it. Its work so far is the tag archive/161-uninstall-removes-the-service-the-folders-and-the-images on GitHub: reuse what holds.

The README's **Uninstall** is now only `uv tool uninstall rudnik`, or `pipx uninstall rudnik` (README.md, the last section, the sentence that begins **Uninstall**). That leaves four things on the box. (1) The user service from `rudnik service install` (rudnik/verbs/service.py, UNIT `rudnik.service`), which keeps starting a `rudnik run` that is gone; `rudnik service remove` disables it and deletes the unit. The unit carries `Environment="RUDNIK_CONFIG=..."` and `RUDNIK_STATE` when they were set at install (service.py COPIED_PATHS), so its folders can differ from the uninstalling shell's; once the unit is removed those paths are lost. (2) The sandbox containers labelled `rudnik.owner` (rudnik/sweep.py OWNER_LABEL). The unit has KillMode=process, so they outlive the loop. (3) The configuration folder `~/.config/rudnik` or `$RUDNIK_CONFIG` (rudnik/conf.py config_dir), which holds keys.env with the tokens, and the state folder `~/.local/state/rudnik` or `$RUDNIK_STATE` (conf.state_path). (4) The sandbox images tagged `rudnik:<hash>` (rudnik/image.py tag), several GB each.

The builder changes README.md only. The Uninstall text gives these steps in this order:
1. If the service was installed: first `systemctl --user show -p Environment rudnik.service`, which prints the RUDNIK_CONFIG and RUDNIK_STATE the service used (if any), then `rudnik service remove`. Otherwise stop a foreground `rudnik run`.
2. `podman ps -aq --filter label=rudnik.owner | xargs -r podman rm -f` (the `xargs -r` runs nothing when no container matches, so an uninstall with none left does not error).
3. `uv tool uninstall rudnik` (or `pipx uninstall rudnik`).
4. Delete the two folders, named with their variables: `~/.config/rudnik` or `$RUDNIK_CONFIG`, and `~/.local/state/rudnik` or `$RUDNIK_STATE`, using the paths step 1 printed when the service set them. It says the configuration folder holds the tokens.
5. `podman images -q --filter reference=rudnik | xargs -r podman image rm` (again nothing runs on an empty list).
It says `docker` works the same way for the two podman steps. `tests/test_readme.py` is the lock: the kit writes it on top of main's file as it is now, after 154 and 159 landed. The builder never edits it. There is no dependency: everything named above is already on main. Out of scope: a `rudnik uninstall` verb, and the rehearsal's runner image.

## Acceptance
- [x] Test first (the lock, not the builder): extend `test_every_command_the_readme_shows_is_one_the_kit_has` in `tests/test_readme.py` on top of main's file, keeping every check 154 and 159 put there. The README's **Uninstall** text names `systemctl --user show -p Environment rudnik.service`, `rudnik service remove`, `--filter label=rudnik.owner | xargs -r`, `uv tool uninstall rudnik`, `~/.config/rudnik`, `~/.local/state/rudnik` and `--filter reference=rudnik | xargs -r`, in that order. With a temp HOME and neither RUDNIK_CONFIG nor RUDNIK_STATE set, `conf.config_dir()` and `conf.state_path()` are those two folders under it. `image.tag("x")` begins `rudnik:`, `sweep.OWNER_LABEL` is `rudnik.owner`, `service.UNIT` is `rudnik.service`, `service.COPIED_PATHS` holds `RUDNIK_CONFIG` and `RUDNIK_STATE`, and `remove` is one of `rudnik service`'s forms. On the kit as it is, the Uninstall text names none of the folders, so the walk fails.
- [x] Bounded growth: in the lock, `README_MAX_LINES` is main's value plus 5 (143 + 5 = 148 on main today), and its comment says 143 before this spec and 5 for the Uninstall steps. README.md grows by no more than 5 lines.
- [x] `tests/test_readme.py` passes with the README edit alone, and the builder's diff touches README.md only.

## Files
- README.md
- tests/test_readme.py
