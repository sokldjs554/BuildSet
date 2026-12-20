"""Replay the cell render study in a browser with only local file requests."""

import json
import os
import shutil
from itertools import product
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright
from scripts.deep_inputs import source
from scripts.prepare import raw

GRID = list(product([4, 3, 5, 6], [0.5, 1, 1.5, 2, 2.5, 3, 4, 5]))


def study(white=False, ink=False):
    module = Path("web/cells.mjs").read_text()
    start = module.index("async function render(")
    end = module.index(" const [x,y,r,b]", start)
    module = (
        module[:start] + "async function render(pg,box,scale,pad){\n" + module[end:]
    )
    config = GRID
    if ink:
        config = list(product([4, 6], [2, 2.5], [96, 160, 224], [0, 1]))
        module = module.replace("box,scale,pad){", "box,scale,pad,threshold,grow){")
        module = module.replace(
            " const blob=",
            Path("scripts/ink.mjs")
            .read_text()
            .split("// END")[0]
            .replace("export ", "")
            + " thicken(ctx,width,height,threshold,grow)\n const blob=",
        )
    if white:
        config = list(product([4, 6], [2, 2.5], [4, 8, 12, 16, 20, 24]))
        module = module.replace("box,scale,pad){", "box,scale,pad,border){")
        module = module.replace(
            " const blob=",
            """ const original=ctx.getImageData(0,0,width,height)
 canvas.width+=2*border
 canvas.height+=2*border
 ctx.fillStyle='white'
 ctx.fillRect(0,0,canvas.width,canvas.height)
 ctx.putImageData(original,border,border)
 const blob=""",
        )
    module = module.replace(
        "for(const [,box] of cells)images.push(await render(pg,box))",
        f"for(const args of {json.dumps(config)})for(const [,box] of cells)images.push(await render(pg,box,...args))",
    )
    module = module.replace(
        "if(!Array.isArray(texts)", "globalThis.grid=texts;if(!Array.isArray(texts)"
    )
    cases = json.loads(Path("reports/deep/layout.json").read_text()) + [
        dict(doc="z1", page=58, gold=["1.95"])
    ]
    rows = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()

        def serve(route):
            req = route.request
            u = urlsplit(req.url)
            assert u.hostname == "testserver" and req.method == "GET"
            if u.path == "/":
                route.fulfill(body='<input type="file">', content_type="text/html")
            elif u.path == "/cells.mjs":
                route.fulfill(body=module, content_type="text/javascript")
            else:
                file = Path("web") / Path(u.path).name
                route.fulfill(
                    path=file,
                    content_type="text/javascript"
                    if file.suffix in (".js", ".mjs")
                    else "application/octet-stream",
                )

        page.route("**/*", serve)
        page.goto("https://testserver/")
        for case in cases:
            doc, gold = case["doc"], case["gold"]
            f = (
                source(doc + ".pdf")
                if doc != "z1"
                else Path(os.getenv("RAW", "raw")) / "z1"
            )
            if doc == "z1":
                raw("z1")
            page.set_input_files("input", f)
            values = page.evaluate(
                """async p=>{
              globalThis.grid=null
              const {readPDF}=await import('./ratings.mjs')
              await readPDF(document.querySelector('input').files[0],p,2.2,0)
              return globalThis.grid
            }""",
                case["page"],
            )
            if gold == "review":
                assert values is None
                continue
            assert len(values) == len(config) * len(gold)
            rows.append([doc, gold, values])
        browser.close()
    results = []
    for i, params in enumerate(config):
        errors = {}
        for doc, gold, ans in rows:
            cells = ans[i * len(gold) : (i + 1) * len(gold)]
            if cells != gold:
                errors[doc] = cells
        results.append(
            dict(
                zip(
                    ["scale", "pad", "threshold", "grow"]
                    if ink
                    else ["scale", "pad", "border"],
                    params,
                ),
                errors=errors,
            )
        )
    return dict(results=results, readings=rows)


if __name__ == "__main__":
    import sys

    print(json.dumps(study("--white" in sys.argv, "--ink" in sys.argv), indent=1))
