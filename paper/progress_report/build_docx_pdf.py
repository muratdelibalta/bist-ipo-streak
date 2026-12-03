"""Word and PDF versions of the progress report, made from main.tex (the single source of the text).

LaTeX is not installed on the author's computer and neither is Word, so this script reads main.tex and writes
  main.docx  a Word file in the IEEE A4 conference layout (two columns, 10 pt Times New Roman, IEEE margins), with the
             equation as a Word equation, the figure, both tables and the numbered references;
  main.pdf   the same content printed by headless Chrome from an HTML page with the same page geometry.
The two files are separate renderings of the same text: line and page breaks differ a little between them and from the
LaTeX output (Overleaf). Citations are numbered as LaTeX numbers them (order of the \\bibitem list, which is the order
of first citation), sections I, II, ..., tables I, II, figures 1, 2, equations (1).

Only the LaTeX commands used in main.tex are understood; any other command stops the script with an error, so a
change to main.tex that this converter cannot render is never dropped silently.

    uv run --no-project --with python-docx==1.2.0 python paper/progress_report/build_docx_pdf.py
"""

from __future__ import annotations

import html
import io
import re
import shutil
import subprocess
import tempfile
import zipfile
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn
from docx.shared import Mm, Pt

HERE = Path(__file__).resolve().parent
TEX = HERE / "main.tex"
FIG = HERE / "fig_pipeline.png"
OUT_DOCX = HERE / "main.docx"
OUT_PDF = HERE / "main.pdf"
CHROME = [Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
          Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")]

# IEEE A4 conference page: text block 181.4 mm x 235 mm, two columns 4.2 mm apart
MARGIN = dict(top=19.0, bottom=43.0, left=14.3, right=14.3)
GAP_MM = 4.2
COL_MM = (210 - MARGIN["left"] - MARGIN["right"] - GAP_MM) / 2
FONT = "Times New Roman"
FIXED_TIME = (2026, 12, 3, 0, 0, 0)

M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


# ---------------------------------------------------------------------------------------------------------------------
# inline text: LaTeX -> runs
# ---------------------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Run:
    text: str
    it: bool = False
    bf: bool = False
    sup: bool = False
    sub: bool = False
    url: str | None = None


ACCENTS = {'"': {"o": "ö", "u": "ü", "O": "Ö", "U": "Ü", "a": "ä", "i": "ï"},
           "'": {"a": "á", "e": "é", "o": "ó", "i": "í", "u": "ú"},
           ".": {"I": "İ"},
           "c": {"s": "ş", "S": "Ş", "c": "ç", "C": "Ç"},
           "u": {"g": "ğ", "G": "Ğ"}}
IGNORED = {"small", "footnotesize", "large", "centering", "noindent", "relax"}


class Ctx:
    """Numbers of labels and citations, filled before the text is converted."""

    def __init__(self) -> None:
        self.labels: dict[str, str] = {}
        self.cites: dict[str, int] = {}

    def cite(self, keys: str) -> str:
        nums = sorted({self.cites[k.strip()] for k in keys.split(",")})
        parts, i = [], 0
        while i < len(nums):
            j = i
            while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
                j += 1
            if j - i >= 2:
                parts.append(f"[{nums[i]}]–[{nums[j]}]")
            else:
                parts.extend(f"[{n}]" for n in nums[i:j + 1])
            i = j + 1
        return ", ".join(parts)


def read_group(s: str, i: int) -> tuple[str, int]:
    """Content of the {...} group starting at s[i] (after spaces) and the index after it."""
    while s[i] in " \n":
        i += 1
    if s[i] != "{":
        return s[i], i + 1
    depth, j = 0, i
    while True:
        if s[j] == "\\":
            j += 2
            continue
        if s[j] == "{":
            depth += 1
        elif s[j] == "}":
            depth -= 1
            if depth == 0:
                return s[i + 1:j], j + 1
        j += 1


def inline(s: str, ctx: Ctx, fmt: Run = Run("")) -> list[Run]:
    out: list[Run] = []
    buf: list[str] = []

    def flush() -> None:
        if buf:
            out.append(replace(fmt, text="".join(buf)))
            buf.clear()

    i = 0
    while i < len(s):
        c = s[i]
        if c == "\\":
            m = re.match(r"\\([A-Za-z]+)", s[i:])
            if m:
                name, i = m.group(1), i + m.end()
                j = i
                while j < len(s) and s[j] in " \n":  # TeX skips spaces after a control word
                    j += 1
                if name in ("emph", "textbf"):
                    arg, i = read_group(s, i)
                    flush()
                    out += inline(arg, ctx, replace(fmt, it=not fmt.it) if name == "emph" else replace(fmt, bf=True))
                elif name == "url":
                    arg, i = read_group(s, i)
                    flush()
                    out.append(replace(fmt, text=arg, url=arg))
                elif name == "cite":
                    arg, i = read_group(s, i)
                    buf.append(ctx.cite(arg))
                elif name == "ref":
                    arg, i = read_group(s, i)
                    buf.append(ctx.labels[arg])
                elif name == "label":
                    _, i = read_group(s, i)
                elif name == "i":
                    buf.append("ı")
                    i = j
                elif name in ("c", "u"):
                    arg, i = read_group(s, i)
                    buf.append(ACCENTS[name][arg])
                elif name in IGNORED:
                    i = j
                else:
                    raise SystemExit(f"main.tex: command \\{name} is not supported by this converter")
                continue
            nxt = s[i + 1]
            if nxt in "%&_#$":
                buf.append(nxt)
                i += 2
            elif nxt in " \n":                           # control space, also at the end of a line
                buf.append(" ")
                i += 2
            elif nxt == "\\":
                flush()
                out.append(replace(fmt, text="\n"))
                i += 2
                m = re.match(r"\[[^\]]*\]", s[i:])
                if m:
                    i += m.end()
            elif nxt in ACCENTS:
                arg, i = read_group(s, i + 2)
                buf.append(ACCENTS[nxt][arg])
            else:
                raise SystemExit(f"main.tex: control symbol \\{nxt} is not supported by this converter")
            continue
        if c == "$":
            j = s.index("$", i + 1)
            flush()
            out += math_runs(math_parse(s[i + 1:j]), fmt)
            i = j + 1
        elif c in "{}":
            i += 1
        elif c == "%":
            i = s.find("\n", i) if "\n" in s[i:] else len(s)
        elif c == "~":
            buf.append("\u00a0")
            i += 1
        elif s.startswith("---", i):
            buf.append("—")
            i += 3
        elif s.startswith("--", i):
            buf.append("–")
            i += 2
        elif s.startswith("``", i):
            buf.append("“")
            i += 2
        elif s.startswith("''", i):
            buf.append("”")
            i += 2
        elif c == "`":
            buf.append("‘")
            i += 1
        elif c == "'":
            buf.append("’")
            i += 1
        else:
            buf.append(c)
            i += 1
    flush()
    return out


def tidy(runs: list[Run]) -> list[Run]:
    """Line ends to spaces, runs of spaces to one, no space at the start or end of the paragraph."""
    out = []
    for r in runs:
        t = r.text if r.text == "\n" else re.sub(r"[ \n]+", " ", r.text)
        if out and t.startswith(" ") and (out[-1].text.endswith(" ") or out[-1].text == "\n"):
            t = t[1:]
        if t:
            out.append(replace(r, text=t))
    while out and out[0].text.startswith(" "):
        out[0] = replace(out[0], text=out[0].text[1:])
        if not out[0].text:
            out.pop(0)
    while out and out[-1].text.endswith(" "):
        out[-1] = replace(out[-1], text=out[-1].text[:-1])
        if not out[-1].text:
            out.pop()
    return out


def text_of(runs: list[Run]) -> str:
    return "".join(r.text for r in runs)


# ---------------------------------------------------------------------------------------------------------------------
# math: a small parser for the formulas in main.tex, rendered as runs (inline), OMML (Word) and MathML (Chrome)
# ---------------------------------------------------------------------------------------------------------------------
def math_tokens(s: str) -> list[str]:
    return re.findall(r"\\[A-Za-z]+|\d+(?:\.\d+)?|\.\d+|[A-Za-z]|[{}^_()+\-=</]|\S", s)


def math_parse(s: str) -> list:
    toks = math_tokens(s)
    pos = 0

    def atom():
        nonlocal pos
        t = toks[pos]
        pos += 1
        if t == "{":
            return ("group", seq("}"))
        if t == "(":
            return ("paren", seq(")"))
        if t == "\\mathrm":
            assert toks[pos] == "{"
            pos += 1
            words = []
            while toks[pos] != "}":
                words.append(toks[pos])
                pos += 1
            pos += 1
            return ("rm", "".join(words))
        if t == "\\log":
            return ("rm", "log")
        if t == "\\frac":
            return ("frac", atom(), atom())
        if t == "\\sum":
            lo = hi = None
            while pos < len(toks) and toks[pos] in "^_":
                op = toks[pos]
                pos += 1
                if op == "_":
                    lo = atom()
                else:
                    hi = atom()
            return ("sum", lo, hi, seq(None))
        if re.fullmatch(r"[A-Za-z]", t):
            return ("mi", t)
        if re.fullmatch(r"\d+(?:\.\d+)?|\.\d+", t):
            return ("mn", t)
        if t in "+-=</":
            return ("mo", "−" if t == "-" else t)
        raise SystemExit(f"main.tex: math token {t!r} is not supported by this converter")

    def seq(end):
        nonlocal pos
        nodes = []
        while pos < len(toks) and toks[pos] != end:
            a = atom()
            while pos < len(toks) and toks[pos] in "^_":
                op = toks[pos]
                pos += 1
                a = ("sup" if op == "^" else "sub", a, atom())
            nodes.append(a)
        if end is not None:
            pos += 1
        return nodes

    return seq(None)


def _spaced(nodes, k) -> bool:
    op = nodes[k][1]
    if op in "=<":
        return 0 < k < len(nodes) - 1
    if op in "+−":
        return k > 0 and nodes[k - 1][0] != "mo" and k < len(nodes) - 1
    return False


def math_runs(nodes, fmt: Run, sup=False, sub=False) -> list[Run]:
    out = []
    for k, n in enumerate(nodes):
        kind = n[0]
        if kind == "mi":
            out.append(replace(fmt, text=n[1], it=True, sup=sup, sub=sub))
        elif kind in ("mn", "rm"):
            out.append(replace(fmt, text=n[1], it=False, sup=sup, sub=sub))
        elif kind == "mo":
            t = f" {n[1]} " if _spaced(nodes, k) else n[1]
            out.append(replace(fmt, text=t, it=False, sup=sup, sub=sub))
        elif kind == "group":
            out += math_runs(n[1], fmt, sup, sub)
        elif kind == "paren":
            out += [replace(fmt, text="(", it=False, sup=sup, sub=sub)] + math_runs(n[1], fmt, sup, sub) + \
                   [replace(fmt, text=")", it=False, sup=sup, sub=sub)]
        elif kind in ("sup", "sub"):
            out += math_runs([n[1]], fmt, sup, sub)
            out += math_runs([n[2]], fmt, sup=kind == "sup", sub=kind == "sub")
        else:
            raise SystemExit(f"main.tex: {kind} is only supported in a displayed equation")
    return out


def _x(t: str) -> str:
    return html.escape(t, quote=False)


def omml(nodes) -> str:
    def r(t, plain):
        sty = '<m:rPr><m:sty m:val="p"/></m:rPr>' if plain else ""
        return (f'<m:r>{sty}<w:rPr><w:rFonts w:ascii="Cambria Math" w:hAnsi="Cambria Math"/><w:sz w:val="20"/></w:rPr>'
                f"<m:t>{_x(t)}</m:t></m:r>")

    def one(n):
        kind = n[0]
        if kind == "mi":
            return r(n[1], False)
        if kind in ("mn", "rm", "mo"):
            return r(n[1], True)
        if kind == "group":
            return omml(n[1])
        if kind == "paren":
            return f'<m:d><m:dPr><m:begChr m:val="("/><m:endChr m:val=")"/></m:dPr><m:e>{omml(n[1])}</m:e></m:d>'
        if kind == "sup":
            return f"<m:sSup><m:e>{one(n[1])}</m:e><m:sup>{one(n[2])}</m:sup></m:sSup>"
        if kind == "sub":
            return f"<m:sSub><m:e>{one(n[1])}</m:e><m:sub>{one(n[2])}</m:sub></m:sSub>"
        if kind == "frac":
            return f"<m:f><m:num>{one(n[1])}</m:num><m:den>{one(n[2])}</m:den></m:f>"
        if kind == "sum":
            return ('<m:nary><m:naryPr><m:chr m:val="∑"/><m:limLoc m:val="undOvr"/></m:naryPr>'
                    f"<m:sub>{one(n[1])}</m:sub><m:sup>{one(n[2])}</m:sup><m:e>{omml(n[3])}</m:e></m:nary>")
        raise SystemExit(kind)

    return "".join(one(n) for n in nodes)


def mathml(nodes) -> str:
    def one(n):
        kind = n[0]
        if kind == "mi":
            return f"<mi>{_x(n[1])}</mi>"
        if kind == "mn":
            return f"<mn>{_x(n[1])}</mn>"
        if kind == "rm":
            return f'<mi mathvariant="normal">{_x(n[1])}</mi>'
        if kind == "mo":
            return f"<mo>{_x(n[1])}</mo>"
        if kind == "group":
            return f"<mrow>{mathml(n[1])}</mrow>"
        if kind == "paren":
            return f"<mrow><mo>(</mo>{mathml(n[1])}<mo>)</mo></mrow>"
        if kind in ("sup", "sub"):
            tag = "msup" if kind == "sup" else "msub"
            return f"<{tag}><mrow>{one(n[1])}</mrow><mrow>{one(n[2])}</mrow></{tag}>"
        if kind == "frac":
            return f"<mfrac><mrow>{one(n[1])}</mrow><mrow>{one(n[2])}</mrow></mfrac>"
        if kind == "sum":
            return (f"<munderover><mo>∑</mo><mrow>{one(n[1])}</mrow><mrow>{one(n[2])}</mrow></munderover>"
                    f"{mathml(n[3])}")
        raise SystemExit(kind)

    return "".join(one(n) for n in nodes)


# ---------------------------------------------------------------------------------------------------------------------
# main.tex -> blocks
# ---------------------------------------------------------------------------------------------------------------------
def roman(n: int) -> str:
    return ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"][n - 1]


def parse_tabular(body: str, spec: str, ctx: Ctx):
    aligns = [c for c in re.sub(r"@\{\}", "", spec) if c in "lcr"]
    rows, pending = [], []
    for seg in re.split(r"\\\\", body):
        seg = seg.strip()
        while True:
            m = re.match(r"\\(toprule|midrule|bottomrule)\s*|\\cmidrule(\([a-z]*\))?\{(\d+)-(\d+)\}\s*", seg)
            if not m:
                break
            if m.group(1):
                pending.append(("heavy" if m.group(1) != "midrule" else "light", 1, len(aligns)))
            else:
                pending.append(("light", int(m.group(3)), int(m.group(4))))
            seg = seg[m.end():].strip()
        if not seg:
            if rows:
                rows[-1]["below"] += pending
                pending = []
            continue
        cells = []
        for raw in re.split(r"(?<!\\)&", seg):
            raw = raw.strip()
            m = re.match(r"\\multicolumn\{(\d+)\}\{([lcr])\}\{(.*)\}$", raw, re.S)
            if m:
                cells.append(dict(span=int(m.group(1)), align=m.group(2), runs=tidy(inline(m.group(3), ctx))))
            else:
                cells.append(dict(span=1, align=None, runs=tidy(inline(raw, ctx))))
        col = 0
        for cell in cells:
            cell["col"] = col
            cell["align"] = cell["align"] or aligns[col]
            col += cell["span"]
        assert col == len(aligns), f"row with {col} columns, expected {len(aligns)}: {seg[:60]}"
        rows.append(dict(cells=cells, above=pending, below=[]))
        pending = []
    return aligns, rows


def parse(tex: str):
    ctx = Ctx()
    head, rest = tex.split(r"\begin{document}", 1)
    body_all, bib = rest.split(r"\begin{thebibliography}{99}", 1)
    bib = bib.split(r"\end{thebibliography}", 1)[0]
    items = re.findall(r"\\bibitem\{([^}]+)\}\s*(.*?)(?=\\bibitem\{|\Z)", bib, re.S)
    ctx.cites = {k: n for n, (k, _) in enumerate(items, 1)}

    body = body_all.split(r"\end{IEEEkeywords}", 1)[1]
    pat = re.compile(r"\\section(\*?)\{([^}]*)\}(?:\\label\{([^}]*)\})?"
                     r"|\\begin\{(figure|table|equation)\}(?:\[[^\]]*\])?(.*?)\\end\{\4\}", re.S)
    # numbering pass (forward references, e.g. the outline of the paper in the introduction)
    n_sec = n_fig = n_tab = n_eq = 0
    for m in pat.finditer(body):
        if m.group(2) is not None and not m.group(1):
            n_sec += 1
            if m.group(3):
                ctx.labels[m.group(3)] = roman(n_sec)
        elif m.group(4):
            lab = re.search(r"\\label\{([^}]*)\}", m.group(5))
            if m.group(4) == "figure":
                n_fig += 1
                num = str(n_fig)
            elif m.group(4) == "table":
                n_tab += 1
                num = roman(n_tab)
            else:
                n_eq += 1
                num = str(n_eq)
            if lab:
                ctx.labels[lab.group(1)] = num

    doc = {}
    t = re.search(r"\\title\{(.*?)\}\s*\\author", head + rest, re.S).group(1)
    title, subtitle = re.split(r"\\\\", t, maxsplit=1)
    doc["title"] = tidy(inline(title, ctx))
    doc["subtitle"] = tidy(inline(subtitle, ctx))
    i = rest.index(r"\IEEEauthorblockN")
    doc["author"] = tidy(inline(read_group(rest, i + len(r"\IEEEauthorblockN"))[0], ctx))
    i = rest.index(r"\IEEEauthorblockA")
    aff = read_group(rest, i + len(r"\IEEEauthorblockA"))[0]
    doc["affiliation"] = [tidy(inline(line, ctx)) for line in re.split(r"\\\\(?:\[[^\]]*\])?", aff)]
    box = re.search(r"\\parbox\{\\dimexpr[^}]*\}\{(.*?)\}\}\s*\\vspace", rest, re.S).group(1)
    doc["box"] = tidy(inline(box, ctx))
    doc["abstract"] = tidy(inline(re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", rest, re.S).group(1), ctx))
    doc["keywords"] = tidy(inline(re.search(r"\\begin\{IEEEkeywords\}(.*?)\\end\{IEEEkeywords\}", rest, re.S).group(1),
                                  ctx))

    blocks = []
    n_sec, last = 0, 0
    after_equation = False

    def text_blocks(chunk: str) -> None:
        nonlocal after_equation
        cont = after_equation and not re.match(r"[ \t]*\n[ \t]*\n", chunk)
        for k, par in enumerate(re.split(r"\n[ \t]*\n", chunk)):
            runs = tidy(inline(par, ctx))
            if runs:
                blocks.append(dict(kind="par", runs=runs, indent=not (cont and k == 0)))
        after_equation = False

    for m in pat.finditer(body):
        text_blocks(body[last:m.start()])
        last = m.end()
        if m.group(2) is not None:
            if m.group(1):
                blocks.append(dict(kind="heading", text=tidy(inline(m.group(2), ctx))))
            else:
                n_sec += 1
                blocks.append(dict(kind="heading", text=[Run(f"{roman(n_sec)}. ")] + tidy(inline(m.group(2), ctx))))
            continue
        env, content = m.group(4), m.group(5)
        if env == "equation":
            expr = re.sub(r"\\label\{[^}]*\}", "", content).strip()
            num = ctx.labels[re.search(r"\\label\{([^}]*)\}", content).group(1)]
            blocks.append(dict(kind="equation", nodes=math_parse(expr), num=num))
            after_equation = True
            continue
        cap_i = content.index(r"\caption")
        cap = tidy(inline(read_group(content, cap_i + len(r"\caption"))[0], ctx))
        num = ctx.labels[re.search(r"\\label\{([^}]*)\}", content).group(1)]
        if env == "figure":
            assert "fig_pipeline" in content, "only fig_pipeline is known to this converter"
            blocks.append(dict(kind="figure", num=num, caption=cap, image=FIG))
        else:
            tm = re.search(r"\\begin\{tabular\}\{(.*?)\}\n(.*?)\\end\{tabular\}", content, re.S)
            pad = re.search(r"\\setlength\{\\tabcolsep\}\{(\d+)pt\}", content)
            aligns, rows = parse_tabular(tm.group(2), tm.group(1), ctx)
            blocks.append(dict(kind="table", num=num, caption=cap, aligns=aligns, rows=rows,
                               pad_pt=int(pad.group(1)) if pad else 6))
    text_blocks(body[last:])
    doc["blocks"] = blocks
    doc["refs"] = [tidy(inline(txt, ctx)) for _, txt in items]
    return doc


# ---------------------------------------------------------------------------------------------------------------------
# Word
# ---------------------------------------------------------------------------------------------------------------------
def _insert_before(parent, el, successors: tuple[str, ...]) -> None:
    for child in parent:
        if child.tag in {qn(s) for s in successors}:
            child.addprevious(el)
            return
    parent.append(el)


def _fmt_run(run, r: Run, size: float, bold=False, sc=False) -> None:
    run.font.name = FONT
    run._r.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), FONT)
    run.font.size = Pt(size)
    run.font.italic = r.it or None
    run.font.bold = (r.bf or bold) or None
    if sc:
        run.font.small_caps = True
    if r.sup:
        run.font.superscript = True
    if r.sub:
        run.font.subscript = True


def add_runs(p, runs: list[Run], size: float, bold=False, sc=False) -> None:
    for r in runs:
        if r.text == "\n":
            p.add_run().add_break()
            continue
        run = p.add_run(r.text)
        _fmt_run(run, r, size, bold, sc)
        if r.url:
            rid = p.part.relate_to(r.url, RT.HYPERLINK, is_external=True)
            h = OxmlElement("w:hyperlink")
            h.set(qn("r:id"), rid)
            h.append(run._r)
            p._p.append(h)


def fmt_par(p, align=WD_ALIGN_PARAGRAPH.JUSTIFY, indent=False, line=12.0, before=0.0, after=0.0, keep=False):
    f = p.paragraph_format
    f.alignment = align
    f.first_line_indent = Pt(10) if indent else Pt(0)
    f.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    f.line_spacing = Pt(line)
    f.space_before = Pt(before)
    f.space_after = Pt(after)
    f.keep_with_next = keep
    f.widow_control = True


def set_cols(section, num: int) -> None:
    sp = section._sectPr
    cols = sp.find(qn("w:cols"))
    if cols is None:
        cols = OxmlElement("w:cols")
        _insert_before(sp, cols, ("w:formProt", "w:vAlign", "w:noEndnote", "w:titlePg", "w:textDirection", "w:bidi",
                                  "w:rtlGutter", "w:docGrid", "w:printerSettings", "w:sectPrChange"))
    cols.set(qn("w:num"), str(num))
    cols.set(qn("w:space"), str(round(GAP_MM / 25.4 * 1440)))


def table_props(table, widths_tw: list[int], pad_tw: int) -> None:
    tblPr = table._tbl.tblPr
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    _insert_before(tblPr, layout, ("w:tblCellMar", "w:tblLook", "w:tblCaption", "w:tblDescription"))
    mar = OxmlElement("w:tblCellMar")
    for side in ("left", "right"):
        e = OxmlElement(f"w:{side}")
        e.set(qn("w:w"), str(pad_tw))
        e.set(qn("w:type"), "dxa")
        mar.append(e)
    _insert_before(tblPr, mar, ("w:tblLook", "w:tblCaption", "w:tblDescription"))
    table.autofit = False
    grid = table._tbl.tblGrid
    for gc, w in zip(grid.findall(qn("w:gridCol")), widths_tw):
        gc.set(qn("w:w"), str(w))


def cell_border(cell, edge: str, kind: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    b = tcPr.find(qn("w:tcBorders"))
    if b is None:
        b = OxmlElement("w:tcBorders")
        _insert_before(tcPr, b, ("w:shd", "w:noWrap", "w:tcMar", "w:textDirection", "w:tcFitText", "w:vAlign",
                                 "w:hideMark"))
    e = b.find(qn(f"w:{edge}"))
    if e is None:
        e = OxmlElement(f"w:{edge}")
        if edge == "top":
            b.insert(0, e)
        else:
            b.append(e)
    e.set(qn("w:val"), "single")
    e.set(qn("w:sz"), "6" if kind == "heavy" else "4")
    e.set(qn("w:space"), "0")
    e.set(qn("w:color"), "000000")


ALIGN = {"l": WD_ALIGN_PARAGRAPH.LEFT, "c": WD_ALIGN_PARAGRAPH.CENTER, "r": WD_ALIGN_PARAGRAPH.RIGHT}


def build_docx(doc: dict) -> None:
    d = Document()
    st = d.styles["Normal"]
    st.font.name = FONT
    st.font.size = Pt(10)
    st.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), FONT)
    cp = d.core_properties
    cp.title = text_of(doc["title"])
    cp.author = text_of(doc["author"])
    cp.last_modified_by = text_of(doc["author"])
    cp.created = cp.modified = datetime(*FIXED_TIME)
    cp.revision = 1
    settings = d.settings.element
    zoom = settings.find(qn("w:zoom"))
    if zoom is not None and zoom.get(qn("w:percent")) is None:
        zoom.set(qn("w:percent"), "100")  # python-docx's template omits this required attribute
    hy = OxmlElement("w:autoHyphenation")
    tab = settings.find(qn("w:defaultTabStop"))
    if tab is not None:
        tab.addnext(hy)
    else:
        settings.insert(0, hy)

    sec = d.sections[0]
    sec.page_width, sec.page_height = Mm(210), Mm(297)
    sec.top_margin, sec.bottom_margin = Mm(MARGIN["top"]), Mm(MARGIN["bottom"])
    sec.left_margin, sec.right_margin = Mm(MARGIN["left"]), Mm(MARGIN["right"])
    sec.header_distance = sec.footer_distance = Mm(10)
    set_cols(sec, 1)

    p = d.paragraphs[0] if d.paragraphs else d.add_paragraph()
    add_runs(p, doc["title"], 24)
    fmt_par(p, WD_ALIGN_PARAGRAPH.CENTER, line=28, after=2)
    p = d.add_paragraph()
    add_runs(p, doc["subtitle"], 12)
    fmt_par(p, WD_ALIGN_PARAGRAPH.CENTER, line=14, after=10)
    p = d.add_paragraph()
    add_runs(p, doc["author"], 11)
    fmt_par(p, WD_ALIGN_PARAGRAPH.CENTER, line=13, after=1)
    for k, line in enumerate(doc["affiliation"]):
        p = d.add_paragraph()
        add_runs(p, line, 10)
        fmt_par(p, WD_ALIGN_PARAGRAPH.CENTER, line=12, before=4 if k else 0, after=12 if k == len(doc["affiliation"]) - 1 else 0)

    sec2 = d.add_section(WD_SECTION.CONTINUOUS)
    set_cols(sec2, 2)

    p = d.add_paragraph()
    add_runs(p, doc["box"], 9)
    fmt_par(p, line=10.5, after=8)
    pPr = p._p.get_or_add_pPr()
    bdr = OxmlElement("w:pBdr")
    for edge in ("top", "left", "bottom", "right"):
        e = OxmlElement(f"w:{edge}")
        e.set(qn("w:val"), "single")
        e.set(qn("w:sz"), "4")
        e.set(qn("w:space"), "3")
        e.set(qn("w:color"), "000000")
        bdr.append(e)
    _insert_before(pPr, bdr, ("w:shd", "w:tabs", "w:suppressAutoHyphens", "w:kinsoku", "w:wordWrap",
                              "w:overflowPunct", "w:topLinePunct", "w:autoSpaceDE", "w:autoSpaceDN", "w:bidi",
                              "w:adjustRightInd", "w:snapToGrid", "w:spacing", "w:ind", "w:contextualSpacing",
                              "w:mirrorIndents", "w:suppressOverlap", "w:jc", "w:textDirection", "w:textAlignment",
                              "w:textboxTightWrap", "w:outlineLvl", "w:divId", "w:cnfStyle", "w:rPr", "w:sectPr",
                              "w:pPrChange"))

    for label, runs, after in (("Abstract", doc["abstract"], 6), ("Index Terms", doc["keywords"], 8)):
        p = d.add_paragraph()
        add_runs(p, [Run(label, it=True, bf=True), Run("—", bf=True)] + runs, 9, bold=True)
        fmt_par(p, indent=True, line=10.5, after=after)

    col_tw = round(COL_MM / 25.4 * 1440)
    for b in doc["blocks"]:
        if b["kind"] == "heading":
            p = d.add_paragraph()
            add_runs(p, b["text"], 10, sc=True)
            fmt_par(p, WD_ALIGN_PARAGRAPH.CENTER, before=8, after=4, keep=True)
        elif b["kind"] == "par":
            p = d.add_paragraph()
            add_runs(p, b["runs"], 10)
            fmt_par(p, indent=b["indent"])
        elif b["kind"] == "equation":
            t = d.add_table(rows=1, cols=2)
            widths = [col_tw - 600, 600]
            table_props(t, widths, 0)
            c0, c1 = t.rows[0].cells
            for c, w in zip((c0, c1), widths):
                c.width = Pt(w / 20)
                c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            p0 = c0.paragraphs[0]
            fmt_par(p0, WD_ALIGN_PARAGRAPH.CENTER, line=12, before=4, after=4)
            p0.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
            p0._p.append(parse_xml(f'<m:oMathPara xmlns:m="{M_NS}" xmlns:w="{W_NS}"><m:oMath>{omml(b["nodes"])}'
                                   f"</m:oMath></m:oMathPara>"))
            p1 = c1.paragraphs[0]
            add_runs(p1, [Run(f"({b['num']})")], 10)
            fmt_par(p1, WD_ALIGN_PARAGRAPH.RIGHT)
        elif b["kind"] == "figure":
            p = d.add_paragraph()
            p.add_run().add_picture(str(b["image"]), width=Mm(COL_MM))
            fmt_par(p, WD_ALIGN_PARAGRAPH.CENTER, before=6, after=2, keep=True)
            p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
            p = d.add_paragraph()
            add_runs(p, [Run(f"Fig. {b['num']}. ")] + b["caption"], 8)
            fmt_par(p, line=9.5, after=8)
        elif b["kind"] == "table":
            p = d.add_paragraph()
            add_runs(p, [Run(f"TABLE {b['num']}")], 8)
            fmt_par(p, WD_ALIGN_PARAGRAPH.CENTER, line=9.5, before=6, keep=True)
            p = d.add_paragraph()
            add_runs(p, b["caption"], 8, sc=True)
            fmt_par(p, WD_ALIGN_PARAGRAPH.CENTER, line=9.5, after=3, keep=True)
            ncol, rows = len(b["aligns"]), b["rows"]
            first = round(col_tw * (0.42 if ncol == 5 and b["aligns"][1] == "c" else 0.0))
            if b["aligns"] == ["l", "c", "c", "c", "c"]:
                widths = [first] + [(col_tw - first) // 4] * 4
            else:
                widths = [330, 1960, 520, 1130]
                widths.append(col_tw - sum(widths))
            widths[-1] += col_tw - sum(widths)
            t = d.add_table(rows=len(rows), cols=ncol)
            t.alignment = WD_TABLE_ALIGNMENT.CENTER
            table_props(t, widths, round(b["pad_pt"] * 20 * 0.5))
            for ri, row in enumerate(rows):
                for cell in row["cells"]:
                    c = t.cell(ri, cell["col"])
                    if cell["span"] > 1:
                        c = c.merge(t.cell(ri, cell["col"] + cell["span"] - 1))
                    c.width = Pt(sum(widths[cell["col"]:cell["col"] + cell["span"]]) / 20)
                    p = c.paragraphs[0]
                    add_runs(p, cell["runs"], 8)
                    fmt_par(p, ALIGN[cell["align"]], line=9.5, before=0.5, after=0.5)
                for kind, a, z in row["above"]:
                    for ci in range(a - 1, z):
                        cell_border(t.cell(ri, ci), "top", kind)
                for kind, a, z in row["below"]:
                    for ci in range(a - 1, z):
                        cell_border(t.cell(ri, ci), "bottom", kind)
            p = d.add_paragraph()
            fmt_par(p, line=6)
    for heading, runs_list in (("References", doc["refs"]),):
        p = d.add_paragraph()
        add_runs(p, [Run(heading)], 10, sc=True)
        fmt_par(p, WD_ALIGN_PARAGRAPH.CENTER, before=8, after=4, keep=True)
        for n, runs in enumerate(runs_list, 1):
            p = d.add_paragraph()
            add_runs(p, [Run(f"[{n}]\t")] + runs, 8)
            fmt_par(p, line=9.5, after=1)
            f = p.paragraph_format
            f.left_indent = Mm(6.5)
            f.first_line_indent = Mm(-6.5)
            f.tab_stops.add_tab_stop(Mm(6.5))

    buf = io.BytesIO()
    d.save(buf)
    # fixed time stamps inside the ZIP, so that the same main.tex gives the same file
    src = zipfile.ZipFile(io.BytesIO(buf.getvalue()))
    with zipfile.ZipFile(OUT_DOCX, "w", zipfile.ZIP_DEFLATED) as z:
        for info in src.infolist():
            zi = zipfile.ZipInfo(info.filename, date_time=FIXED_TIME)
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, src.read(info.filename))


