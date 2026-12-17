#!/usr/bin/env python3
"""SEO / AEO / GEO upkeep for zenoptics.com. Run from the repo root before every push to main:

    python3 tools/seo.py

It does three things:
  1. Sets the title, meta description, canonical, Open Graph and Twitter tags of the pages listed in PAGES.
  2. Writes sitemap.xml (every indexable page), robots.txt and llms.txt.
  3. Prints an audit of every page: missing or badly sized titles/descriptions, h1 count, canonical, og tags, images without alt.

Pages with <meta name="robots" content="noindex..."> stay out of the sitemap and llms.txt.
Blog posts keep the tags that blog/<slug>/index.html already has.
"""
import datetime, glob, html, json, os, re, subprocess
from html.parser import HTMLParser

SITE = "https://zenoptics.com"
OG_IMAGE = SITE + "/assets/images/og-zenoptics.jpg"   # 1200x630 default share image

# Title ~50-60 characters, description ~140-160 characters. Written from each page's own content.
PAGES = {
    "index.html": dict(
        title="ZenOptics | The Decision Intelligence Platform",
        description="ZenOptics is the decision intelligence platform for enterprise analytics: catalog and govern BI assets with Atlas, add AI context with Nexus, act with Maestro."),
    "atlas/index.html": dict(
        title="Atlas | Analytics System of Record | ZenOptics",
        description="Atlas brings reports, dashboards and KPIs from every BI tool into one governed catalog, so teams find trusted analytics and manage certification and ownership."),
    "nexus/index.html": dict(
        title="Nexus | Analytics Context Layer for AI | ZenOptics",
        description="Nexus gives AI copilots and agents the business context behind your reports and KPIs, turning governed BI metadata and KPI definitions into a context layer."),
    "maestro/index.html": dict(
        title="Maestro | Govern Analytics-Driven Decisions | ZenOptics",
        description="Maestro connects trusted analytics to business workflows. Define what people and AI agents do, require reviews and approvals, and keep a record of decisions."),
    "build-vs-buy-guide/index.html": dict(
        title="Build vs Buy a BI Portal: Executive Guide | ZenOptics",
        description="Is your homegrown BI portal really free? This executive guide gives a build-vs-buy framework for KPI governance, dashboard certification and AI readiness."),
    "schedule-a-demo/index.html": dict(
        title="Schedule a Demo - Unify Analytics with ZenOptics",
        description="Schedule a demo to see how ZenOptics unifies reports, dashboards, and analytics in a single portal, enhancing efficiency, governance, and data accessibility."),
    "resources/index.html": dict(
        title="Thought Leadership and Resource Library | ZenOptics",
        description="Guides, webinars and white papers for analytics leaders who want more efficiency, productivity and value from their BI and analytics investments."),
    "privacy-policy/index.html": dict(
        title="Privacy Policy | ZenOptics",
        description="How ZenOptics collects, uses, shares and protects personal information from our website, events and gated content, and the choices and rights you have."),
    "blog/index.html": dict(
        title="ZenOptics Blog: Analytics Governance, Catalogs and AI",
        description="Insights from the ZenOptics team on analytics governance, analytics catalogs, BI portals, AI context for enterprise analytics and governed decision workflows."),
    "bi-estate-assessment/index.html": dict(
        title="BI Rationalization & BI Estate Assessment | ZenOptics",
        description="Identify reports to retain, consolidate or retire. Explore reporting maintenance costs and discuss a focused BI Estate Assessment with ZenOptics."),
    "trusted-ai/index.html": dict(
        title="Trusted AI for Enterprise Analytics | ZenOptics",
        description="Help AI copilots and agents use the right KPI definitions, owners and governed analytics sources. Discuss a ZenOptics AI Context Workshop."),
}

