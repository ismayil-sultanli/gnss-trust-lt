"""Builds docs/paper/GNSS_Trust_LT_paper.pdf (IEEE-style two-column) from paper.md.  Usage: python3 docs/paper/build_pdf.py"""
import pathlib
import re

import markdown
from playwright.sync_api import sync_playwright

D = pathlib.Path(__file__).resolve().parent
md = (D / "paper.md").read_text()
head, body = md.split("## I. Introduction", 1)
body = "## I. Introduction" + body
# header: title, authors, abstract (full width)
title = re.search(r"^# (.+)$", head, re.M).group(1)
auth = head.split("\n", 2)[2].split("---")[0].strip()
abstract = head.split("## Abstract", 1)[1].strip()
h_auth = markdown.markdown(auth)
h_abs = markdown.markdown(abstract).replace("<p>", "<p class='abs'>", 1)
h_body = markdown.markdown(body, extensions=["tables"])
h_body = h_body.replace("<p><em>Fig.", "<p class='cap'><em>Fig.").replace("<p><strong>Table", "<p class='cap'><strong>Table")
css = """@page{size:A4;margin:16mm 14mm 16mm 14mm}
body{font-family:"Times New Roman",Times,serif;font-size:9.6pt;line-height:1.28;color:#000;margin:0}
h1.t{font-size:20pt;font-weight:normal;text-align:center;margin:0 0 8px;line-height:1.15}
.auth{text-align:center;font-size:10pt;margin-bottom:10px}.auth p{margin:2px 0}
.absw{font-size:9pt;font-weight:bold;text-align:justify}.absw p{margin:3px 0}.absw ul{margin:2px 0 2px 16px;padding:0}
.absw em{font-weight:bold}
.cols{column-count:2;column-gap:7mm;text-align:justify;margin-top:8px}
h2{font-size:9.6pt;font-weight:normal;font-variant:small-caps;text-align:center;margin:10px 0 4px;break-after:avoid}
h3{font-size:9.6pt;font-weight:normal;font-style:italic;margin:7px 0 3px;break-after:avoid}
p{margin:0 0 4px;text-indent:1em}ul,ol{margin:2px 0 4px 14px;padding:0}li{margin:1px 0}
table{border-collapse:collapse;width:100%;font-size:8.4pt;margin:4px 0 6px;break-inside:avoid}
th,td{border-top:1px solid #000;border-bottom:1px solid #000;padding:2px 4px;text-align:left}
img{width:100%;margin:4px 0 0;break-inside:avoid;border:0.5px solid #999}
p:has(img){text-indent:0;break-inside:avoid;margin:0}
p.cap{text-indent:0;font-size:8pt;margin-bottom:6px}
hr{display:none}.cols p:has(+ p){}
.cols h2:last-of-type ~ p{text-indent:0;font-size:8pt;margin:0 0 2px;padding-left:1.6em;text-indent:-1.6em}"""
html = (f"<!doctype html><html><head><meta charset='utf-8'><style>{css}</style></head><body>"
        f"<h1 class='t'>{title}</h1><div class='auth'>{h_auth}</div><div class='absw'>{h_abs}</div>"
        f"<div class='cols'>{h_body}</div></body></html>")
src = D / "_render.html"
src.write_text(html)
out = D / "GNSS_Trust_LT_paper.pdf"
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page()
    pg.goto(src.as_uri(), wait_until="load")
    pg.pdf(path=str(out), format="A4", prefer_css_page_size=True, print_background=True)
    b.close()
src.unlink()
print("WROTE", out)
