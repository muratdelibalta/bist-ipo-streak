"""Reading tables from pages kept as words with coordinates.

A table row is a text line with a label on the left and numbers to the right. Numbers are assigned to columns by
their horizontal position, so a missing cell does not shift the following cells (the weakness of reading tables as
plain text). Column headers are the words printed above a column.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .common import fold, lines_of, tr_number

_BRACKETS = str.maketrans("{}[]", "()()")
_NUM_TOKEN = re.compile(r"^[%(\-]*\d[\d.,]*\)?%?$")


@dataclass
class Tok:
    x0: float
    x1: float
    raw: str
    value: float | None = None
    pct: bool = False
    conf: float = 1.0

    @property
    def xc(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def is_num(self) -> bool:
        return self.value is not None


@dataclass
class Row:
    y: float
    toks: list[Tok]
    label: str = ""                 # folded label text (words left of the first number)
    raw: str = ""                   # the line as printed
    nums: list[Tok] = field(default_factory=list)


def make_tok(x0: float, x1: float, s: str, conf: float = 1.0) -> Tok:
    """A token; ``value`` is set when the token is a number in Turkish format (with optional percent sign, sign,
    brackets for negatives, or a currency suffix glued to it)."""
    core = s.translate(_BRACKETS).strip(";:")
    if re.match(r"^[%(\-]*\d", core):
        core = re.sub(r"(?i)(,-)?-?\s*tl\W*$", "", core)        # "1.000.000,-TL", "21TL", "70,00-TL"
        core = re.sub(r",-$", "", core)                          # "1.000.000,-"
        core = re.sub(r"(?<=[\d)%])[.,;:]+$", "", core)          # punctuation after a number at the end of a clause
        if _NUM_TOKEN.match(core):
            v = tr_number(core.replace("%", ""))
            if v is not None:
                return Tok(x0, x1, s, v, "%" in core, conf)
    return Tok(x0, x1, s, None, False, conf)


_GLUED = re.compile(r"\(?-?\d{1,3}(?:\.\d{3})+\)?")


def unglue(token: str) -> list[tuple[int, int]]:
    """Spans of the numbers inside a token in which OCR dropped the space between two table cells
    ("138.792.643296.625.805" = 138.792.643 and 296.625.805). Only whole-token splits are accepted."""
    spans = [(m.start(), m.end()) for m in _GLUED.finditer(token)]
    if len(spans) >= 2 and spans[0][0] == 0 and spans[-1][1] == len(token) and all(a[1] == b[0] for a, b in zip(spans, spans[1:])):
        return spans
    return []


def split_word(w: list) -> list[Tok]:
    """Tokens of one word/box. An OCR box may hold several space-separated tokens; their x-range is interpolated by
    character position."""
    text = str(w[4]).translate(_BRACKETS)
    conf = float(w[5]) if len(w) > 5 else 1.0
    n = max(1, len(text))
    width = w[2] - w[0]
    out = []
    for m in re.finditer(r"\S+", text):
        parts = unglue(m.group(0)) or [(0, len(m.group(0)))]
        for a, b in parts:
            out.append(make_tok(w[0] + width * (m.start() + a) / n, w[0] + width * (m.start() + b) / n, m.group(0)[a:b], conf))
    return out


def make_row(y: float, toks: list[Tok]) -> Row:
    toks = sorted(toks, key=lambda t: t.x0)
    # a percent sign printed as its own token belongs to the nearer neighbouring number ("% 49,0" / "49,0 %")
    drop = set()
    for i, t in enumerate(toks):
        if t.raw.strip() != "%":
            continue
        prev = toks[i - 1] if i > 0 and toks[i - 1].is_num else None
        nxt = toks[i + 1] if i + 1 < len(toks) and toks[i + 1].is_num else None
        if prev is not None and (nxt is None or (t.x0 - prev.x1) <= (nxt.x0 - t.x1)) and not prev.pct:
            prev.pct = True
            drop.add(i)
        elif nxt is not None:
            nxt.pct = True
            drop.add(i)
    toks = [t for i, t in enumerate(toks) if i not in drop]
    first_num = next((k for k, t in enumerate(toks) if t.is_num), len(toks))
    label = fold(" ".join(t.raw for t in toks[:first_num]))
    nums = [t for t in toks[first_num:] if t.is_num]
    return Row(y, toks, label.strip(), " ".join(t.raw for t in toks), nums)


def page_rows(page: dict, source: str | None = None) -> list[Row]:
    rows = []
    for ln in lines_of(page, source):
        toks = [t for w in ln for t in split_word(w)]
        if toks:
            rows.append(make_row(sum((w[1] + w[3]) / 2 for w in ln) / len(ln), toks))
    return merge_orphans(rows)


def merge_orphans(rows: list[Row], max_dy: float = 11.0) -> list[Row]:
    """A table cell printed a little below or above its row (vertical centring inside a cell) forms a line of its
    own with nothing but one or two numbers. Such a line is put back into the neighbouring row that has a label
    and numbers on both sides of the gap; the merged row keeps the reading order by x."""
    out: list[Row] = []
    for r in rows:
        only_nums = bool(r.toks) and all(t.is_num for t in r.toks) and len(r.toks) <= 2
        prev = out[-1] if out else None
        if only_nums and prev is not None and prev.nums and prev.label and 0 < r.y - prev.y <= max_dy:
            xs = [t.x0 for t in r.toks]
            free = all(not (p.x0 <= x <= p.x1) for x in xs for p in prev.toks)
            if free and min(xs) > prev.toks[0].x1:
                out[-1] = make_row(prev.y, prev.toks + r.toks)
                continue
        out.append(r)
    return out


def text_rows(text: str) -> list[Row]:
    """Rows from plain text without coordinates (KAP page bodies): the token index stands in for the x position, so
    columns are only reliable when every row has the same number of cells."""
    rows = []
    for k, line in enumerate(text.splitlines()):
        parts = line.split()
        if parts:
            rows.append(make_row(float(k) * 12, [make_tok(float(j) * 40, float(j) * 40 + 30, s) for j, s in enumerate(parts)]))
    return rows


def assign_columns(rows: list[Row], anchor: Row) -> list[list[Tok | None]]:
    """Columns = the numbers of the anchor row (usually the total row). Every other row's numbers go to the nearest
    anchor (by right edge or centre, whichever is closer: table numbers are right-aligned or centred); two numbers
    of one row never share a column."""
    grid = []
    for r in rows:
        cells: list[Tok | None] = [None] * len(anchor.nums)
        pairs = sorted(((min(abs(t.x1 - a.x1), abs(t.xc - a.xc)), i, j) for i, t in enumerate(r.nums)
                        for j, a in enumerate(anchor.nums)), key=lambda p: p[0])
        used_t, used_c = set(), set()
        for _, i, j in pairs:
            if i not in used_t and j not in used_c:
                cells[j] = r.nums[i]
                used_t.add(i)
                used_c.add(j)
        # keep the left-to-right order: a crossing assignment means the positions were not informative
        got = [(j, c) for j, c in enumerate(cells) if c is not None]
        if any(got[k][1].x0 > got[k + 1][1].x0 for k in range(len(got) - 1)):
            cells = [None] * len(anchor.nums)
            for j, t in enumerate(r.nums[:len(anchor.nums)]):
                cells[j] = t
        grid.append(cells)
    return grid


def header_words(rows: list[Row], first_y: float, anchor: Row, max_lines: int = 7) -> list[str]:
    """Folded header text above each column: the non-numeric words in the lines directly above the first table row,
    assigned to the column whose horizontal band contains the word centre."""
    xs = [t.xc for t in anchor.nums]
    if not xs:
        return []
    bounds = [(xs[j] + xs[j + 1]) / 2 for j in range(len(xs) - 1)]
    half = (bounds[0] - xs[0]) if bounds else 40.0
    left_edge = xs[0] - half
    heads: list[list[str]] = [[] for _ in xs]
    above = [r for r in rows if r.y < first_y - 0.5]
    for r in above[-max_lines:]:
        for t in r.toks:
            if t.xc < left_edge or t.is_num:
                continue
            heads[sum(t.xc > b for b in bounds)].append(fold(t.raw))
    return [" ".join(h) for h in heads]
