#!/bin/zsh
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:$PATH"
pause() { read -k1 "?${1:-何かキーを押すと閉じます}"; echo; }
# 背景除去ツールを起動（Windows の 起動.bat の代わり）
if [ ! -x .venv/bin/python ]; then
  echo "[!] まだセットアップされていません。同じフォルダの「セットアップ.command」を先に実行してください。"
  pause; exit 1
fi
echo "背景除去ツールを起動します..."
echo " * ブラウザが自動で開きます（開かない場合は http://127.0.0.1:7860 ）"
echo " * 初回は1分ほど、モデルのダウンロードで数分かかることがあります"
echo " * 終了するときは、この画面で Ctrl + C を押してから、ウィンドウを閉じてください"
.venv/bin/python app.py
echo "終了しました。"
pause
