"""Builds the 2026 blog posts from the "Blog Content Archive" folder (Word documents), then rebuilds the blog listing.
Run from the repo root (needs python-docx, openpyxl and Pillow):

    python3 tools/build-blog-archive.py && python3 tools/build-pages.py && python3 tools/seo.py && npm run build

What it does
- Reads "_STATUS - All published blogs, documents, images and links.xlsx" for each post's slug, date and title.
- For every published post with a document, writes blog/<slug>/index.html (same template as the moved posts).
  Documents flagged NOT PUBLISHED, CANCELLED, UNCONFIRMED or ZAZZY DRAFT are skipped; where a PUBLISHED TEXT version
  exists it is used.
- Cover: the banner inside the document when there is one (or a file in COVERS below); otherwise a branded
  title cover is rendered (assets/images/blog/<slug>/cover.webp, marked in GENERATED_COVERS.txt) until the real
  banner is supplied.
- Rebuilds blog/index.html: latest post on top, then every post newest first. Refreshes "More from the blog" on every post.
"""
import os, re, sys, json, html, glob, datetime, subprocess, collections
import docx, openpyxl
from docx.text.paragraph import Paragraph
from docx.table import Table
from docx.text.hyperlink import Hyperlink
from PIL import Image

ARCHIVE = "Blog Content Archive"
SITE = "https://zenoptics.com"
esc = lambda s: html.escape(s or "", quote=True)
nice_date = lambda d: datetime.date.fromisoformat(d).strftime("%B %-d, %Y")
norm = lambda s: re.sub(r"[^a-z0-9]+", " ", (s or "").lower().replace("’", "'")).strip()

# Extra images that are not inside the documents (Blog Images folder)
COVERS = {"kpi-rollout-plan-business-teams": f"{ARCHIVE}/Blog Images/Blog_021126_Center.png",
          "post-acquisition-analytics-integration": f"{ARCHIVE}/Blog Images/post-acquisition-analytics-integration.png",
          "analytics-source-approval-ownership": f"{ARCHIVE}/Blog Images/who-approves-analytics-sources-ai-agents.png",
          "ai-assistant-source-suitability-review": f"{ARCHIVE}/Blog Images/are-ai-assistant-reports-fit-for-use.jpg",
          "ai-context-platforms-enterprise-analytics": f"{ARCHIVE}/Blog Images/ai-context-platform-for-analytics.png",
          "post-merger-analytics-integration": f"{ARCHIVE}/Blog Images/post-merger-analytics-integration.png",
          "ai-trade-promotion-decisions-cpg": f"{ARCHIVE}/Blog Images/ai-in-trade-promotion-management.png",
          "decision-intelligence-business-case-2027": f"{ARCHIVE}/Blog Images/decision-intelligence-business-case-roi.png",
          "decision-intelligence-ai-decision-validity-window": f"{ARCHIVE}/Blog Images/decision-validity-window.png",
          "decision-intelligence-post-christmas-sales": f"{ARCHIVE}/Blog Images/post-holiday-retail-returns-decision-intelligence.png",
          "decision-intelligence-decision-memory-2027": f"{ARCHIVE}/Blog Images/decision-memory-gap-annual-business-review.png"}
# Descriptive cover file name (default "cover" -> cover.webp and cover-800.webp). These covers keep the size of the
# supplied image (already reduced to 50%) instead of the 1600px cap, and the hero cover gets the alt text below.
COVER_NAME = {"analytics-source-approval-ownership": "who-approves-analytics-sources-ai-agents",
              "ai-assistant-source-suitability-review": "are-ai-assistant-reports-fit-for-use",
              "ai-context-platforms-enterprise-analytics": "ai-context-platform-for-analytics",
              "post-merger-analytics-integration": "post-merger-analytics-integration",
              "ai-trade-promotion-decisions-cpg": "ai-in-trade-promotion-management",
              "decision-intelligence-business-case-2027": "decision-intelligence-business-case-roi",
              "decision-intelligence-ai-decision-validity-window": "decision-validity-window",
              "decision-intelligence-post-christmas-sales": "post-holiday-retail-returns-decision-intelligence",
              "decision-intelligence-decision-memory-2027": "decision-memory-gap-annual-business-review"}
COVER_ALT = {"decision-intelligence-decision-memory-2027": "Decision intelligence: what will your business remember about 2026? A business leader draws a trend line from the 2026 results to the 2027 plan, introducing the decision memory gap",
             "decision-intelligence-post-christmas-sales": "Decision intelligence after Christmas: a retail associate inspects a returned holiday sweater at the returns counter, the billion-dollar blind spot when holiday sales don't tell the whole story",
             "decision-intelligence-ai-decision-validity-window": "Decision intelligence: can a business decision expire? Introducing the decision validity window, shown as an operations manager in a distribution warehouse looking up at a wall clock",
             "decision-intelligence-business-case-2027": "Decision intelligence ROI: start with one decision, establish the baseline and measure the impact with ZenOptics Atlas, Nexus and Maestro for reduced decision time, lower cost per decision and improved decision quality and accountability",
             "ai-trade-promotion-decisions-cpg": "AI in trade promotion management: an AI trade promotion recommendation governed in ZenOptics Maestro with trusted business evidence, defined ownership, review and approval, and a decision record",
             "post-merger-analytics-integration": "Two enterprise BI environments connected through a governed post-merger analytics layer.",
             "ai-context-platforms-enterprise-analytics": "AI context platform for analytics: ZenOptics Atlas, Nexus and Maestro turn an existing BI estate into semantics, operational state and provenance for trusted AI-driven decisions",
             "ai-assistant-source-suitability-review": "Are your AI assistant's reports still fit for use: an approved cost report whose calculation changed, checked in ZenOptics Atlas for source scope, definition changes, source ownership and business purpose",
             "analytics-source-approval-ownership": "Who approves the analytics sources your AI agents use: confirmed bookings and recognized revenue reconciled through ZenOptics Atlas governed analytics sources"}
