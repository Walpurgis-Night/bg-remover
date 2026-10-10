@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [!] まだセットアップされていません。
    echo     同じフォルダの「セットアップ.bat」を先に実行してください。
    echo.
    pause
    exit /b 1
)

echo 背景除去ツールを起動します...
echo.
echo  * ブラウザが自動で開きます（開かない場合は http://127.0.0.1:7860 ）
echo  * 初回の1枚目だけ、モデルのダウンロードで数分かかることがあります
echo  * 終了するときは、この黒い画面で Ctrl + C を押すか、画面を閉じてください
echo.

".venv\Scripts\python.exe" app.py

echo.
echo 終了しました。
pause
