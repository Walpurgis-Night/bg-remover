"""processor.py の純粋関数のユニットテスト。

rembg のモデルは使わない（推論部分はモックで差し替える）ので、数秒で終わる。
テストケースID（UT-xx）は docs/test-cases.md と対応している。
"""

import sys

import pytest
from PIL import Image

import processor as p


def rgba(size, color=(255, 0, 0, 255)):
    return Image.new("RGBA", size, color)


def subject_on_transparent(canvas_size, box):
    """透明なキャンバスの box 範囲だけ不透明な赤にした画像を作る。"""
    img = rgba(canvas_size, (0, 0, 0, 0))
    img.paste(rgba((box[2] - box[0], box[3] - box[1])), box[:2])
    return img


# --- 初期設定（社長承認済みの仕様） ------------------------------------


def test_ut01_options_defaults():
    o = p.Options()
    assert o.background == p.BG_WHITE
    assert o.model == "u2net"
    assert o.square is False
    assert o.margin_ratio == 0.05
    assert o.alpha_matting is False
    assert o.solid_mask is True


# --- crop_to_subject ---------------------------------------------------


def test_ut02_crop_to_subject_cuts_to_bbox():
    img = subject_on_transparent((100, 80), (10, 20, 40, 60))
    out, found = p.crop_to_subject(img)
    assert found is True
    assert out.size == (30, 40)


def test_ut03_crop_to_subject_no_subject_returns_original():
    img = rgba((50, 50), (0, 0, 0, 0))
    out, found = p.crop_to_subject(img)
    assert found is False
    assert out is img


# --- add_margin --------------------------------------------------------


def test_ut04_add_margin_zero_returns_same_image():
    img = rgba((100, 50))
    assert p.add_margin(img, 0.0) is img


def test_ut05_add_margin_uses_long_side():
    # 長辺100 × 5% = 5px を上下左右に足す
    out = p.add_margin(rgba((100, 50)), 0.05)
    assert out.size == (110, 60)
    assert out.getpixel((0, 0))[3] == 0  # 余白は透明
    assert out.getpixel((5, 5)) == (255, 0, 0, 255)  # 元の画像は (5,5) から


def test_ut06_add_margin_rounding_to_zero_keeps_size():
    # 長辺10 × 1% = 0.1px → 0px に丸まり、余白なし
    img = rgba((10, 10))
    assert p.add_margin(img, 0.01) is img


def test_ut07_add_margin_upper_bound():
    # UI の上限 15%
    out = p.add_margin(rgba((200, 100)), 0.15)
    assert out.size == (260, 160)


# --- to_square ---------------------------------------------------------


@pytest.mark.parametrize(
    "size",
    [
        (200, 100),  # 長辺 200 < 1200 → 拡大
        (1200, 400),  # 長辺 1200 ちょうど → 拡大も縮小もしない
        (1080, 1920),  # 縦長、長辺 1920 > 1200 → 縮小
    ],
)
def test_ut08_to_square_resizes_to_1200(size):
    out = p.to_square(rgba(size))
    assert out.size == (p.SQUARE_SIZE, p.SQUARE_SIZE)


def test_ut09_to_square_centers_subject():
    out = p.to_square(rgba((300, 100)), size=300)
    assert out.getpixel((150, 0))[3] == 0  # 上の余白は透明
    assert out.getpixel((150, 150))[3] == 255  # 中央は被写体


# --- apply_background --------------------------------------------------


def test_ut10_apply_background_white_fills_transparent():
    img = rgba((3, 1), (0, 0, 0, 0))
    img.putpixel((1, 0), (255, 0, 0, 255))
    img.putpixel((2, 0), (255, 0, 0, 128))
    out = p.apply_background(img, p.BG_WHITE)
    assert out.mode == "RGB"
    assert out.getpixel((0, 0)) == (255, 255, 255)
    assert out.getpixel((1, 0)) == (255, 0, 0)
    # 半透明：255×128/255 + 255×127/255 → (255, 127, 127)。Pillow の整数計算の丸めで ±1
    for got, want in zip(out.getpixel((2, 0)), (255, 127, 127)):
        assert abs(got - want) <= 1