def cv(slug): return COVER_NAME.get(slug, "cover")
# Banners from the "Old Blog banners" folder (matched by date in the file name; see its _INDEX doc).
# The text-free artwork is used (the title is already in the page hero), like the other covers.
OLD = "Old Blog banners"
COVERS.update({s: f"{OLD}/{f}" for s, f in {
    "analytics-ai-value-gap": "April/Blog_230426_Artboard 2 copy 6.png",
    "analytics-ai-time-to-value": "April/280426_Blog_2png.png",
    "autonomous-analytics-ai-governance": "April/Blog 300426_Artboard 2 copy 9.png",
    "analytics-modernization-ai-era": "May/Blog-04.png",
    "analytics-sprawl-cost": "May/130526_In-between images.png",
    "enterprise-analytics-modernization-playbook": "May/ZO_180526.png",
    "agentic-analytics-enterprise": "May/220526_blog.png",
    "ai-agent-governance-analytics": "June/Blog 1_In-between_010626.png",
    "analytics-context-layer-enterprise": "June/Blog-05.png",
    "analytics-context-layer-vs-semantic-layer": "June/Blog 5png-07.png",
    "analytics-context-engineering": "June/Blog 6-10.png",
    "data-governance-vs-analytics-governance": "June/Blog_150626-12.png",
    "analytics-knowledge-graph-enterprise-ai": "June/Blog_190626-15.png",
    "enterprise-ai-hallucination-analytics-governance": "June/Blog_220626_Website.png",
    "rag-enterprise-analytics-governance": "June/Blog_260626-20.png",
    "ai-ready-analytics-estate": "June/Blog_290626-22.png",
    "analytics-readiness-checklist": "July/Blog_030726_Artboard 1 copy.png",
    "ai-readiness-assessments-analytics-layer": "July/060726_Blog_Artboard 1 copy 3.png",
    "ai-agents-analytics-estates": "July/BLog_1007_Artboard 1 copy 6.png",
    "ungoverned-analytics-estate-cost": "July/Blog_130726_Artboard 1 copy 8.png",
    "analytics-estate-maturity": "July/Blog_1707_Artboard 1 copy 11.png",
    "duplicate-reports-elimination": "Aug/Blog_1408_Artboard 1 copy 5.png",
    "report-discovery-not-enough": "Aug/Blog_1708_Artboard 1 copy 7.png",
    "certified-metrics-ai-grounding": "Aug/Blog_2408_Artboard 1 copy 11.png",
    "ai-hallucinations-analytics-governance": "Aug/Blog_2708(1).png",
    "ai-needs-better-context": "Sep/ZO_0309_inner.png",
    "insight-to-governed-execution": "Sep/ZO_2809_Center.png",
    "authoritative-analytics-ai-agents": "Oct/ZO_0210_Blog_Center.png",
    "semantic-layer-downstream-reports": "Oct/ZO_0510_Blog_center.png",
    "agent-analytics-provenance-record": "Oct/ZO_blog_0910_Center.png",
    "ai-ready-analytics": "Oct/ZO_1210_Blog_center.png",
    "semantic-layer-ai-business-context": "Oct/ZO_1610_Blog_center.png",
    "decision-speed-analytics-trust": "Oct/ZO_2310_Blog_center.png",
    "enterprise-analytics-business-workflows": "Oct/ZO_2610_Blog_center.png",
    "ai-assisted-quarterly-business-review": "Oct/ZO_2810_Blog_center.png",
    "margin-exception-review-workflow": "Oct/ZO_3010_Blog_center.png",
}.items()})

# Posts published after the status sheet was made: {slug: date}. Their document may still carry a NOT YET PUBLISHED flag.
PUBLISH = {"post-acquisition-analytics-integration": "2026-11-24", "analytics-source-approval-ownership": "2026-12-02",
           "ai-assistant-source-suitability-review": "2026-12-04",
           "ai-context-platforms-enterprise-analytics": "2026-12-07",
           "post-merger-analytics-integration": "2026-12-11",
           "ai-trade-promotion-decisions-cpg": "2026-12-15",
           "decision-intelligence-business-case-2027": "2026-12-21",
           "decision-intelligence-ai-decision-validity-window": "2026-12-24",
           "decision-intelligence-post-christmas-sales": "2026-12-30",
           "decision-intelligence-decision-memory-2027": "2027-01-01"}
# Meta description supplied with the post when the document has none
META = {"decision-intelligence-decision-memory-2027": "Start 2027 by closing the decision memory gap. Learn how Decision Intelligence connects trusted analytics, business context and governed business decisions.",
        "decision-intelligence-post-christmas-sales": "Discover how Decision Intelligence links holiday sales, returns, inventory and costs to smarter retail and CPG decisions in 2027.",
        "decision-intelligence-ai-decision-validity-window": "Learn how decision validity windows help enterprises revalidate AI-assisted decisions, connect trusted analytics to action, and prevent outdated approvals.",
        "decision-intelligence-business-case-2027": "Build a decision intelligence business case for 2027 with measurable decision outcomes, realistic ROI calculations and a 90-day pilot.",
        "ai-trade-promotion-decisions-cpg": "Explore how CPG teams connect AI-generated trade promotion recommendations to trusted analytics, financial review and accountable business decisions.",
        "post-merger-analytics-integration": "Learn how to align KPIs, govern reporting and support business decisions after a merger without waiting for BI and ERP consolidation.",
        "ai-context-platforms-enterprise-analytics": "Turn your existing BI estate into governed AI context. Explore Gartner’s 2027 technology trend and a roadmap for trusted AI-driven decisions.",
        "ai-assistant-source-suitability-review": "Approved reports can drift. Use four checks on sources, definitions, ownership and business purpose to keep your AI assistant's analytics sources fit for use.",
        "analytics-source-approval-ownership": "Define who approves analytics sources for AI agents, owns KPI definitions and resolves conflicting answers. A practical governance guide from ZenOptics."}
# Meta title supplied with the post (default: "<post title> | ZenOptics")
TITLE_TAG = {"decision-intelligence-decision-memory-2027": "Decision Intelligence: What Will Your Business Remember?",
             "decision-intelligence-post-christmas-sales": "Decision Intelligence: The Post-Christmas Blind Spot",
             "decision-intelligence-ai-decision-validity-window": "Decision Intelligence: When Should AI Decisions Expire?",
             "decision-intelligence-business-case-2027": "Decision Intelligence Business Case for 2027 | ZenOptics",
             "ai-trade-promotion-decisions-cpg": "AI in Trade Promotion: Who Owns the Decision?",
             "post-merger-analytics-integration": "Post-Merger Analytics Integration Without BI Consolidation",
             "ai-context-platforms-enterprise-analytics": "AI Context Platforms for Analytics: A 2027 CIO Guide",
             "analytics-source-approval-ownership": "Who Approves AI Analytics Sources? | ZenOptics"}
