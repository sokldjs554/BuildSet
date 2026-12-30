"""Read published TPS62065 EVM scope figures, without redistributing the guide."""

import hashlib, json, sys
from pathlib import Path
import fitz
import numpy as np

URL = "https://www.ti.com/lit/ug/slvu364/slvu364.pdf"
SHA = "97dbacdac547a484c529dff865bfdfa9963cb9fb2b43030c54aac7915777e399"


def analyze(file):
    if hashlib.sha256(file.read_bytes()).hexdigest() != SHA:
        raise ValueError("figure calibration requires the pinned document")
    with fitz.open(file) as doc:
        if "TPS62065DSG" not in doc[17].get_text():
            raise ValueError("unexpected BOM")
        img = doc[9].get_pixmap(matrix=fitz.Matrix(5, 5))
    # Normalized plot coordinates on a 975-unit tall page. Ten horizontal divisions.
    scale = img.height / 975
    a = np.frombuffer(img.samples, dtype=np.uint8).reshape(img.height, img.width, 3)
    out = []
    for fig, y1, y2, div_us, ma in [(8, 237, 259, 4, 20), (9, 494, 518, 0.1, 500)]:
        x = a[
            round(y1 * scale) : round(y2 * scale),
            round(264 * scale) : round(537 * scale),
        ].astype(float)
        blue = (x[:, :, 2] - x[:, :, 0] > 45) & (x[:, :, 1] - x[:, :, 0] < 40)
        col = np.where(blue.any(axis=0))[0]
        runs = [
            r for r in np.split(col, np.where(np.diff(col) > 3)[0] + 1) if len(r) > 3
        ]
        # PFM plot shows low plateaus in this crop. Use rising edges at their ends.
        # PWM plot shows high plateaus. Use rising edges at their starts.
        if fig == 8 and runs[-1][-1] >= x.shape[1] - 3:
            runs.pop()  # clipped at right edge
        edges = [float(r[-1] if fig == 8 else r[0]) for r in runs]
        period_us = np.diff(edges) * 10 * div_us / x.shape[1]
        if len(period_us) < 2 or np.ptp(period_us) > 0.08 * np.mean(period_us):
            raise ValueError("ambiguous switch transitions")
        out.append(
            dict(
                figure=fig,
                load_mA=ma,
                us_per_div=div_us,
                plot_width_px=x.shape[1],
                transition_px=edges,
                period_us=period_us.tolist(),
                estimated_kHz=1000 / float(np.mean(period_us)),
            )
        )
    return dict(
        document=URL,
        sha256=SHA,
        board="TPS62065-67EVM-347",
        source="TI published scope screenshots, p.10. U10 BOM p.18",
        rows=out,
    )


if __name__ == "__main__":
    print(json.dumps(analyze(Path(sys.argv[1])), indent=2))
