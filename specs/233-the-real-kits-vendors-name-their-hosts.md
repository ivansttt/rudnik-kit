# the real kit's vendors name their hosts

## What
21 Nov 2026: `just real` (docs/ready.md: it must be green before anyone is asked to install) is red on main.
`tests/real/test_real.py::test_the_demo_lands_in_the_default_image_and_no_container_outlives_its_call` fails at its doctor step:
`MISS hosts: vendor one, two names no hosts: add `hosts = [...]` to its table`, so doctor prints `FAIL hosts` and no `PASS`.
Spec 212 made every vendor row name its `hosts` and doctor's `_hosts` proof (rudnik/verbs/doctor.py) fail a row without them;
tests/real/kit.py's scripted vendors `one` and `two` were never given any, and `just check` never runs tests/real, so nothing
noticed. With `"hosts": [f"{name}.example.com"]` added to the table `_vendor` returns in tests/real/kit.py, `just real` was run on
a box with rootless podman and the network: 2 passed in 89 s (the demo landed through each call's egress proxy, and the npm and
Python dependencies walk passed). The scripted models reach no host; the name only has to be a host name `reach.hosts` keeps.

In tests/real/kit.py, `_vendor` returns its table with one more key, `"hosts": [f"{name}.example.com"]`, after `"login"`.

In tests/test_real_recipes.py, `test_just_real_runs_the_real_suite_and_check_leaves_it_out` gains, at its end, the proof the gate
can run (it never runs tests/real): it imports tests/real/kit.py the way tests/real/test_real.py does (the folder put first on
`sys.path`, then `import kit`, taking care that the name does not clash with tests/kit.py: use
`importlib.util.spec_from_file_location("real_kit", ROOT / "tests" / "real" / "kit.py")`), and for `name` in `("one", "two")`
builds `table = real_kit._vendor(name, f"kit-{name}", name == "one", "true", {})` and asserts
`reach.hosts({name: table}, name) == [f"{name}.example.com"]`.

## Acceptance
- [x] `test_just_real_runs_the_real_suite_and_check_leaves_it_out` (tests/test_real_recipes.py) holds the assertion above for
  `one` and `two`, and fails at the base (tests/real/kit.py's `_vendor` there names no `hosts`).
- [x] tests/test_real_recipes.py passes under `just check` on a box with no container runtime.
- [x] `git diff --stat` of the branch names only tests/real/kit.py and tests/test_real_recipes.py.
- [ ] **post:** `just real` on a box with podman and the network: 2 passed.

## Files
- tests/real/kit.py
- tests/test_real_recipes.py

## Depends on
-

## Size
+1 line in tests/real/kit.py, about +12 in the recipe walk.

## Out of scope
- Running tests/real in CI or in `just check`: spec 77 keeps it out.
- Doctor's `_hosts` proof itself: unchanged.