# Where the closing call to action points (default: the demo page)
CTA_HREF = {}
# Citation markers like [1] with no reference list in the document: removed
STRIP_CITES = {"analytics-source-approval-ownership"}

# Content missing from a document but present in the reviewed PDF (ZenOptics_Enterprise_AI_Analytics_Blog_Series_REVIEWED.pdf)
INSERT_AFTER = {"post-acquisition-analytics-integration": [("A KPI bridge explains how local measures relate", """<div class="table-wrap"><table>
<thead><tr><th>Bridge field</th><th>Information to agree</th></tr></thead>
<tbody>
<tr><td>Management question</td><td>The decision the combined view must support</td></tr>
<tr><td>Local measures</td><td>Definitions and owners from each business</td></tr>
<tr><td>Shared interpretation</td><td>Agreed comparison or combined definition</td></tr>
<tr><td>Adjustments</td><td>Mappings or exclusions required for the view</td></tr>
<tr><td>Limitations</td><td>Differences that remain unresolved</td></tr>
<tr><td>Review owner</td><td>Person accountable for approving the bridge</td></tr>
</tbody>
</table></div>""")]}
# Links shown in the reviewed PDF but not in the document: (exact phrase, href), first match in a paragraph
LINKS = {"decision-intelligence-ai-decision-validity-window": [("Talk to the ZenOptics team", "../../schedule-a-demo/")],
    "ai-context-platforms-enterprise-analytics": [
    ("ZenOptics Atlas", "../../atlas/"), ("ZenOptics Nexus", "../../nexus/"), ("ZenOptics Maestro", "../../maestro/"),
    ("The Analytics Context Layer: The Missing Infrastructure for Enterprise AI", "../analytics-context-layer-enterprise/"),
    ("structured source suitability review", "../ai-assistant-source-suitability-review/"),
    ("establish who approves each source", "../analytics-source-approval-ownership/"),
    ("NIST AI Risk Management Framework", "https://doi.org/10.6028/NIST.AI.100-1"),
    ("Generative AI Profile", "https://doi.org/10.6028/NIST.AI.600-1"), ("https://zenoptics.com/", "../../")],
    "analytics-source-approval-ownership": [
    ("Atlas", "../../atlas/"), ("Nexus", "../../nexus/"), ("Maestro", "../../maestro/"), ("Request a demo", "../../schedule-a-demo/"), ("Explore ZenOptics", "../../")],
    "post-acquisition-analytics-integration": [
    ("analytics modernization guide", "../enterprise-analytics-modernization-playbook/"), ("ZenOptics Atlas", "../../atlas/"),
    ("ZenOptics Nexus", "../../nexus/"), ("ZenOptics Maestro", "../../maestro/"), ("Contact ZenOptics", "../../schedule-a-demo/")]}
INLINE = {"kpi-rollout-plan-business-teams": (f"{ARCHIVE}/Blog Images/Blog_021126_In-between.png", "Decide how historical comparisons will work",
                                              "Previous and updated KPI definitions bridged by an effective date for historical comparison")}

# ---------------- status sheet ----------------
wb = openpyxl.load_workbook(f"{ARCHIVE}/_STATUS - All published blogs, documents, images and links.xlsx")
status = {}  # filled below; PUBLISH entries are added after the sheet
for r in list(wb.active.iter_rows(values_only=True))[1:]:
    if r[1]: status[r[1]] = {"date": r[0].date().isoformat(), "title": r[2], "era": r[3]}

for _slug, _date in PUBLISH.items():
    status.setdefault(_slug, {"date": _date, "title": "", "era": "Zazzy engagement"}); status[_slug]["date"] = _date

# ---------------- pick one document per published slug ----------------
SKIP = re.compile(r"NOT PUBLISHED|NOT YET PUBLISHED|CANCELLED|UNCONFIRMED|ZAZZY DRAFT", re.I)
docs = collections.defaultdict(list)
for f in sorted(glob.glob(f"{ARCHIVE}/*.docx")):
    name = os.path.basename(f)
    if name.startswith("_") or " - " not in name: continue
    if SKIP.search(name) and name.split(" - ")[0] not in PUBLISH: continue
    docs[name.split(" - ")[0]].append(f)
chosen = {}
for slug, fs in docs.items():
    if slug not in status and slug not in PUBLISH: continue
    fs.sort(key=lambda f: "PUBLISHED TEXT" not in f)
    chosen[slug] = fs[0]

existing = {d for d in os.listdir("blog") if os.path.isfile(f"blog/{d}/index.html")}
published = set(chosen) | existing
REPO_DIRS = {d for d in os.listdir(".") if os.path.isfile(os.path.join(d, "index.html"))}

# ---------------- docx helpers ----------------
LABELS = {"zenoptics blog publication package", "seo and publishing instructions", "social media post", "seo publishing details", "website publishing details", "social media post copy and hashtags", "cms publishing details", "agency publishing brief",
          "source and internal link references", "linkedin post copy", "seo and aeo publishing metadata",
          "publishing details", "suggested creative copy",
          "publication details agency only do not publish in article body", "linkedin post publish after the blog is live",
          "publication details"}
META_LINE = re.compile(r"^(role|primary[ _]keywords?|audience|seo[ _]title|meta[ _]description|proposed[ _]slug|distinct[ _]angle|website[ _]copy|"
                       r"related[ _]searches|secondary[ _]keywords?|url[ _]slug|slug|url|title|subtitle|hub|internal[ _]links?|status|cluster)\s*[:|]", re.I)
CTA_START = re.compile(r"^(schedule|request|talk to|ready to|book|see how|explore|discover|bring|see the|see what)", re.I)
removed_links = collections.Counter()
RENAMED = {"build-vs-buy-analytics-portal": "analytics-portal-governance-layer", "ai-decisions-explainable": "beyond-explainable-ai-decision-accountability"}

def fix_href(href):
    m = re.match(r"https?://(?:www\.)?zenoptics\.com(/[^#?]*)?([?#].*)?$", href or "")
    if "calendly.com" in (href or ""): return "../../schedule-a-demo/"
    if not m: return href
    parts = [p for p in (m.group(1) or "/").split("/") if p]
    rest = m.group(2) or ""
    if not parts: return "../../" + rest
    if parts[0] in ("request-demo", "demo", "schedule-a-demo", "contact"): return "../../schedule-a-demo/"
    if parts[0] == "blog" and len(parts) == 2:
        parts[1] = RENAMED.get(parts[1], parts[1])
        return f"../{parts[1]}/{rest}" if parts[1] in published else None
    if len(parts) == 1 and parts[0] in REPO_DIRS: return f"../../{parts[0]}/{rest}"
    return None