# JSON-LD per page: page type, breadcrumb name, and extra nodes. Organization + WebSite go on every page.
SCHEMA = {
    "index.html": dict(type="WebPage", crumb=None),
    "atlas/index.html": dict(type="WebPage", crumb="Atlas", app="ZenOptics Atlas"),
    "nexus/index.html": dict(type="WebPage", crumb="Nexus", app="ZenOptics Nexus"),
    "maestro/index.html": dict(type="WebPage", crumb="Maestro", app="ZenOptics Maestro"),
    "build-vs-buy-guide/index.html": dict(type="WebPage", crumb="Build vs Buy Guide"),
    "schedule-a-demo/index.html": dict(type="ContactPage", crumb="Schedule a Demo"),
    "resources/index.html": dict(type="CollectionPage", crumb="Resources"),
    "privacy-policy/index.html": dict(type="WebPage", crumb="Privacy Policy"),
    "blog/index.html": dict(type="CollectionPage", crumb="Blog", blog=True),
    "bi-estate-assessment/index.html": dict(type="WebPage", crumb="BI Estate Assessment", service="BI Estate Assessment"),
    "trusted-ai/index.html": dict(type="WebPage", crumb="Trusted AI", service="AI Context Workshop"),
}
OG_IMAGE_ALT = "ZenOptics, the decision intelligence platform for enterprise analytics"

ORG_LD = {
    "@context": "https://schema.org",
    "@graph": [
        {"@type": "Organization", "@id": SITE + "/#org", "name": "ZenOptics", "legalName": "Zenoptics Inc.", "url": SITE + "/",
         "logo": SITE + "/assets/images/logo.svg", "email": "info@zenoptics.com",
         "description": "ZenOptics is the decision intelligence platform for enterprise analytics.",
         "address": {"@type": "PostalAddress", "streetAddress": "1762 Technology Drive, Suite 108", "addressLocality": "San Jose",
                     "addressRegion": "CA", "postalCode": "95110", "addressCountry": "US"},
         "sameAs": ["https://twitter.com/ZENOPTICS", "https://www.linkedin.com/company/zenoptics/", "https://www.youtube.com/@zenoptics"]},
        {"@type": "WebSite", "@id": SITE + "/#website", "name": "ZenOptics", "url": SITE + "/", "publisher": {"@id": SITE + "/#org"}},
    ],
}

# llms.txt: the indexable pages in a sensible reading order, with one plain line each
LLMS_ORDER = ["index.html", "atlas/index.html", "nexus/index.html", "maestro/index.html",
              "build-vs-buy-guide/index.html", "resources/index.html", "schedule-a-demo/index.html", "privacy-policy/index.html"]

AI_CRAWLERS = ["GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-SearchBot", "Claude-User",
               "PerplexityBot", "Perplexity-User", "Google-Extended", "Applebot-Extended", "CCBot"]


def esc(s): return html.escape(s, quote=True)
def url_of(f):
    p = f[:-len("index.html")] if f.endswith("index.html") else f
    return SITE + "/" + p
def read(f): return open(f, encoding="utf-8").read()
def is_noindex(s): return bool(re.search(r'<meta name="robots" content="[^"]*noindex', s))


def text(x): return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip()


