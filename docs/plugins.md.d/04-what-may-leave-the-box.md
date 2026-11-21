## What may leave the box

A wait or a stop record has a `code` and a `why`. The `code` is one of the core's fixed words (`WAITS` and
`STOPS` in `rudnik/stops.py`) and is always safe to send anywhere.[^c9][^c11] The `why` is free text for the box's own user and can hold a tool's words (a path, an
error, a line of output), so a plug-in that sends anything off the box (an alert, a board) decides for itself
what text may leave.

[^c9]: rudnik/stops.py "if code not in WAITS:"
[^c11]: rudnik/stops.py "if code not in STOPS:"