def inline_html(p):
    out = []
    for item in p.iter_inner_content():
        if isinstance(item, Hyperlink):
            text = esc("".join(r.text for r in item.runs))
            href = fix_href(item.address) if item.address else None
            if href:
                ext = "" if href.startswith("../") else ' target="_blank" rel="noopener"'
                out.append(f'<a href="{esc(href)}"{ext}>{text}</a>')
            else:
                removed_links[item.address or "(anchor)"] += 1; out.append(text)
        else:
            t = esc(item.text).replace("\n", " ")
            if not t: continue
            if item.bold: t = f"<strong>{t}</strong>"
            if item.italic: t = f"<em>{t}</em>"
            out.append(t)
    s = "".join(out)
    s = re.sub(r"\s*\[(?:Verify|Note|TODO|Check|Confirm|Editor|Source needed)\b[^\]]*\]", "", s, flags=re.I)  # editorial notes
    s = re.sub(r"</strong><strong>", "", s); s = re.sub(r"</em><em>", "", s)
    return s.strip()

def list_kind(d, p):
    pPr = p._p.pPr
    if pPr is None or pPr.numPr is None or pPr.numPr.numId is None:
        # numbering that comes from the paragraph style (Word's "List Bullet" / "List Number")
        st = p.style.name if p.style is not None else ""
        return "ol" if st.startswith("List Number") else "ul" if st.startswith("List Bullet") else None
    try:
        num_id = pPr.numPr.numId.val; ilvl = pPr.numPr.ilvl.val if pPr.numPr.ilvl is not None else 0
        numbering = d.part.numbering_part.element
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        abs_id = numbering.xpath(f'w:num[@w:numId="{num_id}"]/w:abstractNumId/@w:val')[0]
        fmt = numbering.xpath(f'w:abstractNum[@w:abstractNumId="{abs_id}"]/w:lvl[@w:ilvl="{ilvl}"]/w:numFmt/@w:val')
        return "ol" if fmt and fmt[0] not in ("bullet", "none") else "ul"
    except Exception:
        return "ul"

def blocks(d):
    for el in d.element.body.iterchildren():
        tag = el.tag.split("}")[1]
        if tag == "p": yield Paragraph(el, d)
        elif tag == "tbl": yield Table(el, d)

def table_html(t):
    rows = [[esc(c.text.strip()).replace("\n", "<br>") for c in r.cells] for r in t.rows]
    if not rows: return ""
    head = "".join(f"<th>{c}</th>" for c in rows[0])
    body = "\n".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows[1:])
    return f'<div class="table-wrap"><table>\n<thead><tr>{head}</tr></thead>\n<tbody>\n{body}\n</tbody>\n</table></div>'

def slugify(t): return re.sub(r"[^a-z0-9]+", "-", html.unescape(re.sub(r"<[^>]+>", "", t)).lower()).strip("-")[:80]

