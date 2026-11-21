## `rudnik.judges`: a judge before the model review

A plug-in judge reads a built branch before the model review and can send it back with findings of its own.
Its entry point resolves to a module or object with `judge(project_name: str, spec: str, tree: Path, base: str,
head: str) -> tuple[list[str], list[str]]`: the blocking lines and the notes.[^j1] `tree` is the review's scratch
clone with `head` checked out, and `base` is where main and the head part, fetched in it.[^j2] The judge may read
the tree and must not write it. `review.run` calls each judge once, sorted by package then entry point name, as
plug-in ticks are.[^j3] A review that returns early, as a clean review of this head already held does, runs no
judge.[^j4]

The judging has exactly one outcome, decided in this order: a judge that cannot judge, then a blocking line, then
notes only, then nothing; a failure outranks any blocking line, so a review never carries both verdicts. A judge
that fails to load, raises, or returns anything but two lists of strings ends the judging at once: no later judge
runs, what earlier judges said is dropped, and the review's line is `failed judge <package> <entry name>:
<error>`, folded to one line.[^j5] Such a review counts as any failed review: `no-review` after three.[^j6] When
every judge judged and one gave a blocking line, the review's line is `findings`, then the blocking lines in judge
order, then `not blocking:` and the notes when there are any.[^j7] In both cases no model is asked,[^j8] and the
ledger `review` record has a null seat, model and family.[^j9] Findings send the branch back to building.[^j10]
When no judge blocks, the notes go to the model at the end of its prompt, after the diff, under the heading
`Notes from the plug-in judges (not defects by themselves):`, one `- <note>` row each; with no notes the prompt is
unchanged.[^j11]

[^j1]: rudnik/review.py "said = _two_lists(entry.load().judge(f.project, f.spec, tree, base, head))"
[^j2]: rudnik/review.py "base = _base(f, clone, head, str(status["base"]))"
[^j3]: rudnik/review.py "for entry in cli.plugins(cli.PLUGIN_JUDGES):"
[^j4]: rudnik/review.py "return "clean", done"
[^j5]: rudnik/review.py "failed judge {who}: {_one_line(cli.fault(err))}"
[^j6]: rudnik/loop.py ""gated": {"failed": "no-review", "raised": "no-verdict"},"
[^j7]: rudnik/review.py "return (_listed(blocking, notes) if blocking else ""), len(blocking), notes"
[^j8]: rudnik/review.py "# A plug-in judge that refused the branch, or could not judge it, spends no model on it."
[^j9]: rudnik/review.py "# No seat answered: the seat's fields are null."
[^j10]: rudnik/loop.py "("gated", "findings"): "building","
[^j11]: rudnik/review.py "judged = "\n- ".join([f"\n\n{NOTES_HEAD}", *notes]) + "\n" if notes else """
