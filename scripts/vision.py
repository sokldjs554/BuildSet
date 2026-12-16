"""Small, explicit field audit. Regions are annotated, not predicted."""

import json, os, re, time, resource
from pathlib import Path
import torch, pypdfium2 as pdf
from transformers import AutoProcessor, AutoModelForVision2Seq
from buildset.documents import page_region

root = Path(os.getenv("RAW", "raw"))
weights = "raw/models/vision"
torch.set_num_threads(3)
proc = AutoProcessor.from_pretrained(weights, local_files_only=True)
proc.image_processor.do_image_splitting = False
proc.image_processor.size = {"longest_edge": 512}
model = AutoModelForVision2Seq.from_pretrained(
    weights, local_files_only=True, dtype=torch.float32
).eval()
cases = [
    ("z1", 58, (70, 150, 538, 184), "absolute maximum supply voltage", "2.5"),
    ("z1", 58, (70, 444, 540, 475), "upper supply voltage", "1.95"),
    ("g3", 17, (49, 341, 556, 361), "pullup resistance in kOhm", "50"),
]


def read(im, prompt):
    messages = [
        {
            "role": "user",
            "content": [{"type": "image"}, {"type": "text", "text": prompt}],
        }
    ]
    inputs = proc(
        text=proc.apply_chat_template(messages, add_generation_prompt=True),
        images=[im],
        return_tensors="pt",
    )
    with torch.inference_mode():
        out = model.generate(**inputs, max_new_tokens=32, do_sample=False)
    return proc.batch_decode(
        out[:, inputs.input_ids.shape[-1] :], skip_special_tokens=True
    )[0]


rows = []
for file, n, box, key, gold in cases:
    doc = pdf.PdfDocument(root / file)
    image = doc[n - 1].render(scale=3).to_pil().copy()
    crop = image.crop(tuple(int(x * 3) for x in box))
    b = page_region((root / file).read_bytes(), n, gold)["boxes"]
    target = min(b, key=lambda a: abs(a[1] - box[1]))
    x, y, u, v = target
    tight = (x - 7, y - 5, u + 10, v + 5)
    cell = image.crop(tuple(int(c * 3) for c in tight))
    doc.close()
    for m, fn in [
        (
            "ocr_cell_oracle",
            lambda: page_region((root / file).read_bytes(), n, ocr=True, crop=tight)[
                "ocr"
            ],
        ),
        (
            "vlm_cell_oracle",
            lambda: read(cell, "What number is written here? Answer with digits only."),
        ),
        (
            "ocr_page",
            lambda: page_region((root / file).read_bytes(), n, ocr=True)["ocr"],
        ),
        (
            "ocr_row",
            lambda: page_region((root / file).read_bytes(), n, ocr=True, crop=box)[
                "ocr"
            ],
        ),
        (
            "vlm_row",
            lambda: read(
                crop, "Read the " + key + " in this image. Return just the number."
            ),
        ),
        (
            "vlm_retry",
            lambda: read(crop, "Transcribe every character in this table row."),
        ),
    ]:
        t = time.perf_counter()
        text = fn().strip()
        match = re.search(r"(?<![\d.])" + re.escape(gold) + r"(?!\d)", text)
        rows.append(
            dict(
                doc=file,
                page=n,
                box=tight if "oracle" in m else box,
                field=key,
                gold=gold,
                method=m,
                detected=bool(match),
                seconds=round(time.perf_counter() - t, 4),
                excerpt=(
                    text
                    if len(text) < 165
                    else (
                        text[max(match.start() - 35, 0) : match.end() + 35]
                        if match
                        else "not found"
                    )
                ),
            )
        )
        print(rows[-1], flush=True)
        Path("reports/vision.json").write_text(
            json.dumps(
                dict(
                    cpu_threads=3,
                    peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    rows=rows,
                ),
                indent=2,
                ensure_ascii=False,
            )
        )