def convert(slug, path):
    d = docx.Document(path)
    allb = list(blocks(d))
    texts = [b.text.strip() for b in allb if isinstance(b, Paragraph)]
    meta_desc = next((re.sub(r'^meta[ _]description\s*:?\s*', "", t, flags=re.I).strip().strip('"“”')
                      for t in texts if re.match(r"meta[ _]description\b", t, re.I) and len(t) > 40), None)
    # article start: first title / heading 1 that is not an editorial label
    start = next(i for i, b in enumerate(allb) if isinstance(b, Paragraph) and b.style.name in ("Title", "Heading 1")
                 and b.text.strip() and norm(b.text) not in LABELS)
    tstyle = allb[start].style.name
    doc_title = allb[start].text.strip()
    end = len(allb)
    for i in range(start + 1, len(allb)):
        b = allb[i]
        if isinstance(b, Paragraph) and b.text.strip() and (
                re.fullmatch(r"(old|previous) version|earlier draft", b.text.strip(), re.I) or b.style.name == tstyle or (b.style.name.startswith(("Title", "Heading")) and norm(b.text) in LABELS) or b.style.name == "Title"):
            end = i; break
    body = allb[start + 1:end]
    hstyles = sorted({b.style.name for b in body if isinstance(b, Paragraph) and b.style.name.startswith("Heading") and b.text.strip()})
    level = {s: ("h2" if i == 0 else "h3") for i, s in enumerate(hstyles)}
    subtitle = None
    out, faq, in_faq, lst = [], [], False, None
    skip_kw, refs = False, None
    words = 0
    def close_refs():
        nonlocal refs
        # bare URLs in a reference list become links (unless the entry already has one)
        link = lambda x: x if "<a " in x else re.sub(r"(https?://[^\s<]+?)([.,;)]?)(?=\s|$)",
                                                     r'<a href="\1" target="_blank" rel="noopener">\1</a>\2', x)
        if refs: out.append('<div class="refs">\n' + "\n".join(f"<p>{link(x)}</p>" for x in refs) + "\n</div>"); refs = None
    def close_list():
        nonlocal lst
        if lst: out.append(f"<{lst[0]}>\n" + "\n".join(f"<li>{x}</li>" for x in lst[1]) + f"\n</{lst[0]}>"); lst = None
    paras = [b for b in body if isinstance(b, Paragraph) and b.text.strip() and not b.style.name.startswith(("Heading", "Subtitle"))]
    last_para = paras[-1] if paras else None
    for b in body:
        if isinstance(b, Table):
            close_list(); out.append(table_html(b)); continue
        t = b.text.strip(); st = b.style.name
        if not t: continue
        if st == "Subtitle": subtitle = t; continue
        if META_LINE.match(t) or t.startswith(("Published [DATE", "Agency instruction")) or t == "By ZenOptics" or re.fullmatch(r"\[[^\]]*\]", t):
            skip_kw = t.endswith(":"); continue
        if skip_kw and not st.startswith("Heading") and len(t) < 80 and not t.endswith("."): continue
        skip_kw = False
        if st.startswith("Heading"):
            close_list(); close_refs(); tag = level.get(st, "h3"); txt = inline_html(b)
            if tag == "h2":
                in_faq = bool(re.search(r"frequently asked|^faq\b", t, re.I))
                if re.fullmatch(r"references|sources", t, re.I): refs = []
            if in_faq and tag == "h3": faq.append([t, []])
            out.append(f"<{tag}>{re.sub(r'</?strong>', '', txt)}</{tag}>")
            if INLINE.get(slug) and norm(t) == norm(INLINE[slug][1]): out.append("<!--INLINE-IMG-->")
            continue
        h = inline_html(b); words += len(t.split())
        if refs is not None: refs.append(h); continue
        kind = list_kind(d, b)
        if kind:
            if lst and lst[0] != kind: close_list()
            if not lst: lst = (kind, [])
            lst[1].append(h); continue
        close_list()
        if len(re.findall(r"\b(?:Slug|URL|Meta description|Primary keyword|Secondary keywords|Status|Hub|Internal links):", t)) >= 2: continue
        if b is last_para and len(t) < 320 and (CTA_START.match(t) or not t.endswith(".")):
            plain = re.sub(r":?\s*https?://\S+", "", t).strip().rstrip(".")
            out.append(f'<p class="post-cta"><a href="{CTA_HREF.get(slug, "../../schedule-a-demo/")}">{esc(plain)}</a></p>')
            continue
        if in_faq:
            m = re.match(r"^<strong>(.+?\?)</strong>\s*(.*)$", h)
            if m:
                faq.append([html.unescape(re.sub(r"<[^>]+>", "", m.group(1))), [m.group(2)] if m.group(2) else []])
                out.append(f"<h3>{m.group(1)}</h3>");
                if m.group(2): out.append(f"<p>{m.group(2)}</p>")
                continue
            m = re.match(r"^([^?]{10,200}\?)\s+(\S.*)$", h)
            if m and "<" not in m.group(1):
                faq.append([html.unescape(m.group(1)), [m.group(2)]])
                out.append(f"<h3>{m.group(1)}</h3>"); out.append(f"<p>{m.group(2)}</p>"); continue
            if t.endswith("?") and len(t) < 220:
                faq.append([t, []]); out.append(f"<h3>{re.sub(r'</?strong>', '', h)}</h3>"); continue
            if faq: faq[-1][1].append(h)
        h = re.sub(r"(?:\s*[:\-–]\s*)?https?://calendly\.com/\S+", "", h)
        out.append(f"<p>{h}</p>")
    close_list(); close_refs()
    if slug in STRIP_CITES: out = [re.sub(r"\s?\[\d+\]", "", x) for x in out]
    for prefix, extra in INSERT_AFTER.get(slug, []):
        k = next(i for i, x in enumerate(out) if re.sub(r"<[^>]+>", "", x).lstrip().startswith(prefix)); out.insert(k + 1, extra)
    for phrase, href in LINKS.get(slug, []):
        linked = re.compile(r'<a href="[^"]*">' + re.escape(esc(phrase)) + '</a>')
        k = next((i for i, x in enumerate(out) if linked.search(x)), None)
        if k is not None:  # already a link in the document: point it at the intended page
            out[k] = linked.sub(lambda m: f'<a href="{href}">{esc(phrase)}</a>', out[k], 1); continue
        unlinked = lambda x: re.sub(r"<a [^>]*>.*?</a>", "", x)
        k = next((i for i, x in enumerate(out) if x.startswith("<p>") and esc(phrase) in unlinked(x)), None)
        if k is None: continue  # phrase absent or already linked in the document
        ext = ' target="_blank" rel="noopener"' if href.startswith("http") else ""
        parts = re.split(r"(<a [^>]*>.*?</a>)", out[k])  # link the first occurrence outside an existing link
        for j, part in enumerate(parts):
            if not part.startswith("<a ") and esc(phrase) in part:
                parts[j] = part.replace(esc(phrase), f'<a href="{href}"{ext}>{esc(phrase)}</a>', 1); break
        out[k] = "".join(parts)
    return {"doc_title": doc_title, "subtitle": subtitle, "meta": meta_desc, "html": out, "faq": faq, "words": words}

def fit_desc(text):
    """Meta description of 110-160 characters: whole sentences when they fit, otherwise cut at a word."""
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= 160: return text
    out = ""
    for sent in re.split(r"(?<=[.!?])\s+", text):
        if len(out) + len(sent) + 1 > 160: break
        out = (out + " " + sent).strip()
    if len(out) >= 100: return out
    return text[:157].rsplit(" ", 1)[0].rstrip(",;:") + "…"

# ---------------- images ----------------
def save_webp(src, dest, max_w):
    im = Image.open(src).convert("RGB")
    if im.width > max_w: im = im.resize((max_w, round(im.height * max_w / im.width)), Image.LANCZOS)
    im.save(dest, "WEBP", quality=82, method=6); return im.size

def docx_image(path):
    import zipfile
    with zipfile.ZipFile(path) as z:
        media = [n for n in z.namelist() if n.startswith("word/media/")]
        if not media: return None
        out = f"/tmp/_cover_{os.getpid()}" + os.path.splitext(media[0])[1]
        open(out, "wb").write(z.read(media[0])); return out

generated = []
def render_title_covers(items):
    """Branded cover (navy, arcs, logo, title) for posts without a banner. Rendered with Chrome via playwright-core."""
    if not items: return
    js = os.path.join(os.path.dirname(os.path.abspath(__file__)), "render-covers.js")
    data = json.dumps([{"slug": s, "title": t} for s, t in items])
    open("/tmp/_covers.json", "w").write(data)
    subprocess.run(["node", js, "/tmp/_covers.json", os.getcwd()], check=True)
    for s, _ in items:
        png = f"assets/images/blog/{s}/cover.png"
        save_webp(png, f"assets/images/blog/{s}/cover.webp", 1600); save_webp(png, f"assets/images/blog/{s}/cover-800.webp", 800)
        os.remove(png)

# ---------------- build ----------------
tpl_file = "blog/how-to-control-report-sprawl/index.html"
tpl = open(tpl_file, encoding="utf-8").read()
HEADER = tpl[tpl.index("<body"):tpl.index('<main id="main">')]
FOOTER = tpl[tpl.index("</main>") + len("</main>"):]
PLATFORM = tpl[tpl.index("    <!-- ============ ONE PLATFORM"):tpl.index("    <!-- ============ MORE FROM THE BLOG")]

