"""フリマ出品用・背景除去ツール（ローカル実行）。

起動:  python app.py
ブラウザで http://127.0.0.1:7860 が自動で開く。
"""

from __future__ import annotations

import os
import tempfile
import traceback
import zipfile
from datetime import datetime

import gradio as gr
from PIL import Image, ImageOps

import processor
from processor import (
    BG_TRANSPARENT,
    BG_WHITE,
    MODEL_ALT,
    MODEL_DEFAULT,
    Options,
)

# 処理結果の自動保存先
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")

# 受け付ける拡張子
ALLOWED_EXTENSIONS = (".jpg", ".jpeg", ".png")

NOTICE = """\
### フリマ出品用・背景除去ツール

商品写真の背景をまとめて除去します。処理はすべてこのPCの中で完結します。

> **初回起動時のみ、背景除去モデルを自動ダウンロードします**（数十〜数百MB／ネット接続が必要）。
> 最初の1枚だけ数分かかることがあります。進捗はこのアプリを起動したターミナルに表示されます。
> 2回目以降はダウンロードなしで動きます。
"""


def _split_by_extension(files: list[str] | None) -> tuple[list[str], list[str]]:
    """投入ファイルを「対応する形式」と「対応しない形式」に分ける。

    対応しないものを黙って捨てると、利用者には何も起きなかったように見えるため、
    呼び出し側でエラー一覧に出せるように分けて返す。
    """
    if not files:
        return [], []
    supported = [f for f in files if f.lower().endswith(ALLOWED_EXTENSIONS)]
    unsupported = [f for f in files if not f.lower().endswith(ALLOWED_EXTENSIONS)]
    return supported, unsupported


def _load_thumbnails(files: list[str] | None) -> list[str]:
    """投入直後のサムネイル一覧に出すファイル（対応形式のみ）。"""
    return _split_by_extension(files)[0]


def _unique_destination(directory: str, filename: str, used: set[str]) -> str:
    """同一実行内で出力先が衝突しないようにパスを決める。

    別フォルダにある同名ファイル（IMG_0001.jpg が2つ等）を同時に投入したときに、
    2枚目が1枚目を上書きしてしまうのを防ぐ。衝突したら _2, _3 … を付ける。
    （実行をまたいだ上書きは仕様どおり許容する）
    """
    stem, ext = os.path.splitext(filename)
    candidate = filename
    counter = 2
    while candidate in used:
        candidate = f"{stem}_{counter}{ext}"
        counter += 1
    used.add(candidate)
    return os.path.join(directory, candidate)


def _make_zip(saved_paths: list[str]) -> str | None:
    """処理済みPNGをまとめたZIPを一時フォルダに作り、そのパスを返す。"""
    if not saved_paths:
        return None

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    zip_path = os.path.join(tempfile.mkdtemp(), f"背景除去_{stamp}.zip")

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in saved_paths:
            zf.write(path, arcname=os.path.basename(path))
    return zip_path


def run(
    files: list[str] | None,
    background: str,
    model: str,
    square: bool,
    margin_percent: float,
    alpha_matting: bool,
    solid_mask: bool,
    progress=gr.Progress(),
):
    """投入された画像を1枚ずつ処理する。

    1枚失敗しても全体を止めず、そのファイルだけエラーとして記録して続行する。
    Gradio のジェネレータ出力を使い、1枚終わるごとに画面を更新する。
    """
    targets, unsupported = _split_by_extension(files)

    # 対応していない形式も、黙って捨てずにエラー一覧に出す
    errors: list[str] = [
        f"❌ {os.path.basename(f)}：対応していない形式です（JPG / JPEG / PNG のみ）"
        for f in unsupported
    ]

    if not targets:
        message = "**処理できる画像がありません。** JPG / JPEG / PNG を投入してください。"
        yield [], [], message, _format_errors(errors), None, None
        return

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    options = Options(
        background=background,
        model=model,
        square=bool(square),
        margin_ratio=float(margin_percent) / 100.0,
        alpha_matting=bool(alpha_matting),
        solid_mask=bool(solid_mask),
    )

    total = len(targets)
    results: list[tuple[str, str]] = []  # (保存先パス, 表示ラベル)
    saved_paths: list[str] = []
    used_names: set[str] = set()  # 同一実行内の出力ファイル名の衝突検出用

    # 最初の1枚に入る前に、モデル読み込み中であることを伝える
    preparing = "**モデルを準備中…**（初回はダウンロードのため時間がかかります）"
    yield targets, [], preparing, _format_errors(errors), None, None

    for index, source in enumerate(targets, start=1):
        name = os.path.basename(source)
        message = f"**{total}枚中 {index}枚目を処理中…** （{name}）"
        progress((index - 1) / total, desc=f"{total}枚中 {index}枚目")
        yield targets, [r[0] for r in results], message, _format_errors(errors), saved_paths or None, None

        try:
            with Image.open(source) as src:
                # スマホ写真は EXIF に向き情報を持つ。Pillow は自動適用しないので、
                # ここで正しい向きに直してから処理する（横倒し出力を防ぐ）。
                image = ImageOps.exif_transpose(src).convert("RGBA")

            processed, warning = processor.process_image(image, options)

            dest = _unique_destination(
                OUTPUT_DIR, processor.output_filename(source), used_names
            )
            processed.save(dest, "PNG")

            saved_paths.append(dest)
            results.append((dest, name))

            if warning:
                errors.append(f"⚠️ {name}：{warning}")

        except Exception as exc:  # noqa: BLE001 — 1枚の失敗で全体を止めないため
            errors.append(f"❌ {name}：{type(exc).__name__}: {exc}")
            traceback.print_exc()

    progress(1.0, desc="完了")

    zip_path = _make_zip(saved_paths)
    summary = f"**完了：{len(saved_paths)}枚 成功 / {total}枚中**"
    if errors:
        summary += f"　（{len(errors)}件の警告・エラーあり）"
    summary += f"\n\n保存先：`{OUTPUT_DIR}`"

    yield (
        targets,
        [r[0] for r in results],
        summary,
        _format_errors(errors),
        saved_paths or None,
        zip_path,
    )


