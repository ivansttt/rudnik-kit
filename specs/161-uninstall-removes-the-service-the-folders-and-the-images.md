# Uninstall removes the service, the folders and the images

## What

The publish audit on 19 Nov 2026 found this and reproduced it the same day on main cb1b2fd. The README's **Uninstall** is "`uv tool uninstall rudnik`,
or `pipx uninstall rudnik` if pipx installed it". That removes the command. Everything else the kit put on the box stays:

- the user service that `rudnik service install` wrote. After each reboot it keeps starting a `rudnik run` that no longer exists. `rudnik service remove` disables the service and deletes the unit file;
- the builds and gates the loop started. The unit has `KillMode=process` (`rudnik/verbs/service.py`), so removing the service ends only the loop. Each sandbox the loop started is a container labelled `rudnik.owner` (`rudnik/sweep.py`'s `OWNER_LABEL`). That container keeps working in the state folder and keeps its image in use;
- the configuration folder, `~/.config/rudnik` or `$RUDNIK_CONFIG` (`rudnik/conf.py`). It holds `keys.env`, which has the model tokens and keys;
- the state folder, `~/.local/state/rudnik` or `$RUDNIK_STATE`. It has each project's clone, features and ledger;
- the sandbox images, tagged `rudnik:<hash>` (`rudnik/image.py`'s `tag`). Each is several GB.

Checked the same day: `podman images -q --filter reference=rudnik` lists the `rudnik:<hash>` image and no image whose name
begins `rudnik-`. Docker's `reference` and `label` filters take the same form as podman's.

The builder changes README.md only. Its **Uninstall** text gives these steps in this order:
1. `rudnik service remove` if the service was installed, or stop a foreground `rudnik run`.
2. `podman rm -f $(podman ps -aq --filter label=rudnik.owner)`. This ends the builds and gates still running.
3. `uv tool uninstall rudnik` (or `pipx uninstall rudnik`).
4. Delete the two folders, named with their variables.
5. `podman image rm $(podman images -q --filter reference=rudnik)`.

For steps 2 and 5 the text says `docker` works the same way. It also says the configuration folder holds the tokens.

`tests/test_readme.py` is the lock. The kit writes it before the build, and the builder never edits it. The lock adds this spec's
walk on top of the file as it is on main. That file already has 154's checks, so this lock keeps every assertion 154's relock
made (e79e9e1, 8b9c385) and adds the Uninstall walk. The lock also raises `README_MAX_LINES` from its value on main by 4,
the most this change adds: 130 becomes 134 on main today. If 159 lands first, the lock adds 4 to 159's value. The builder fits
the Uninstall text within that bound, in the README's last section where **Uninstall** is now.

19 Nov 2026, after three builds: 154's and 159's relocks of `tests/test_readme.py` carried none of this spec's walk, and the builder
read `README_MAX_LINES` as the limit it must keep under. The walk is this spec's to add again, and it raises `README_MAX_LINES` (143 on
main today) by the lines the Uninstall text adds, in the same change.

## Acceptance
- [ ] Test first (the lock, not the builder): extend `test_every_command_the_readme_shows_is_one_the_kit_has` in `tests/test_readme.py`. The README's
  **Uninstall** text names `rudnik service remove`, `--filter label=rudnik.owner`, `uv tool uninstall rudnik`, `~/.config/rudnik`,
  `~/.local/state/rudnik` and `--filter reference=rudnik`, in that order. With a temp HOME and neither variable set, `conf.config_dir()` and
  `conf.state_path()` are those two folders under it. `image.tag("x")` begins `rudnik:`, `sweep.OWNER_LABEL` is `rudnik.owner`, and `remove` is one of `rudnik service`'s forms.
  On the kit as it is, the Uninstall text names none of the folders. Every check already in the file stays.
- [ ] `tests/test_readme.py` passes with the README edit alone. The builder's diff touches README.md only.
- [ ] Bounded growth: README.md grows by no more than 4 lines. In the lock, `README_MAX_LINES` is main's value plus 4 (134 on main today), and its comment says that 161's Uninstall steps add the 4.

## Files
- README.md
- tests/test_readme.py (the lock's; the builder does not edit it)

## Size
About 4 lines in README.md (the builder's) and 14 in tests/test_readme.py (the lock's).

## Depends on

## Out of scope
A `rudnik uninstall` verb: the command cannot remove itself, and a few lines a person reads before deleting their tokens are the
safer form. Ending a build's host-side process any way other than through its container. The rehearsal's runner image (`rudnik-rehearsal-runner`): it belongs to the kit's builders, and `just rehearse` makes it.
Changing any test other than through the lock.