posts = {}
need_cover = []
for slug, path in sorted(chosen.items()):
    st = status[slug]; c = convert(slug, path)
    title = c["doc_title"] if norm(c["doc_title"]).startswith(norm(st["title"])) else st["title"]
    first_p = next((re.sub(r"<[^>]+>", "", html.unescape(x[3:-4])) for x in c["html"] if x.startswith("<p>")), "")
    desc = META.get(slug) or (fit_desc(c["meta"]) if c["meta"] else None)
    if not desc or len(desc) < 100: desc = fit_desc(first_p)
    out = f"assets/images/blog/{slug}"; os.makedirs(out, exist_ok=True)
    src = COVERS.get(slug) or docx_image(path)
    if src:
        size = save_webp(src, f"{out}/{cv(slug)}.webp", 1600 if slug not in COVER_NAME else 10000); save_webp(src, f"{out}/{cv(slug)}-800.webp", 800)
    else:
        need_cover.append((slug, title)); size = (1600, 900)
    body = "\n".join(c["html"])
    if slug in INLINE:
        isrc, _, alt = INLINE[slug]; w, h = save_webp(isrc, f"{out}/historical-comparison.webp", 1600)
        body = body.replace("<!--INLINE-IMG-->", f'<figure><img src="../../assets/images/blog/{slug}/historical-comparison.webp" alt="{esc(alt)}" width="{w}" height="{h}" loading="lazy" decoding="async"></figure>')
    posts[slug] = dict(slug=slug, date=st["date"], title=title, description=desc, subtitle=c["subtitle"], body=body, faq=c["faq"],
                       mins=max(1, round(c["words"] / 230)), cover=size)

render_title_covers(need_cover)
for slug, _ in need_cover:
    posts[slug]["cover"] = Image.open(f"assets/images/blog/{slug}/cover.webp").size
open(f"{ARCHIVE}/GENERATED_COVERS.txt", "w").write(
    "Posts whose cover was generated (title on a branded background) because the real banner is not in this folder.\n"
    "Put the real banner in Blog Images/, add it to COVERS in tools/build-blog-archive.py and run the build again.\n\n"
    + "\n".join(s for s, _ in need_cover) + "\n")

# ---------------- every post on the site (for the listing and related posts) ----------------
def post_meta(slug):
    s = open(f"blog/{slug}/index.html", encoding="utf-8").read()
    ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', s, re.S).group(1))
    return dict(slug=slug, date=ld["datePublished"], title=ld["headline"], description=ld["description"])
everything = {s: post_meta(s) for s in existing if s not in posts}
everything.update({s: {k: p[k] for k in ("slug", "date", "title", "description")} for s, p in posts.items()})
ordered = sorted(everything.values(), key=lambda p: (p["date"], p["slug"]), reverse=True)

CARD_LI = "relative flex flex-col overflow-hidden rounded-2xl bg-white shadow-[0_8px_30px_rgba(30,48,95,0.08)] ring-1 ring-slate-200 transition hover:shadow-[0_12px_36px_rgba(30,48,95,0.16)] has-[a:focus-visible]:ring-2 has-[a:focus-visible]:ring-navy"
def card(p, from_post):
    pre = "../../" if from_post else "../"; link = f"../{p['slug']}/" if from_post else f"{p['slug']}/"
    return f"""          <li class="{CARD_LI}">
            <img src="{pre}assets/images/blog/{p['slug']}/{cv(p['slug'])}-800.webp" alt="" width="800" height="450" loading="lazy" decoding="async" class="aspect-video w-full object-cover">
            <div class="flex flex-1 flex-col p-6">
              <time datetime="{p['date']}" class="text-sm text-navy/70">{nice_date(p['date'])}</time>
              <h3 class="mt-2 text-lg leading-snug font-semibold"><a href="{link}" class="after:absolute after:inset-0 focus-visible:outline-none">{esc(p['title'])}</a></h3>
              <p class="mt-3 line-clamp-3 text-navy/80">{esc(p['description'])}</p>
            </div>
          </li>"""

def related(slug):
    i = next(k for k, p in enumerate(ordered) if p["slug"] == slug)
    near = sorted((p for p in ordered if p["slug"] != slug), key=lambda p: abs(ordered.index(p) - i))[:3]
    return "\n".join(card(p, True) for p in sorted(near, key=lambda p: p["date"], reverse=True))

def headings_with_ids(b):
    seen = set()
    def hid(m):
        lvl, inner = m.group(1), m.group(2); i = slugify(inner) or "section"; base, n = i, 2
        while i in seen: i = f"{base}-{n}"; n += 1
        seen.add(i); return f'<h{lvl} id="{i}">{inner}</h{lvl}>'
    b = re.sub(r"<h([23])>([\s\S]*?)</h\1>", hid, b)
    toc = [(m.group(1), re.sub(r"^\d+[.)]\s+", "", html.unescape(re.sub(r"<[^>]+>", "", m.group(2))).strip())) for m in re.finditer(r'<h2 id="([^"]+)">([\s\S]*?)</h2>', b)]
    return b, toc