# ---------------------------------------------------------------------------------------------------------------------
# HTML -> PDF (headless Chrome)
# ---------------------------------------------------------------------------------------------------------------------
def h(runs: list[Run]) -> str:
    out = []
    for r in runs:
        if r.text == "\n":
            out.append("<br>")
            continue
        t = _x(r.text)
        if r.sup:
            t = f"<sup>{t}</sup>"
        if r.sub:
            t = f"<sub>{t}</sub>"
        if r.it:
            t = f"<i>{t}</i>"
        if r.bf:
            t = f"<b>{t}</b>"
        if r.url:
            t = f'<a href="{html.escape(r.url)}">{t}</a>'
        out.append(t)
    return "".join(out)


CSS = f"""
@page {{ size: A4; margin: {MARGIN['top']}mm {MARGIN['right']}mm {MARGIN['bottom']}mm {MARGIN['left']}mm; }}
html {{ -webkit-print-color-adjust: exact; }}
body {{ margin: 0; font-family: "{FONT}", Times, serif; font-size: 10pt; line-height: 12pt; color: #000; }}
a {{ color: inherit; text-decoration: none; }}
sup, sub {{ line-height: 0; font-size: 70%; }}
.head {{ text-align: center; margin-bottom: 12pt; }}
.title {{ font-size: 24pt; line-height: 28pt; margin: 0 0 2pt; }}
.subtitle {{ font-size: 12pt; line-height: 14pt; margin: 0 0 10pt; }}
.author {{ font-size: 11pt; line-height: 13pt; margin: 0 0 1pt; }}
.aff {{ font-size: 10pt; line-height: 12pt; margin: 0; }}
.aff + .aff {{ margin-top: 4pt; }}
.cols {{ column-count: 2; column-gap: {GAP_MM}mm; column-fill: auto; text-align: justify; hyphens: auto; }}
p {{ margin: 0; text-indent: 10pt; orphans: 2; widows: 2; }}
p.cont {{ text-indent: 0; }}
.box {{ border: 0.5pt solid #000; padding: 2.5pt 3pt; font-size: 9pt; line-height: 10.5pt; text-indent: 0;
        margin-bottom: 8pt; }}
.abs {{ font-size: 9pt; line-height: 10.5pt; font-weight: bold; margin-bottom: 6pt; }}
.kw {{ margin-bottom: 8pt; }}
h2 {{ font-size: 10pt; line-height: 12pt; font-weight: normal; font-variant: small-caps; text-align: center;
      margin: 8pt 0 4pt; break-after: avoid; }}
.eq {{ display: flex; align-items: center; margin: 4pt 0; }}
.eq math {{ flex: 1; font-size: 10pt; }}
.eq .num {{ width: 8mm; text-align: right; }}
figure {{ margin: 6pt 0 8pt; break-inside: avoid; }}
figure img {{ width: 100%; display: block; }}
figcaption {{ font-size: 8pt; line-height: 9.5pt; text-align: justify; margin-top: 2pt; }}
.tbl {{ break-inside: avoid; margin: 6pt 0 8pt; }}
.tcap {{ font-size: 8pt; line-height: 9.5pt; text-align: center; }}
.tcap .sc {{ font-variant: small-caps; display: block; margin-bottom: 3pt; }}
table {{ width: 100%; border-collapse: collapse; font-size: 8pt; line-height: 9.5pt; }}
td {{ padding: 0.5pt var(--pad); white-space: nowrap; }}
td.l {{ text-align: left; }} td.c {{ text-align: center; }} td.r {{ text-align: right; }}
.refs p {{ font-size: 8pt; line-height: 9.5pt; padding-left: 6.5mm; text-indent: -6.5mm; text-align: justify;
           margin-bottom: 1pt; }}
.refs .lab {{ display: inline-block; width: 6.5mm; text-indent: 0; }}
"""