def page_ld(f, cfg, s):
    """Organization + WebSite + this page (with breadcrumb) + product / service / FAQ / blog nodes."""
    sc = SCHEMA.get(f, dict(type="WebPage", crumb=None))
    url = url_of(f); org = {"@id": SITE + "/#org"}
    graph = [dict(ORG_LD["@graph"][0]), dict(ORG_LD["@graph"][1])]
    page = {"@type": sc["type"], "@id": url + "#webpage", "url": url, "name": cfg["title"], "description": cfg["description"],
            "inLanguage": "en", "isPartOf": {"@id": SITE + "/#website"}, "publisher": org,
            "primaryImageOfPage": {"@type": "ImageObject", "url": OG_IMAGE, "width": 1200, "height": 630}}
    if f == "index.html": page["about"] = org
    if sc.get("crumb"):
        graph.append({"@type": "BreadcrumbList", "@id": url + "#breadcrumb", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": sc["crumb"], "item": url}]})
        page["breadcrumb"] = {"@id": url + "#breadcrumb"}
    if sc.get("app"):
        graph.append({"@type": "SoftwareApplication", "@id": url + "#software", "name": sc["app"], "url": url,
                      "applicationCategory": "BusinessApplication", "applicationSubCategory": "Analytics governance",
                      "operatingSystem": "Web", "description": cfg["description"], "publisher": org, "brand": org})
        page["mainEntity"] = {"@id": url + "#software"}
    if sc.get("service"):
        graph.append({"@type": "Service", "@id": url + "#service", "name": sc["service"], "serviceType": sc["service"],
                      "url": url, "description": cfg["description"], "provider": org, "areaServed": "Worldwide"})
        page["mainEntity"] = {"@id": url + "#service"}
    if sc.get("blog"):
        items = []
        for m in re.finditer(r'<time datetime="([0-9-]+)"[\s\S]*?<a href="([a-z0-9-]+/)"[^>]*>([\s\S]*?)</a>', s):
            u = SITE + "/blog/" + m.group(2)
            if u not in [i["url"] for i in items]:
                items.append({"@type": "BlogPosting", "headline": text(m.group(3)), "url": u, "datePublished": m.group(1)})
        graph.append({"@type": "Blog", "@id": SITE + "/blog/#blog", "name": "ZenOptics Blog", "url": url, "publisher": org,
                      "inLanguage": "en", "blogPost": items})
        page["mainEntity"] = {"@id": SITE + "/blog/#blog"}
    faq = [(text(q), text(a)) for q, a in re.findall(r"<details[^>]*>\s*<summary[^>]*>([\s\S]*?)</summary>([\s\S]*?)</details>", s)
           if "On this page" not in q]
    faq = [(q, a) for q, a in faq if q and a]
    if faq:
        graph.append({"@type": "FAQPage", "@id": url + "#faq", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]})
    graph.insert(2, page)
    return {"@context": "https://schema.org", "@graph": graph}


def set_head(f, cfg):
    s = read(f)
    head_end = s.index("</head>")
    head, rest = s[:head_end], s[head_end:]
    # drop the tags this script owns, then add them back in one block after the viewport meta
    head = re.sub(r'\s*<title>[\s\S]*?</title>', "", head)
    head = re.sub(r'\s*<meta name="description"[^>]*>', "", head)
    head = re.sub(r'\s*<link rel="canonical"[^>]*>', "", head)
    head = re.sub(r'\s*<meta (?:property|name)="(?:og:[a-z:_]+|twitter:[a-z:]+|theme-color)"[^>]*>', "", head)
    head = re.sub(r'\s*<!-- SEO \(tools/seo.py\) -->', "", head)
    head = re.sub(r'\s*<script type="application/ld\+json" data-seo="org">[\s\S]*?</script>', "", head)
    url = url_of(f)
    t, d = esc(cfg["title"]), esc(cfg["description"])
    block = f"""
  <!-- SEO (tools/seo.py) -->
  <title>{t}</title>
  <meta name="description" content="{d}">
  <link rel="canonical" href="{url}">
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="ZenOptics">
  <meta property="og:locale" content="en_US">
  <meta property="og:title" content="{t}">
  <meta property="og:description" content="{d}">
  <meta property="og:url" content="{url}">
  <meta property="og:image" content="{OG_IMAGE}">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta property="og:image:alt" content="{esc(OG_IMAGE_ALT)}">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:site" content="@ZENOPTICS">
  <meta name="twitter:title" content="{t}">
  <meta name="twitter:description" content="{d}">
  <meta name="twitter:image" content="{OG_IMAGE}">
  <meta name="twitter:image:alt" content="{esc(OG_IMAGE_ALT)}">
  <meta name="theme-color" content="#1e305f">"""
    block += '\n  <script type="application/ld+json" data-seo="org">' + json.dumps(page_ld(f, cfg, s), ensure_ascii=False) + "</script>"
    m = re.search(r'<meta name="viewport"[^>]*>', head)
    head = head[:m.end()] + block + head[m.end():]
    open(f, "w", encoding="utf-8").write(head + rest)


def all_pages():
    files = sorted(glob.glob("*.html") + glob.glob("*/index.html") + glob.glob("blog/*/index.html") + glob.glob("briefs/*/index.html"))
    return [f for f in files if not f.startswith(("node_modules/", "tools/"))]


def lastmod(f):
    dirty = subprocess.run(["git", "status", "--porcelain", "--", f], capture_output=True, text=True).stdout.strip()
    if not dirty:
        d = subprocess.run(["git", "log", "-1", "--format=%cI", "--", f], capture_output=True, text=True).stdout.strip()[:10]
        if d: return d
    return datetime.date.today().isoformat()


def indexable(files):
    out = []
    for f in files:
        if f in ("404.html",): continue
        s = read(f)
        if is_noindex(s) or 'http-equiv="refresh"' in s: continue
        out.append(f)
    return out


def write_sitemap(pages):
    rows = []
    for f in pages:
        pr = "1.0" if f == "index.html" else "0.8" if f.count("/") == 1 else "0.6"
        rows.append(f"  <url>\n    <loc>{url_of(f)}</loc>\n    <lastmod>{lastmod(f)}</lastmod>\n    <priority>{pr}</priority>\n  </url>")
    open("sitemap.xml", "w", encoding="utf-8").write(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(rows) + "\n</urlset>\n")


def write_robots():
    ai = "\n".join(f"User-agent: {a}" for a in AI_CRAWLERS)
    open("robots.txt", "w", encoding="utf-8").write(f"""# robots.txt for {SITE}
# Search engines and AI assistants may crawl the whole site.
# Pages that should not be indexed carry <meta name="robots" content="noindex"> instead of a Disallow rule,
# so crawlers can still read that instruction.

User-agent: *
Allow: /

# AI search and assistant crawlers (GEO): allowed, listed explicitly
{ai}
Allow: /

Sitemap: {SITE}/sitemap.xml
""")


def meta(s, name):
    m = re.search(r'<meta name="%s" content="([^"]*)"' % name, s)
    return html.unescape(m.group(1)) if m else ""


class _Text(HTMLParser):
    """Visible text of <main>: skips scripts, forms, SVGs and anything hidden (class "hidden" with no breakpoint
    that shows it, the hidden attribute, aria-hidden). Headings become markdown, blocks become lines."""
    SKIP = {"script", "style", "svg", "form", "template", "noscript", "button", "dialog"}
    BLOCK = {"p", "div", "section", "article", "li", "summary", "details", "tr", "figcaption", "blockquote", "ul", "ol", "br", "aside"}
    VOID = {"img", "br", "hr", "input", "meta", "link", "source", "wbr", "area", "col", "embed", "track"}
    def __init__(self):
        super().__init__(); self.out = []; self.stack = []; self.skip = 0; self.inmain = False
    def hidden(self, tag, a):
        cls = (a.get("class") or "").split()
        if tag in self.SKIP or "hidden" in a or a.get("aria-hidden") == "true": return True
        return "hidden" in cls and not any(re.match(r"^[a-z0-9-]+:(block|flex|grid|inline|inline-block|inline-flex|table)$", c) for c in cls)
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "main": self.inmain = True; return
        if not self.inmain or tag in self.VOID:
            if self.inmain and tag == "br": self.out.append("\n")
            return
        h = self.skip > 0 or self.hidden(tag, a)
        self.stack.append((tag, h))
        if h: self.skip += 1; return
        if re.fullmatch(r"h[1-4]", tag): self.out.append("\n\n" + "#" * (int(tag[1]) + 1) + " ")
        elif tag == "li": self.out.append("\n- ")
        elif tag in self.BLOCK: self.out.append("\n")
    def handle_endtag(self, tag):
        if tag == "main": self.inmain = False; return
        if not self.inmain or tag in self.VOID: return
        while self.stack:
            t, h = self.stack.pop()
            if h: self.skip -= 1
            if t == tag: break
        if self.skip: return
        if re.fullmatch(r"h[1-4]", tag): self.out.append("\n")
        elif tag in self.BLOCK: self.out.append("\n")
    def handle_data(self, d):
        if self.inmain and not self.skip: self.out.append(d)


def main_text(f):
    t = _Text(); t.feed(read(f))
    lines = [re.sub(r"[ \t\u00a0]+", " ", l).strip() for l in "".join(t.out).split("\n")]
    out, prev = [], None
    for l in lines:
        if not l or l in ("-", "+", "#", "##", "###", "####", "#####") or l == prev: continue
        if l.startswith("#") and out: out.append("")
        out.append(l)
        if l.startswith("#"): out.append("")
        prev = l
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


def write_llms(pages):
    def title(f): return html.unescape(re.search(r"<title>([\s\S]*?)</title>", read(f)).group(1)).replace(" | ZenOptics", "").strip()
    def line(f): return f"- [{title(f)}]({url_of(f)}): {meta(read(f), 'description')}"
    ordered = [f for f in LLMS_ORDER if f in pages] + [f for f in pages if f not in LLMS_ORDER]
    products = [f for f in ordered if f in ("atlas/index.html", "nexus/index.html", "maestro/index.html")]
    rest = [f for f in ordered if f not in products and f != "index.html"]
    intro = f"""# ZenOptics

> ZenOptics is the decision intelligence platform for enterprise analytics. It brings reports, dashboards and KPIs from many BI tools into one governed catalog (Atlas), gives AI copilots and agents the business context behind that analytics (Nexus), and runs governed, auditable business workflows on top of it (Maestro).

Key facts:
- Company: Zenoptics Inc., 1762 Technology Drive, Suite 108, San Jose, CA 95110, USA
- Contact: info@zenoptics.com
- Request a demo: {SITE}/schedule-a-demo/
- Category: decision intelligence, analytics catalog, BI portal, analytics governance, AI context layer for enterprise analytics
- Works across BI tools such as Power BI, Tableau, Qlik, MicroStrategy, SAP BusinessObjects, Cognos and Oracle analytics
- LinkedIn: https://www.linkedin.com/company/zenoptics/ | YouTube: https://www.youtube.com/@zenoptics | X: https://twitter.com/ZENOPTICS
- Full text of the pages below: {SITE}/llms-full.txt
"""
    open("llms.txt", "w", encoding="utf-8").write(f"""{intro}
## Products

{chr(10).join(line(f) for f in products)}

## Guides and resources

{chr(10).join(line(f) for f in rest)}

## Home

{line("index.html")}
""")
    full = [intro]
    for f in ["index.html"] + products + rest:
        full.append(f"\n---\n\n# {title(f)}\n\nURL: {url_of(f)}\n\n{meta(read(f), 'description')}\n\n{main_text(f)}\n")
    open("llms-full.txt", "w", encoding="utf-8").write("".join(full))


def audit(files):
    problems = 0
    for f in files:
        s = read(f); noindex = is_noindex(s); flags = []
        t = re.search(r"<title>([\s\S]*?)</title>", s)
        d = meta(s, "description")
        tl = len(html.unescape(t.group(1)).strip()) if t else 0
        if not t: flags.append("no title")
        elif not noindex and not (25 <= tl <= 65): flags.append(f"title {tl} chars")
        if not d: flags.append("no description")
        elif not noindex and not (110 <= len(d) <= 165): flags.append(f"description {len(d)} chars")
        redirect = 'http-equiv="refresh"' in s or 'location.replace(' in s
        if redirect: continue
        if f != "404.html":
            n = len(re.findall(r"<h1\b", s))
            if n != 1: flags.append(f"{n} h1")
            if not noindex:
                if '<link rel="canonical"' not in s: flags.append("no canonical")
                if 'og:title' not in s or 'og:image' not in s: flags.append("og tags missing")
        noalt = len(re.findall(r"<img(?![^>]*\balt=)[^>]*>", s))
        if noalt: flags.append(f"{noalt} img without alt")
        if flags:
            problems += 1
            print(f"  {'(noindex) ' if noindex else ''}{f}: {', '.join(flags)}")
    return problems


if __name__ == "__main__":
    for f, cfg in PAGES.items():
        if os.path.exists(f): set_head(f, cfg)
    files = all_pages()
    pages = indexable(files)
    write_sitemap(pages); write_robots(); write_llms(pages)
    print(f"sitemap.xml: {len(pages)} pages | robots.txt | llms.txt | llms-full.txt")
    print("Audit (indexable pages must be clean; noindex pages are listed for later):")
    n = audit(files)
    print("  all clean" if not n else f"  {n} page(s) listed above")
