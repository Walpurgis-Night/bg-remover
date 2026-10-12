# テストケース一覧：フリマ出品用・背景除去ツール

| 項目 | 内容 |
|---|---|
| 作成日 | 2026-10-10 |
| 対応するテスト設計 | [test-design.md](test-design.md) |

ID の対応：`UT-xx` → `tests/test_unit.py` の `test_utxx_*`、`RT-xx` → `tests/test_regression.py` の `test_rtxx_*`。

## ユニットテスト（推論はモック）

| ID | 対象 | 技法 | 入力・条件 | 期待結果 | リスク |
|---|---|---|---|---|---|
| UT-01 | `Options` | 仕様の固定 | 引数なしで生成 | 白背景／u2net／正方形OFF／余白5%／高精度OFF／半透明を抑えるON | R3 |
| UT-02 | `crop_to_subject` | 同値分割 | 100×80 の中に 30×40 の被写体 | 30×40 に切り出し、検出あり | R1 |
| UT-03 | `crop_to_subject` | 同値分割 | 全面透明 | 元の画像のまま、検出なし | R2 |
| UT-04 | `add_margin` | 境界値 | 余白 0% | 同じ画像を返す | R1 |
| UT-05 | `add_margin` | 境界値 | 100×50、余白5% | 110×60。余白は透明、元画像は (5,5) から | R1 |
| UT-06 | `add_margin` | 境界値 | 10×10、余白1%（0.1px → 0px） | 同じ画像を返す | R1 |
| UT-07 | `add_margin` | 境界値 | 200×100、余白15%（UI 上限） | 260×160 | R1 |
| UT-08 | `to_square` | 同値分割 | 300×100 | 1200×1200 | R1 |
| UT-09 | `to_square` | 同値分割 | 300×100 を 300 四方に | 上の余白は透明、中央は被写体 | R1 |
| UT-10 | `apply_background` | 同値分割 | `(255, 0, 0, 255)` と `(0, 0, 0, 0)` の画素、白背景 | RGB。それぞれ `(255, 0, 0)` と `(255, 255, 255)` | R1 |
| UT-11 | `apply_background` | 同値分割 | 透明を指定 | RGBA のまま同じ画像 | R1 |
| UT-12 | `output_filename` | 同値分割 | `IMG_0001.jpg`／`photos/IMG_0001.JPEG`／`a.b.c.png`／`商品写真.webp` | `元の名前_removed.png`（拡張子は最後の . のみ外す） | — |
| UT-13 | `output_filename` | 同値分割 | `C:\photos\IMG_0001.jpg`（Windows のみ） | `IMG_0001_removed.png` | — |
| UT-14 | `process_image` | 組み合わせ | 推論結果が全面透明 | 「被写体を検出できませんでした」の警告、RGB で返る | R2 |
| UT-15 | `process_image` | 組み合わせ | 既定の設定、100×50 の被写体 | 110×60 の RGB、角は白。rembg に「半透明を抑える」が渡る | R1・R3 |
| UT-16 | `process_image` | 組み合わせ | 透明＋正方形＋半透明を抑えるOFF | 1200×1200 の RGBA。rembg に OFF が渡る | R1 |
| UT-17 | `get_session` | 状態 | u2net を2回、isnet を1回 | モデルの読み込みは u2net・isnet の各1回 | — |

## 回帰テスト（u2net で実推論）

| ID | 対象 | 技法 | 入力・条件 | 期待結果 | リスク |
|---|---|---|---|---|---|
| RT-01 | 推論 | 正解比較 | `sample.jpg`、半透明を抑えるON | 正解マスクとの IoU ≥ 0.97 | R5 |
| RT-02 | 推論 | 正解比較 | `sample.jpg`、半透明を抑えるOFF | 正解マスクとの IoU ≥ 0.97 | R5 |
| RT-03 | 推論 | 基準比較 | `sample.jpg`、半透明を抑えるON | 基準との IoU ≥ 0.995、外接矩形のずれ ≤ 3px | R4 |
| RT-04 | 推論 | 基準比較 | `sample.jpg`、半透明を抑えるOFF | RT-03 の条件＋不透明度の平均差 ≤ 2.0 | R4 |
| RT-05 | 全体の流れ | 基準比較 | `sample.jpg`、既定の設定 | 警告なし、RGB、出力サイズが基準 ±6px | R4 |

pytest では RT-01/02 と RT-03/04 をそれぞれ1つの関数にまとめ、設定（solid／soft）で2回実行している。