def test_ut11_apply_background_transparent_keeps_rgba():
    img = rgba((2, 2), (0, 0, 0, 0))
    out = p.apply_background(img, p.BG_TRANSPARENT)
    assert out.mode == "RGBA"
    assert out is img


# --- output_filename ---------------------------------------------------


@pytest.mark.parametrize(
    "src, expected",
    [
        ("IMG_0001.jpg", "IMG_0001_removed.png"),
        ("photos/IMG_0001.JPEG", "IMG_0001_removed.png"),
        ("a.b.c.png", "a.b.c_removed.png"),  # 拡張子は最後の . だけ
        ("商品写真.webp", "商品写真_removed.png"),
    ],
)
def test_ut12_output_filename(src, expected):
    assert p.output_filename(src) == expected


@pytest.mark.skipif(sys.platform != "win32", reason="Windows のパス区切りは Windows でのみ解釈される")
def test_ut13_output_filename_windows_path():
    assert p.output_filename(r"C:\photos\IMG_0001.jpg") == "IMG_0001_removed.png"


# --- process_image（推論はモックに差し替え） ------------------------------


@pytest.fixture
def fake_rembg(monkeypatch):
    """rembg の推論を差し替える。返す画像はテストごとに result に入れる。"""
    state = {"result": None, "calls": []}

    def fake_remove(image, session, alpha_matting, solid_mask=False):
        state["calls"].append({"alpha_matting": alpha_matting, "solid_mask": solid_mask})
        return state["result"]

    monkeypatch.setattr(p, "get_session", lambda name: object())
    monkeypatch.setattr(p, "remove_background", fake_remove)
    return state


def test_ut14_process_image_no_subject_warns(fake_rembg):
    fake_rembg["result"] = rgba((40, 30), (0, 0, 0, 0))
    out, warning = p.process_image(rgba((40, 30)), p.Options())
    assert warning is not None and "被写体を検出できませんでした" in warning
    assert out.mode == "RGB"


def test_ut15_process_image_default_pipeline(fake_rembg):
    fake_rembg["result"] = subject_on_transparent((200, 200), (50, 50, 150, 100))
    out, warning = p.process_image(rgba((200, 200)), p.Options())
    assert warning is None
    # 100×50 に切り出し → 長辺100 × 5% = 5px の余白 → 110×60、白背景で RGB
    assert out.size == (110, 60)
    assert out.mode == "RGB"
    assert out.getpixel((0, 0)) == (255, 255, 255)
    # 初期設定では「半透明を抑える」が rembg に渡る
    assert fake_rembg["calls"] == [{"alpha_matting": False, "solid_mask": True}]


def test_ut16_process_image_square_transparent(fake_rembg):
    fake_rembg["result"] = subject_on_transparent((200, 200), (50, 50, 150, 100))
    opts = p.Options(background=p.BG_TRANSPARENT, square=True, solid_mask=False)
    out, _ = p.process_image(rgba((200, 200)), opts)
    assert out.size == (p.SQUARE_SIZE, p.SQUARE_SIZE)
    assert out.mode == "RGBA"
    assert fake_rembg["calls"][0]["solid_mask"] is False


# --- get_session -------------------------------------------------------


def test_ut17_get_session_is_cached(monkeypatch):
    import rembg

    created = []
    monkeypatch.setattr(rembg, "new_session", lambda name: created.append(name) or name)
    monkeypatch.setattr(p, "_SESSION_CACHE", {})
    p.get_session("u2net")
    p.get_session("u2net")
    p.get_session("isnet-general-use")
    assert created == ["u2net", "isnet-general-use"]
