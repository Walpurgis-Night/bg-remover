#!/bin/zsh
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:$PATH"
pause() { read -k1 "?${1:-何かキーを押すと閉じます}"; echo; }
# 背景除去ツールのセットアップ（Windows の セットアップ.bat の代わり。ダブルクリックで実行）
echo "============================================"
echo " 背景除去ツール セットアップ"
echo "============================================"
if ! command -v python3.11 >/dev/null; then
  echo "[エラー] Python 3.11 が見つかりません。"
  echo "  brew install python@3.11"
  echo "を実行してから、もう一度このファイルを実行してください。"
  pause; exit 1
fi
if [ -x .venv/bin/python ]; then
  echo "仮想環境は既にあります。ライブラリを確認します..."
else
  echo "仮想環境を作成しています..."
  python3.11 -m venv .venv || { echo "[エラー] 仮想環境の作成に失敗しました。"; pause; exit 1; }
fi
echo "ライブラリをインストールしています（数分かかります。300MB程度ダウンロードします）..."
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt || { echo "[エラー] インストールに失敗しました。README.md の「4. トラブル対処」を見てください。"; pause; exit 1; }
echo "============================================"
echo " セットアップ完了。起動.command を実行してください。"
echo "============================================"
pause
