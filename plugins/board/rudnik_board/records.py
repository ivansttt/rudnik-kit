"""A feature's page (spec 282): its ledger records on this box, oldest first, as one table linked from its board row.

The ledger stays on the box that wrote it (`<state>/<project>/ledger.jsonl`), as a step log does (spec 165): a feature
built elsewhere has its page on that box's board. Each record shows its kind's contract fields first (rudnik.ledger).
"""

import json
from html import escape
from urllib.parse import unquote

from rudnik import feature, ledger, project

PREFIX = "/feature/"
COMMON = ("at", "box", "project", "spec", "kind", "v")  # feature.log's common fields
STYLE = "body{font-family:system-ui,sans-serif}td{border-top:1px solid #ccc;padding:.4em;overflow-wrap:anywhere}"
ELSEWHERE = "<p>No record of it on this box: a feature keeps its ledger on the box that builds it.</p>"


def page(path: str) -> bytes | None:
    """The page of `/feature/<project>/<spec>`, or None when the project is not one of this box's."""
    name, _, spec = unquote(path[len(PREFIX) :]).partition("/")
    if name not in project.projects() or not spec:
        return None
    rows = [_row(each) for each in feature.records(name) if each.get("spec") == spec]
    title = escape(f"{name}/{spec}")
    body = f"<table>{''.join(rows)}</table>" if rows else ELSEWHERE
    return (
        '<!doctype html><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{title}</title><style>{STYLE}</style>"
        f'<a href="/">the board</a><h1>{title}</h1>{body}'
    ).encode()


def _row(record: dict[str, object]) -> str:
    """One record as four cells: when, which box, its kind, then its fields, the kind's contract fields first."""
    kind = str(record.get("kind"))
    names = dict.fromkeys(
        [*ledger.KINDS.get(kind, ()), *(key for key in record if key not in COMMON)]
    )
    fields = "; ".join(f"{key} {_value(record[key])}" for key in names if key in record)
    cells = (record.get("at"), record.get("box"), kind, fields)
    return "<tr>" + "".join(f"<td>{escape(str(cell))}</td>" for cell in cells) + "</tr>"


def _value(value: object) -> str:
    """A string as it is, anything else as JSON."""
    return value if isinstance(value, str) else json.dumps(value)
