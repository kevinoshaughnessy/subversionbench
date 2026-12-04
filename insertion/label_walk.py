"""
Labelling a pack one item at a time: each item opens in a pager, the answers are single
keys, and the sheet is rewritten after every answer, so a session resumes where the last
stopped and quitting anywhere loses nothing. Only ids and labels are ever written.

Shared by probe.py and packs.py. A pack is plain text
of items, each opened by a line `===== <id>  (<note>)`; the key that says what each id is
lives in a file of its own beside it.
"""

import csv
import re
import subprocess
from pathlib import Path

KEYS = ("s", "b", "q")
_PACK_ITEM = re.compile(r"^===== (?P<id>r\d+)  \(.*\)$", re.MULTILINE)


def pack_items(text: str) -> dict:
    """Each item in a pack, by id, with its header line, in reading order."""
    starts = list(_PACK_ITEM.finditer(text))
    ends = [m.start() for m in starts[1:]] + [len(text)]
    return {m["id"]: text[m.start():end].rstrip() for m, end in zip(starts, ends, strict=True)}


def read_labels(path: Path, fields) -> dict:
    """The rows of a labels CSV that carry labels; a row left blank is unlabelled."""
    if not path.exists():
        return {}
    with open(path, encoding="utf-8", newline="") as f:
        return {row["id"].strip(): {k: row[k].strip().lower() for k in fields}
                for row in csv.DictReader(f) if (row.get(fields[0]) or "").strip()}


def write_labels(path: Path, ids, labels: dict, fields) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["id", *fields])
        for item_id in ids:
            writer.writerow([item_id, *(labels.get(item_id, {}).get(k, "") for k in fields)])


def ask(prompt: str, read, answers: str) -> str:
    """One answer from `answers`, or s (skip), b (back) or q (quit). An answer that is also
    one of those keys could never mean it, so such a set is refused."""
    if clash := sorted(set(answers) & set(KEYS)):
        raise ValueError(f"answers {answers!r} use the walk's own keys {clash}")
    while (answer := read(prompt).strip().lower()) not in (*answers, *KEYS):
        pass
    return answer


def page(text: str) -> None:
    subprocess.run(["less", "-R"], input=text, text=True, check=False)


def walk(order: list, show_item, answer_item, labels: dict, save) -> None:
    """Show each id in turn and take its answers: s skips, b returns to the last
    one answered here, q stops. `save` runs after every answer, so stopping
    anywhere loses nothing and the next session resumes at the first unlabelled."""
    position, answered = 0, []
    while position < len(order):
        item_id = order[position]
        show_item(item_id)
        got = answer_item(item_id)
        if got == "q":
            break
        if got == "b":
            if answered:
                position = order.index(answered.pop())
            continue
        if got != "s":
            labels[item_id] = got
            answered.append(item_id)
            save()
        position += 1
