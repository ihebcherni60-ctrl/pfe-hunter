# Built-in ATS-friendly CV (one column, real text, no tables/images) rendered from the "cv" section of profile.json.
# PFE Hunter calls it with CV_LANG=fr|en and CV_TAILOR={out, name, target, keywords} for each offer.
# Manual run: python cv_builder.py  -> writes CV_<file_slug>.docx next to this file.
import os, json
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_TAB_ALIGNMENT, WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

HERE = os.path.dirname(os.path.abspath(__file__))
P = json.load(open(os.path.join(HERE, "profile.json"), encoding="utf8"))
CV = P["cv"]
LANG = os.environ.get("CV_LANG", "fr")
T = json.loads(os.environ.get("CV_TAILOR") or "{}")
OUT, NAME = (T["out"], T["name"]) if T else (HERE, f"CV_{P['file_slug']}" + ("_EN" if LANG == "en" else ""))
ACCENT = RGBColor(0x1F, 0x3A, 0x5F)


def tr(x):
    """A field is either plain text or {"fr": ..., "en": ...}."""
    return x.get(LANG) or x.get("fr") or x.get("en") or "" if isinstance(x, dict) else (x or "")


doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Cm(21), Cm(29.7)
sec.left_margin = sec.right_margin = Cm(1.5)
sec.top_margin = sec.bottom_margin = Cm(1.3)
st = doc.styles["Normal"]
st.font.name, st.font.size = "Calibri", Pt(10.5)
st.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
st.paragraph_format.space_after = st.paragraph_format.space_before = Pt(0)
doc.core_properties.author = P["name"]


def para(text="", bold=False, size=10.5, color=None, center=False, before=0, after=0, italic=False):
    p = doc.add_paragraph()
    p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(before), Pt(after)
    if center: p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if text:
        r = p.add_run(text); r.bold, r.italic, r.font.size = bold, italic, Pt(size)
        if color: r.font.color.rgb = color
    return p


def heading(text):
    p = para(text.upper(), bold=True, size=11.5, color=ACCENT, before=7, after=2)
    b = OxmlElement("w:bottom")
    for k, v in (("val", "single"), ("sz", "6"), ("space", "1"), ("color", "1F3A5F")): b.set(qn("w:" + k), v)
    bdr = OxmlElement("w:pBdr"); bdr.append(b); p._p.get_or_add_pPr().append(bdr)
    p.paragraph_format.keep_with_next = True


def bullet(text, label=None):
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.left_indent, p.paragraph_format.first_line_indent = Cm(0.5), Cm(-0.35)
    if label: p.add_run(label + " : ").bold = True
    p.add_run(text)


para(P["name"].upper(), bold=True, size=20, color=ACCENT, center=True)
para(tr(CV["headline"]), bold=True, size=11.5, center=True, before=1)
para(T.get("target") or tr(CV["target"]), center=True, before=1)
para(" | ".join(x for x in (P["city"], P["phone"], P["email"], P.get("linkedin")) if x), center=True, before=1)

heading(tr(CV["summary_title"]))
para(tr(CV["summary"]))
if T.get("keywords"):  # offer keywords the candidate really has (filtered by my_skills)
    bullet(", ".join(T["keywords"]) + ".", "Key skills for this role" if LANG == "en" else "Compétences clés pour ce poste")

for s in CV["sections"]:
    heading(tr(s["title"]))
    for e in s.get("entries", []):
        p = para(before=3)
        p.paragraph_format.tab_stops.add_tab_stop(Cm(18), WD_TAB_ALIGNMENT.RIGHT)
        p.paragraph_format.keep_with_next = True
        p.add_run(tr(e["title"])).bold = True
        p.add_run("\t" + tr(e.get("date", ""))).bold = True
        if e.get("sub"): para(tr(e["sub"]), italic=True)
        for b in e.get("bullets", []): bullet(tr(b))
    for b in s.get("bullets", []):
        bullet(tr(b["text"]) if isinstance(b, dict) and "text" in b else tr(b),
               tr(b.get("label")) if isinstance(b, dict) and b.get("label") else None)

os.makedirs(OUT, exist_ok=True)
path = os.path.join(OUT, NAME + ".docx")
doc.save(path)
print(path)
