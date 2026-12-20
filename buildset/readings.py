"""Compare observations of one source cell. No model vote or design approval."""

import base64
from contextlib import closing
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import subprocess
from threading import Lock

import pypdfium2 as pdf
from PIL import Image, ImageOps
from lab.reading import reconcile_readings
from .documents import LOCK

MODEL_LOCK = Lock()


def render_cell(payload, page, box):
    with LOCK, closing(pdf.PdfDocument(payload)) as document:
        sheet = document[page - 1]
        w, h = sheet.get_size()
        x, y, r, b = box
        if not (0 <= x < r <= w and 0 <= y < b <= h and w * h <= 2_000_000):
            raise ValueError("invalid cell")
        pix = sheet.render(scale=3, crop=(x, h - b, w - r, y))
        image = pix.to_pil().copy()
    out = BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def white_margin(png):
    """Add whitespace without including the next glyph in tightly printed units."""
    out = BytesIO()
    with Image.open(BytesIO(png)) as im:
        ImageOps.expand(im.convert("RGB"), border=10, fill="white").save(
            out, format="PNG"
        )
    return out.getvalue()


def read_ocr(png):
    return (
        subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", "eng", "--psm", "6"],
            input=png,
            capture_output=True,
            check=True,
            timeout=35,
        )
        .stdout.decode()
        .strip()
    )


@lru_cache(maxsize=1)
def _model(path):
    import torch
    from transformers import AutoProcessor, AutoModelForImageTextToText

    torch.set_num_threads(min(3, torch.get_num_threads()))
    proc = AutoProcessor.from_pretrained(path, local_files_only=True)
    proc.image_processor.do_image_splitting = False
    proc.image_processor.size = {"longest_edge": 512}
    model = AutoModelForImageTextToText.from_pretrained(
        path, local_files_only=True, dtype=torch.float32
    ).eval()
    return proc, model


def read_vlm(png, *, prompt=None):
    path = os.getenv("BUILDSET_VISION_DIR")
    if not path or not Path(path).is_dir():
        raise RuntimeError("local vision model disabled")
    import torch

    with MODEL_LOCK, Image.open(BytesIO(png)) as image:
        proc, model = _model(path)
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "image"},
                    {
                        "type": "text",
                        "text": prompt
                        or "Transcribe only the number exactly as printed. Preserve the sign and decimal point.",
                    },
                ],
            }
        ]
        batch = proc(
            text=proc.apply_chat_template(messages, add_generation_prompt=True),
            images=[image.convert("RGB")],
            return_tensors="pt",
        )
        with torch.inference_mode():
            tokens = model.generate(**batch, max_new_tokens=32, do_sample=False)
        return proc.batch_decode(
            tokens[:, batch.input_ids.shape[-1] :], skip_special_tokens=True
        )[0].strip()


def verify_max(payload, digest, obs, *, vlm=False):
    table = obs["vcc_table"]
    supplemental = obs.get("supply_candidate", {})
    if table["status"] != "candidate":
        if supplemental.get("status") == "candidate":
            for field, box_key, audit in (
                ("high", "cell", "readings"),
                ("low", "low_cell", "low_readings"),
            ):
                if not supplemental.get(box_key) or not supplemental.get(field):
                    supplemental["status"] = "reading_review"
                    continue
                box = supplemental[box_key]
                png = render_cell(payload, obs["page"], box)
                values, errors = _observations(png, supplemental[field], vlm)
                decision = reconcile_readings(values)
                supplemental[audit] = dict(
                    decision=decision,
                    values=values,
                    errors=errors,
                    source=dict(
                        document=digest,
                        page=obs["page"],
                        box=box,
                        image=sha256(png).hexdigest(),
                    ),
                )
                if decision != "accept":
                    supplemental["status"] = "reading_review"
        return
    row = next(r for r in table["rows"] if r["kind"] == "operating")
    x, y, r, b = row["max_box"]
    w, h = obs["size"]
    box = [max(0, x - 7), max(0, y - 5), min(w, r + 7), min(h, b + 5)]
    png = render_cell(payload, obs["page"], box)
    source = dict(
        document=digest,
        page=obs["page"],
        box=box,
        field="VCC.operating.MAX",
        unit=row.get("printed_unit", row["unit"]),
        image=sha256(png).hexdigest(),
    )
    values, errors = _observations(png, row["max_text"], vlm)
    decision = reconcile_readings(values)
    table["readings"] = dict(
        decision=decision,
        values=values,
        errors=errors,
        source=source,
        preview=base64.b64encode(png).decode("ascii"),
    )
    if decision != "accept":
        table["status"] = "reading_review"
        table["operating_max_v"] = None
        table.pop("comparison", None)


def _observations(png, native, vlm):
    values = {"native": native}
    errors = {}
    readers = {"ocr": read_ocr}
    if vlm:
        readers["vlm"] = read_vlm
    for name, reader in readers.items():
        try:
            values[name] = reader(png)
        except subprocess.TimeoutExpired:
            errors[name] = "timeout"
            values[name] = None
        except (
            OSError,
            ImportError,
            RuntimeError,
            ValueError,
            subprocess.SubprocessError,
        ):
            errors[name] = "unavailable"
            values[name] = None
    return values, errors