def build_html(doc: dict) -> str:
    parts = [f'<div class="head"><div class="title">{h(doc["title"])}</div>',
             f'<div class="subtitle">{h(doc["subtitle"])}</div>', f'<div class="author">{h(doc["author"])}</div>']
    parts += [f'<div class="aff">{h(line)}</div>' for line in doc["affiliation"]]
    parts.append('</div><div class="cols">')
    parts.append(f'<p class="box">{h(doc["box"])}</p>')
    parts.append(f'<p class="abs"><i>Abstract</i>—{h(doc["abstract"])}</p>')
    parts.append(f'<p class="abs kw"><i>Index Terms</i>—{h(doc["keywords"])}</p>')
    for b in doc["blocks"]:
        if b["kind"] == "heading":
            parts.append(f"<h2>{h(b['text'])}</h2>")
        elif b["kind"] == "par":
            parts.append(f'<p{"" if b["indent"] else " class=cont"}>{h(b["runs"])}</p>')
        elif b["kind"] == "equation":
            parts.append(f'<div class="eq"><math display="block">{mathml(b["nodes"])}</math>'
                         f'<span class="num">({b["num"]})</span></div>')
        elif b["kind"] == "figure":
            parts.append(f'<figure><img src="{b["image"].as_uri()}"><figcaption>Fig. {b["num"]}. '
                         f'{h(b["caption"])}</figcaption></figure>')
        elif b["kind"] == "table":
            rows = []
            for row in b["rows"]:
                tds = []
                for cell in row["cells"]:
                    a, z = cell["col"] + 1, cell["col"] + cell["span"]
                    style = []
                    for kind, x0, x1 in row["above"]:
                        if x0 <= a and z <= x1:
                            style.append(f"border-top:{0.8 if kind == 'heavy' else 0.5}pt solid #000")
                    for kind, x0, x1 in row["below"]:
                        if x0 <= a and z <= x1:
                            style.append(f"border-bottom:{0.8 if kind == 'heavy' else 0.5}pt solid #000")
                    span = f' colspan="{cell["span"]}"' if cell["span"] > 1 else ""
                    st = f' style="{";".join(style)}"' if style else ""
                    tds.append(f'<td class="{cell["align"]}"{span}{st}>{h(cell["runs"])}</td>')
                rows.append("<tr>" + "".join(tds) + "</tr>")
            parts.append(f'<div class="tbl" style="--pad:{b["pad_pt"] / 2}pt"><div class="tcap">TABLE {b["num"]}'
                         f'<span class="sc">{h(b["caption"])}</span></div><table>{"".join(rows)}</table></div>')
    parts.append('<h2>References</h2><div class="refs">')
    parts += [f'<p><span class="lab">[{n}]</span>{h(r)}</p>' for n, r in enumerate(doc["refs"], 1)]
    parts.append("</div></div>")
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{h(doc["title"])}</title>'
            f"<style>{CSS}</style></head><body>{''.join(parts)}</body></html>")


def build_pdf(doc: dict) -> None:
    chrome = next((c for c in CHROME if c.exists()), None)
    if chrome is None:
        raise SystemExit("neither Chrome nor Edge found; main.pdf not written")
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "main.html"
        page.write_text(build_html(doc), encoding="utf-8")
        out = Path(tmp) / "main.pdf"
        subprocess.run([str(chrome), "--headless=new", "--disable-gpu", f"--user-data-dir={Path(tmp) / 'profile'}",
                        "--no-pdf-header-footer", f"--print-to-pdf={out}", page.as_uri()],
                       check=True, timeout=180, capture_output=True)
        shutil.copyfile(out, OUT_PDF)


def main() -> None:
    doc = parse(TEX.read_text(encoding="utf-8"))
    build_docx(doc)
    build_pdf(doc)
    n_par = sum(b["kind"] == "par" for b in doc["blocks"])
    print(f"written {OUT_DOCX.name} and {OUT_PDF.name}: {n_par} paragraphs, "
          f"{sum(b['kind'] == 'table' for b in doc['blocks'])} tables, {len(doc['refs'])} references")


if __name__ == "__main__":
    main()
