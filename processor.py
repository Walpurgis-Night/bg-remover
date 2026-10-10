"""画像処理ロジック層。

Gradio に一切依存しない純粋な処理だけをここに置く。
UI を起動しなくても、この層だけで挙動を検証できるようにするため。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from PIL import Image

# --- 定数 -------------------------------------------------------------

# 正方形に整形するときの出力サイズ（px）
SQUARE_SIZE = 1200

# 背景の出力形式
BG_TRANSPARENT = "透明（PNG）"
BG_WHITE = "白背景"

# 利用できる rembg モデル
# 実写真18枚の比較で u2net が10勝0敗（残りは同等か両方失敗）だったため u2net を既定にした。
# isnet はパッケージ品で「中身だけ抜いて箱を捨てる」傾向がある。詳細は _decisions_20261003.md
MODEL_DEFAULT = "u2net"
MODEL_ALT = "isnet-general-use"

# alpha_matting を有効にしたときの閾値（rembg の推奨値をそのまま使う）
_MATTING_FG_THRESHOLD = 240
_MATTING_BG_THRESHOLD = 10
_MATTING_ERODE_SIZE = 10

# モデルのセッションはロードが重いので、モデル名ごとに使い回す。
# 毎回 new_session() するとモデルを読み直して極端に遅くなる。
_SESSION_CACHE: dict[str, Any] = {}


@dataclass(frozen=True)
class Options:
    """1回の処理に適用する設定一式。"""

    background: str = BG_WHITE
    model: str = MODEL_DEFAULT
    square: bool = False
    margin_ratio: float = 0.05  # 0.0〜0.15
    alpha_matting: bool = False
    # 半透明を抑える（rembg の post_process_mask）。
    # 商品の内側が半透明と判定されると、白背景に混ざって褪せて見えるため既定でON。
    solid_mask: bool = True


# --- rembg セッション --------------------------------------------------


def get_session(model_name: str):
    """モデル名に対応する rembg セッションを返す（初回のみ生成）。

    初回はモデルファイル（数十〜数百MB）を自動ダウンロードするため
    ネット接続と時間が必要。2回目以降はローカルキャッシュを使う。
    """
    if model_name not in _SESSION_CACHE:
        from rembg import new_session  # 起動を速くするため遅延 import

        _SESSION_CACHE[model_name] = new_session(model_name)
    return _SESSION_CACHE[model_name]


# --- 個々の処理ステップ（すべて純粋関数） -------------------------------


def remove_background(
    image: Image.Image, session, alpha_matting: bool, solid_mask: bool = False
) -> Image.Image:
    """背景を除去し、背景が透明な RGBA 画像を返す。

    solid_mask=True のとき、マスクを「残す／消す」の2値に整える。
    半透明が無くなる代わりに、毛や布の縁など柔らかい輪郭はギザつく。
    """
    from rembg import remove  # 遅延 import

    result = remove(
        image,
        session=session,
        post_process_mask=solid_mask,
        alpha_matting=alpha_matting,
        alpha_matting_foreground_threshold=_MATTING_FG_THRESHOLD,
        alpha_matting_background_threshold=_MATTING_BG_THRESHOLD,
        alpha_matting_erode_size=_MATTING_ERODE_SIZE,
    )
    return result.convert("RGBA")


def crop_to_subject(image: Image.Image) -> tuple[Image.Image, bool]:
    """被写体の外接矩形で切り出す。

    戻り値の2番目は「被写体を検出できたか」。
    アルファが全面0（＝何も残らなかった）のときは切り出さず元画像を返す。
    """
    bbox = image.getchannel("A").getbbox()
    if bbox is None:
        return image, False
    return image.crop(bbox), True


def add_margin(image: Image.Image, ratio: float) -> Image.Image:
    """被写体の周囲に余白を追加する（余白は透明）。

    余白幅は長辺を基準にするので、上下左右すべて同じ px 幅になる。
    """
    if ratio <= 0:
        return image

    width, height = image.size
    pad = int(round(max(width, height) * ratio))
    if pad <= 0:
        return image

    canvas = Image.new("RGBA", (width + pad * 2, height + pad * 2), (0, 0, 0, 0))
    canvas.paste(image, (pad, pad))
    return canvas


def to_square(image: Image.Image, size: int = SQUARE_SIZE) -> Image.Image:
    """長辺に合わせた正方形キャンバスの中央に配置し、size×size に縮小する。"""
    width, height = image.size
    side = max(width, height)

    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    canvas.paste(image, ((side - width) // 2, (side - height) // 2))

    if side != size:
        canvas = canvas.resize((size, size), Image.LANCZOS)
    return canvas


def apply_background(image: Image.Image, background: str) -> Image.Image:
    """背景の出力形式を適用する。

    白背景なら純白(#FFFFFF)に合成して RGB 化、透明ならそのまま RGBA を返す。
    """
    if background == BG_WHITE:
        canvas = Image.new("RGB", image.size, (255, 255, 255))
        canvas.paste(image, mask=image.getchannel("A"))
        return canvas
    return image


# --- 全体を通す処理 ----------------------------------------------------


def process_image(image: Image.Image, options: Options) -> tuple[Image.Image, str | None]:
    """1枚を最後まで処理する。

    戻り値は (処理後の画像, 警告メッセージ or None)。
    """
    warning: str | None = None

    session = get_session(options.model)
    result = remove_background(
        image, session, options.alpha_matting, options.solid_mask
    )

    result, found = crop_to_subject(result)
    if not found:
        warning = "被写体を検出できませんでした（背景と判定され、何も残りませんでした）"

    result = add_margin(result, options.margin_ratio)

    if options.square:
        result = to_square(result)

    return apply_background(result, options.background), warning


def output_filename(source_path: str) -> str:
    """出力ファイル名を `元のファイル名_removed.png` の形で作る。"""
    import os

    stem = os.path.splitext(os.path.basename(source_path))[0]
    return f"{stem}_removed.png"
