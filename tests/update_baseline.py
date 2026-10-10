"""回帰テストの基準（tests/baseline/）を作り直す。

使うのは、回帰テストが落ちて「変化を確認し、受け入れる」と判断したときだけ。
実行：  .venv\\Scripts\\python.exe tests\\update_baseline.py
更新した基準はコミットし、PR に「何が変わり、なぜ受け入れたか」を書く。
"""

import json
import sys
from importlib.metadata import version
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image  # noqa: E402

import processor as p  # noqa: E402
from test_regression import BASELINE_DIR, CASES, bbox, load_sample, predict_alpha  # noqa: E402


def main() -> None:
    BASELINE_DIR.mkdir(exist_ok=True)
    data = {
        "model": p.MODEL_DEFAULT,
        "versions": {pkg: version(pkg) for pkg in ("rembg", "onnxruntime", "pillow", "numpy")},
        "cases": {},
    }
    for name, solid in CASES.items():
        alpha = predict_alpha(solid)
        Image.fromarray(alpha).save(BASELINE_DIR / f"sample_{name}.png")
        data["cases"][name] = {"solid_mask": solid, "bbox": list(bbox(alpha))}

    out, _ = p.process_image(load_sample(), p.Options())
    data["pipeline_default_size"] = list(out.size)

    (BASELINE_DIR / "baseline.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
