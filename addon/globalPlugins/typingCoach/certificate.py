"""Local printable typing certificate (HTML, browser print-to-PDF)."""

from pathlib import Path
from html import escape
from datetime import datetime
import base64


def make_certificate(folder, result, logo):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    issued = datetime.now().astimezone()
    path = folder / (
        "Typing_Coach_Certificate_"
        + issued.strftime("%Y%m%d_%H%M%S_%f")
        + ".html"
    )
    e = lambda x: escape(str(x), quote=True)
    image = base64.b64encode(Path(logo).read_bytes()).decode("ascii")
    total = int(round(result["seconds"]))
    duration = f"{total//60} min {total%60} sec"
    stats = [
        ("Net typing speed", f"{result['net_wpm']:.1f} WPM"),
        ("Gross speed", f"{result['gross_wpm']:.1f} WPM"),
        ("Word accuracy", f"{result['accuracy']:.1f}%"),
        ("Errors", result["errors"]),
        ("Dictation speed", str(result.get("dictation_wpm", 30)) + " spoken WPM"),
        ("Duration", duration),
    ]
    if result.get("passage_label"):
        stats.insert(4, ("Passage", result["passage_label"]))
    cells = "".join(
        '<div class="stat"><span class="k">' + e(k) + "</span><span class=\"v\">" + e(v) + "</span></div>"
        for k, v in stats
    )
    content = (
        """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Certificate of Typing Assessment</title><style>
body{font:16px/1.5 Georgia,"Nirmala UI",serif;color:#182c38;background:#eef1f2;margin:0;padding:28px}
.controls{max-width:860px;margin:0 auto 18px;font:15px Arial,sans-serif}.controls p{margin:6px 0}
button{padding:10px 20px;font:inherit;cursor:pointer}button:focus{outline:3px solid #2412a2;outline-offset:3px}
.sheet{max-width:860px;margin:auto;background:#fffefb;padding:16px;box-shadow:0 2px 14px rgba(0,0,0,.18)}
.frame{border:2px solid #17645d;padding:7px}.inner{border:1px solid #b9a86a;padding:34px 34px;text-align:center}
img{width:82px;height:auto;object-fit:contain}
.org{font:bold 23px Arial,sans-serif;letter-spacing:2px;margin:14px 0 2px;color:#2412a2}.web{font:13px Arial,sans-serif;color:#5a627a;margin:0 0 18px}
h1{font-size:32px;font-weight:normal;letter-spacing:1px;margin:6px 0 4px;color:#1c2440}
.rule{width:120px;border-top:2px solid #b9a86a;margin:14px auto}
.pre{font:15px Arial,sans-serif;color:#5a627a;margin:18px 0 4px}
.name{overflow-wrap:anywhere;font-size:34px;font-weight:bold;margin:4px 0 10px;color:#141b33}
.done{font-size:17px;max-width:560px;margin:0 auto}
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:14px 24px;max-width:620px;margin:26px auto 8px}
.stat{border-top:1px solid #d8cfae;padding-top:6px}.k{display:block;font:12px Arial,sans-serif;color:#5a627a;letter-spacing:.5px}.v{display:block;font-size:17px;font-weight:bold;margin-top:2px}
.sig{display:flex;justify-content:space-between;align-items:flex-end;max-width:620px;margin:32px auto 0;font:14px Arial,sans-serif;text-align:center}
.sig .line{width:260px;border-top:1.5px solid #1c2440;padding-top:6px}.sig .who{font-weight:bold}.sig .what{color:#5a627a;font-size:12.5px}
.cid{font:11.5px Arial,sans-serif;color:#5a627a;margin-top:26px}
.foot{font:11.5px Arial,sans-serif;color:#5a627a;margin-top:4px}
@media(max-width:560px){body{padding:8px}.inner{padding:24px 14px}.stats{grid-template-columns:1fr 1fr}.name{font-size:26px}h1{font-size:23px}.sig{flex-direction:column;gap:22px;align-items:center}}
@page{size:A4;margin:12mm}
@media print{body{background:white;padding:0;font-size:14px}.controls{display:none}.sheet{box-shadow:none;max-width:none;break-inside:avoid}.inner{padding:26px 24px}.stats{margin:20px auto 8px}.sig{margin-top:28px}h1{font-size:29px}.name{font-size:30px}}
@media(forced-colors:active){.frame,.inner,.stat,.sig .line{border-color:CanvasText}}
</style></head><body>
<div class="controls"><p><button onclick="window.print()">Print or save as PDF</button></p>
<p>For a clean PDF, choose Save as PDF in the browser Print dialog and turn Headers and footers OFF (often under More settings), so the browser does not add the title, address, date or page numbers.</p></div>
<div class="sheet"><div class="frame"><div class="inner">
<img alt="Accessible Tantra logo" src="data:image/png;base64,"""
        + image
        + """">
<p class="org">ACCESSIBLE TANTRA</p><p class="web">accesstantra.com</p>
<div class="rule"></div>
<h1>Certificate of Typing Assessment</h1>
<div class="rule"></div>
<p class="pre">This is to certify that</p>
<p class="name">"""
        + e(result["name"])
        + """</p>
<p class="done">has completed a typing assessment, achieving a net typing speed of <b>"""
        + e(f"{result['net_wpm']:.1f}")
        + """ WPM</b> with <b>"""
        + e(f"{result['accuracy']:.1f}")
        + """%</b> word accuracy in """
        + e(duration)
        + """.</p>
<div class="stats">"""
        + cells
        + """</div>
<div class="sig"><div class="line"><span class="who">Accessible Tantra</span><br><span class="what">Issuing organisation</span></div>
<div class="line"><span class="who">"""
        + e(issued.strftime("%d %B %Y at %H:%M:%S %Z (UTC%z)"))
        + """</span><br><span class="what">Date and time of issue</span></div></div>
<p class="foot">Typing speed uses five characters, including spaces, as one word. Net speed subtracts one word per error per minute from gross speed. Word accuracy compares the typed text with the dictated passage.</p>
</div></div></div>
</body></html>"""
    )
    path.write_text(content, encoding="utf-8")
    return path