for slug, p in posts.items():
    url = f"{SITE}/blog/{slug}/"; body, toc = headings_with_ids(p["body"])
    body = body.replace('href="/request-assessment/"', 'href="../../bi-estate-assessment/"')  # old WordPress URL, no such page
    body = re.sub(r'<a [^>]*>(\s*)</a>', r'\1', body)  # empty links left by split Word hyperlinks
    title = TITLE_TAG.get(slug) or f"{p['title']} | ZenOptics"; cover_abs = f"{SITE}/assets/images/blog/{slug}/{cv(slug)}.webp"; w, h = p["cover"]
    org = {"@type": "Organization", "@id": f"{SITE}/#org", "name": "ZenOptics", "url": f"{SITE}/",
           "logo": {"@type": "ImageObject", "url": f"{SITE}/assets/images/logo.svg"}}
    cover_alt = COVER_ALT.get(slug) or p["title"]
    ld = [{"@context": "https://schema.org", "@type": "BlogPosting", "@id": url + "#article", "headline": p["title"],
           "datePublished": p["date"], "dateModified": p["date"], "description": p["description"], "inLanguage": "en",
           "image": {"@type": "ImageObject", "url": cover_abs, "width": w, "height": h, "caption": cover_alt},
           "mainEntityOfPage": {"@type": "WebPage", "@id": url}, "url": url,
           "isPartOf": {"@type": "Blog", "@id": f"{SITE}/blog/#blog", "name": "ZenOptics Blog", "url": f"{SITE}/blog/"},
           "author": org, "publisher": org},
          {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
              {"@type": "ListItem", "position": 1, "name": "Home", "item": f"{SITE}/"},
              {"@type": "ListItem", "position": 2, "name": "Blog", "item": f"{SITE}/blog/"},
              {"@type": "ListItem", "position": 3, "name": p["title"], "item": url}]}]
    faq = [(q, " ".join(re.sub(r"<[^>]+>", "", html.unescape(a)) for a in ans)) for q, ans in p["faq"]]
    faq = [(q, a) for q, a in faq if a]
    if faq:
        ld.append({"@context": "https://schema.org", "@type": "FAQPage",
                   "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]})
    lds = "\n".join(f'  <script type="application/ld+json">{json.dumps(x, ensure_ascii=False)}</script>' for x in ld)
    toc_items = "\n".join(f'              <li><a href="#{i}" class="hover:underline">{esc(t)}</a></li>' for i, t in toc)
    aside = f"""      <aside class="lg:order-last" aria-label="On this page">
        <details class="rounded-2xl bg-soft p-5 lg:hidden">
          <summary class="font-semibold">On this page</summary>
          <ol class="mt-4 list-decimal space-y-2 pl-5 text-sm">
{toc_items}
          </ol>
        </details>
        <div class="sticky top-28 hidden rounded-2xl bg-soft p-6 lg:block">
          <p class="font-semibold">On this page</p>
          <ol class="mt-4 list-decimal space-y-3 pl-5 text-sm leading-snug">
{toc_items}
          </ol>
        </div>
      </aside>
""" if len(toc) >= 2 else ""
    dek = f'\n        <p class="mt-4 max-w-3xl text-lg text-white/90">{esc(p["subtitle"])}</p>' if p["subtitle"] else ""
    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{esc(title)}</title>
  <meta name="description" content="{esc(p['description'])}">
  <meta name="robots" content="noindex">
  <link rel="canonical" href="{url}">
  <meta property="og:type" content="article">
  <meta property="og:site_name" content="ZenOptics">
  <meta property="og:title" content="{esc(title)}">
  <meta property="og:description" content="{esc(p['description'])}">
  <meta property="og:url" content="{url}">
  <meta property="og:image" content="{cover_abs}">
  <meta property="og:image:width" content="{w}">
  <meta property="og:image:height" content="{h}">
  <meta property="og:image:alt" content="{esc(cover_alt)}">
  <meta property="og:locale" content="en_US">
  <meta property="article:published_time" content="{p['date']}">
  <meta property="article:author" content="ZenOptics">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:site" content="@ZENOPTICS">
  <meta name="twitter:title" content="{esc(title)}">
  <meta name="twitter:description" content="{esc(p['description'])}">
  <meta name="twitter:image" content="{cover_abs}">
  <meta name="twitter:image:alt" content="{esc(cover_alt)}">
  <meta name="theme-color" content="#1e305f">
  <link rel="icon" href="../../assets/images/favicon.ico" sizes="any">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Rubik:wght@300;400;500;600;700&display=swap" rel="stylesheet">
  <link rel="stylesheet" href="../../style.css">
{lds}
</head>
{HEADER}<main id="main">

    <!-- ============ POST HEADER ============ -->
    <!-- Built from the Blog Content Archive (Word document) by tools/build-blog-archive.py -->
    <section class="relative overflow-hidden bg-navy text-white">
      <img src="../../assets/images/imgi_52_circle.svg" alt="" aria-hidden="true" class="pointer-events-none absolute -top-24 -left-24 size-64">
      <img src="../../assets/images/imgi_52_circle.svg" alt="" aria-hidden="true" class="pointer-events-none absolute -right-28 -bottom-24 size-80">
      <div class="container-x relative py-12 sm:py-16">
        <nav aria-label="Breadcrumb"><a href="../" class="text-sm font-medium text-white/85 underline-offset-4 hover:underline">Blog</a></nav>
        <h1 class="mt-4 max-w-4xl text-3xl leading-tight font-semibold [text-shadow:0_5px_19px_#1f7bc0] sm:text-[42px]">{esc(p['title'])}</h1>{dek}
        <p class="mt-5 flex flex-wrap gap-x-6 gap-y-1 text-white/85">
          <span>Published <time datetime="{p['date']}">{nice_date(p['date'])}</time></span>
          <span>{p['mins']} min read</span>
        </p>
      </div>
    </section>

    <!-- ============ COVER IMAGE ============ -->
    <div class="container-x pt-10">
      <img src="../../assets/images/blog/{slug}/{cv(slug)}.webp" alt="{esc(cover_alt)}" width="{w}" height="{h}" fetchpriority="high" decoding="async" class="mx-auto h-auto w-full max-w-4xl rounded-2xl">
    </div>

    <!-- ============ ARTICLE ============ -->
    <div class="container-x grid grid-cols-1 gap-10 py-12 {'lg:grid-cols-[minmax(0,1fr)_17rem] lg:gap-16 ' if aside else ''}lg:py-16">
{aside}      <article class="prose-zo max-w-[46rem]{'' if aside else ' mx-auto w-full'}">
{body}
      </article>
    </div>

{PLATFORM}    <!-- ============ MORE FROM THE BLOG ============ -->
    <section class="container-x py-16 lg:py-20">
      <div class="flex flex-wrap items-baseline justify-between gap-3">
        <h2 class="text-2xl font-semibold sm:text-3xl">More from the blog</h2>
        <a href="../" class="font-medium underline decoration-brand-orange decoration-2 underline-offset-4 hover:decoration-navy">View all posts</a>
      </div>
      <ul class="mt-8 grid gap-8 sm:grid-cols-2 lg:grid-cols-3">
<!--RELATED-->
      </ul>
    </section>

  </main>{FOOTER}"""
    os.makedirs(f"blog/{slug}", exist_ok=True)
    open(f"blog/{slug}/index.html", "w", encoding="utf-8").write(page)

# Posts that are not rebuilt from the archive (older hand-made posts): bring their SEO head up to the same
# standard as the built ones (social tags, theme colour, full BlogPosting + BreadcrumbList, hero alt text).
def upgrade_seo(slug, p):
    f = f"blog/{slug}/index.html"; s = open(f, encoding="utf-8").read()
    url = f"{SITE}/blog/{slug}/"
    m = re.search(r'<script type="application/ld\+json">(.*?)</script>', s, re.S); old = json.loads(m.group(1))
    hero = re.search(r'<img src="\.\./\.\./assets/images/blog/' + re.escape(slug) + r'/([^"]+)" alt="([^"]*)" width="(\d+)" height="(\d+)" fetchpriority', s)
    img_abs = old.get("image") if isinstance(old.get("image"), str) else (old.get("image") or {}).get("url")
    alt = (hero.group(2) if hero and hero.group(2) else "") or COVER_ALT.get(slug) or p["title"]
    org = {"@type": "Organization", "@id": f"{SITE}/#org", "name": "ZenOptics", "url": f"{SITE}/",
           "logo": {"@type": "ImageObject", "url": f"{SITE}/assets/images/logo.svg"}}
    img = {"@type": "ImageObject", "url": img_abs, "caption": alt}
    if hero: img.update(width=int(hero.group(3)), height=int(hero.group(4)))
    new_ld = {"@context": "https://schema.org", "@type": "BlogPosting", "@id": url + "#article", "headline": p["title"],
              "datePublished": p["date"], "dateModified": old.get("dateModified", p["date"]), "description": p["description"],
              "inLanguage": "en", "image": img, "mainEntityOfPage": {"@type": "WebPage", "@id": url}, "url": url,
              "isPartOf": {"@type": "Blog", "@id": f"{SITE}/blog/#blog", "name": "ZenOptics Blog", "url": f"{SITE}/blog/"},
              "author": old.get("author") if old.get("author", {}).get("@type") == "Person" else org, "publisher": org}
    crumbs = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Home", "item": f"{SITE}/"},
        {"@type": "ListItem", "position": 2, "name": "Blog", "item": f"{SITE}/blog/"},
        {"@type": "ListItem", "position": 3, "name": p["title"], "item": url}]}
    s = s[:m.start(1)] + json.dumps(new_ld, ensure_ascii=False) + s[m.end(1):]
    if '"@type": "BreadcrumbList"' not in s:
        s = s.replace("</script>", "</script>\n  " + f'<script type="application/ld+json">{json.dumps(crumbs, ensure_ascii=False)}</script>', 1)
    title = re.search(r"<title>(.*?)</title>", s).group(1)
    s = re.sub(r'\n  <meta (?:property|name)="(?:og:image:(?:width|height|alt)|og:locale|article:author|twitter:[a-z:]+|theme-color)"[^>]*>', "", s)
    tags = [f'<meta property="og:image:alt" content="{esc(alt)}">', '<meta property="og:locale" content="en_US">']
    if hero: tags = [f'<meta property="og:image:width" content="{hero.group(3)}">', f'<meta property="og:image:height" content="{hero.group(4)}">'] + tags
    if "article:published_time" not in s: tags.append(f'<meta property="article:published_time" content="{p["date"]}">')
    tags += ['<meta property="article:author" content="ZenOptics">', '<meta name="twitter:card" content="summary_large_image">',
             '<meta name="twitter:site" content="@ZENOPTICS">', f'<meta name="twitter:title" content="{title}">',
             f'<meta name="twitter:description" content="{esc(p["description"])}">', f'<meta name="twitter:image" content="{img_abs}">',
             f'<meta name="twitter:image:alt" content="{esc(alt)}">', '<meta name="theme-color" content="#1e305f">']
    og = re.search(r'<meta property="og:image" content="[^"]*">', s)
    s = s[:og.end()] + "".join("\n  " + t for t in tags) + s[og.end():]
    if hero and not hero.group(2):
        s = s[:hero.start(2)] + esc(alt) + s[hero.end(2):]
    s = s.replace('href="/request-assessment/"', 'href="../../bi-estate-assessment/"')
    open(f, "w", encoding="utf-8").write(s)

for slug in everything:
    if slug not in posts: upgrade_seo(slug, everything[slug])

# "More from the blog" on every post: the three posts nearest in date
for p in ordered:
    f = f"blog/{p['slug']}/index.html"; s = open(f, encoding="utf-8").read()
    a = s.index('<ul class="mt-8 grid gap-8 sm:grid-cols-2 lg:grid-cols-3">', s.index("MORE FROM THE BLOG")) + len('<ul class="mt-8 grid gap-8 sm:grid-cols-2 lg:grid-cols-3">')
    b = s.index("      </ul>", a)
    s = s[:a] + "\n" + related(p["slug"]) + "\n" + s[b:]
    open(f, "w", encoding="utf-8").write(s)

# ---------------- listing ----------------
lst = open("blog/index.html", encoding="utf-8").read()
top = ordered[0]
latest = f"""    <!-- ============ LATEST POST ============ -->
    <section class="container-x pt-12 lg:pt-16" aria-label="Latest post">
      <article class="{CARD_LI.replace('flex flex-col', 'grid')} lg:grid-cols-[1.25fr_1fr]">
        <img src="../assets/images/blog/{top['slug']}/{cv(top['slug'])}.webp" alt="" width="1200" height="675" fetchpriority="high" decoding="async" class="aspect-video size-full object-cover lg:aspect-auto">
        <div class="flex flex-col justify-center p-7 sm:p-10">
          <time datetime="{top['date']}" class="text-sm text-navy/70">{nice_date(top['date'])}</time>
          <h2 class="mt-3 text-2xl leading-tight font-semibold sm:text-3xl"><a href="{top['slug']}/" class="after:absolute after:inset-0 focus-visible:outline-none">{esc(top['title'])}</a></h2>
          <p class="mt-4 text-navy/80">{esc(top['description'])}</p>
          <p class="mt-6 font-medium underline decoration-brand-orange decoration-2 underline-offset-4" aria-hidden="true">Read the article</p>
        </div>
      </article>
    </section>

"""
a = lst.index("    <!-- ============ LATEST POST ============ -->"); b = lst.index("    <!-- ============ ALL POSTS")
lst = lst[:a] + latest + lst[b:]
ul = '<ul class="mt-8 grid gap-8 sm:grid-cols-2 lg:grid-cols-3" data-post-list data-batch="12">'
a = lst.index(ul) + len(ul); b = lst.index("      </ul>", a)
lst = lst[:a] + "\n          <!-- Generated by tools/build-blog-archive.py: every post, newest first (the latest is shown above) -->\n" + "\n".join(card(p, False) for p in ordered[1:]) + "\n" + lst[b:]
open("blog/index.html", "w", encoding="utf-8").write(lst)

print(f"built {len(posts)} posts from documents; {len(need_cover)} with a generated cover; listing has {len(ordered)} posts")
print("links removed (target not on the site):", sum(removed_links.values()))
for k, n in removed_links.most_common(): print(f"  {n:3d}  {k}")