def _format_errors(errors: list[str]) -> str:
    """警告・エラー一覧を Markdown にする（無ければ空文字）。"""
    if not errors:
        return ""
    lines = "\n".join(f"- {e}" for e in errors)
    return f"#### 警告・エラー\n{lines}"


def build_ui() -> gr.Blocks:
    """画面を組み立てる。"""
    with gr.Blocks(title="フリマ出品用・背景除去ツール") as demo:
        gr.Markdown(NOTICE)

        with gr.Row():
            # --- 左カラム：入力と設定 ---
            with gr.Column(scale=1):
                files = gr.File(
                    label="画像を投入（ドラッグ＆ドロップ・複数可）",
                    file_count="multiple",
                    file_types=list(ALLOWED_EXTENSIONS),
                    type="filepath",
                )

                background = gr.Radio(
                    label="背景の出力形式",
                    choices=[BG_TRANSPARENT, BG_WHITE],
                    value=BG_WHITE,
                )

                model = gr.Radio(
                    label="使用モデル",
                    choices=[
                        (f"{MODEL_DEFAULT}（推奨・速い）", MODEL_DEFAULT),
                        (f"{MODEL_ALT}（細部重視・中身だけ抜き出すことあり）", MODEL_ALT),
                    ],
                    value=MODEL_DEFAULT,
                    info="切り替えると、そのモデルの初回だけダウンロードが走ります。",
                )

                square = gr.Checkbox(
                    label="正方形に整形する",
                    value=False,
                    info="長辺に合わせた正方形にし、1200×1200px で出力します。余白は選択中の背景色で埋まります。",
                )

                margin = gr.Slider(
                    label="余白率（％）",
                    minimum=0,
                    maximum=15,
                    step=1,
                    value=5,
                    info="商品の周囲にあける余白。長辺に対する割合です。",
                )

                matting = gr.Checkbox(
                    label="輪郭を高精度にする（alpha matting）",
                    value=False,
                    info="髪の毛や布の縁がきれいになりますが、処理が数倍重くなります（1枚あたり数十秒かかることがあります）。",
                )

                solid = gr.Checkbox(
                    label="半透明を抑える（くっきり切り抜き）",
                    value=True,
                    info="商品が白っぽく褪せる・透けるときに有効です。毛・布の縁や透明なケースはギザつくことがあるので、その場合はOFFにしてください。",
                )

                run_button = gr.Button("背景を除去する", variant="primary")

            # --- 右カラム：結果 ---
            with gr.Column(scale=2):
                status = gr.Markdown("")
                error_box = gr.Markdown("")

                with gr.Row():
                    before = gr.Gallery(
                        label="処理前", columns=3, height=320, object_fit="contain"
                    )
                    after = gr.Gallery(
                        label="処理後", columns=3, height=320, object_fit="contain"
                    )

                downloads = gr.File(label="個別ダウンロード", file_count="multiple")
                zip_out = gr.File(label="全件まとめてZIPダウンロード")

        # 投入した時点でサムネイル一覧に反映する
        files.change(fn=_load_thumbnails, inputs=files, outputs=before)

        run_button.click(
            fn=run,
            inputs=[files, background, model, square, margin, matting, solid],
            outputs=[before, after, status, error_box, downloads, zip_out],
        )

    return demo


if __name__ == "__main__":
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    build_ui().launch(inbrowser=True)
