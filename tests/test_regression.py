"""背景除去の回帰テスト（rembg の u2net で実際に推論する）。

目的は2つ。
1. 正解との一致（RT-01, RT-02）：合成画像 sample.jpg は背景が単色なので、
   「背景色と違う画素＝商品」という正解マスクを機械的に作れる。精度の絶対的な下限を見る。
2. 基準との一致（RT-03〜RT-05）：前回承認した出力（tests/baseline/）と比べる。
   rembg・onnxruntime・モデルが更新されて結果が変わったら、良くなった場合でも落とす。
   変化を人が見て、受け入れるなら tests/update_baseline.py で基準を更新する。

初回はモデル（約170MB）をダウンロードする。
"""

import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

import processor as p

pytestmark = pytest.mark.model

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "sample.jpg"
BASELINE_DIR = Path(__file__).resolve().parent / "baseline"
ARTIFACT_DIR = Path(__file__).resolve().parent / "_artifacts"

# 判定基準。根拠は docs/test-design.md「回帰テストの合格基準」
GROUND_TRUTH_IOU_MIN = 0.97
BASELINE_IOU_MIN = 0.995
BASELINE_BBOX_TOLERANCE_PX = 3
SOFT_MASK_MEAN_DIFF_MAX = 2.0  # 0〜255 の平均絶対差

CASES = {
    "solid": True,  # 半透明を抑える ON（初期設定）
    "soft": False,  # 半透明を抑える OFF
}


def load_sample() -> Image.Image:
    return Image.open(SAMPLE).convert("RGB")


def ground_truth_mask(img: Image.Image) -> np.ndarray:
    """左上の画素を背景色とみなし、それと色が離れた画素を商品とする。"""
    a = np.asarray(img).astype(int)
    return np.abs(a - a[5, 5]).sum(axis=2) > 30


def predict_alpha(solid: bool) -> np.ndarray:
    result = p.remove_background(load_sample(), p.get_session(p.MODEL_DEFAULT), False, solid)
    return np.asarray(result.getchannel("A"))


def iou(a: np.ndarray, b: np.ndarray) -> float:
    return float((a & b).sum() / (a | b).sum())


def bbox(alpha: np.ndarray):
    return Image.fromarray(alpha).getbbox()


def save_artifact(name: str, alpha: np.ndarray) -> None:
    """失敗時の調査用に、今回の出力マスクを残す（CI ではアーティファクトとして保存）。"""
    ARTIFACT_DIR.mkdir(exist_ok=True)
    Image.fromarray(alpha).save(ARTIFACT_DIR / f"{name}_actual.png")


@pytest.fixture(scope="module")
def baseline():
    return json.loads((BASELINE_DIR / "baseline.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def alphas():
    return {name: predict_alpha(solid) for name, solid in CASES.items()}


@pytest.mark.parametrize("name", CASES)
def test_rt01_02_matches_ground_truth(name, alphas):
    score = iou(alphas[name] > 127, ground_truth_mask(load_sample()))
    if score < GROUND_TRUTH_IOU_MIN:
        save_artifact(name, alphas[name])
    assert score >= GROUND_TRUTH_IOU_MIN, f"正解とのIoU {score:.4f}"


@pytest.mark.parametrize("name", CASES)
def test_rt03_04_matches_baseline(name, alphas, baseline):
    actual = alphas[name]
    expected = np.asarray(Image.open(BASELINE_DIR / f"sample_{name}.png"))
    score = iou(actual > 127, expected > 127)
    got_bbox = bbox(actual)
    want_bbox = tuple(baseline["cases"][name]["bbox"])
    bbox_gap = max(abs(g - w) for g, w in zip(got_bbox, want_bbox))
    mean_diff = float(np.abs(actual.astype(int) - expected.astype(int)).mean())

    ok = score >= BASELINE_IOU_MIN and bbox_gap <= BASELINE_BBOX_TOLERANCE_PX
    if name == "soft":
        ok = ok and mean_diff <= SOFT_MASK_MEAN_DIFF_MAX
    if not ok:
        save_artifact(name, actual)
    assert ok, (
        f"基準から変化：IoU {score:.4f}／外接矩形のずれ {bbox_gap}px／"
        f"平均差 {mean_diff:.2f}（基準作成時の部品：{baseline['versions']}）"
    )


def test_rt05_default_pipeline_output_size(baseline):
    out, warning = p.process_image(load_sample(), p.Options())
    want_w, want_h = baseline["pipeline_default_size"]
    assert warning is None
    assert out.mode == "RGB"
    assert abs(out.size[0] - want_w) <= BASELINE_BBOX_TOLERANCE_PX * 2
    assert abs(out.size[1] - want_h) <= BASELINE_BBOX_TOLERANCE_PX * 2
