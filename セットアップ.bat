@echo off
setlocal
cd /d "%~dp0"

echo ============================================
echo  背景除去ツール セットアップ
echo ============================================
echo.

py -3.11 --version >nul 2>&1
if errorlevel 1 (
    echo [エラー] Python 3.11 が見つかりません。
    echo   winget install Python.Python.3.11
    echo を実行してから、もう一度このファイルを実行してください。
    echo.
    pause
    exit /b 1
)

if exist ".venv\Scripts\python.exe" (
    echo 仮想環境は既にあります。ライブラリを確認します...
) else (
    echo 仮想環境を作成しています...
    py -3.11 -m venv .venv
    if errorlevel 1 (
        echo [エラー] 仮想環境の作成に失敗しました。
        pause
        exit /b 1
    )
)

echo.
echo ライブラリをインストールしています（数分かかります。300MB程度をダウンロードします）...
echo.
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo.
    echo [エラー] インストールに失敗しました。README.md の「4. トラブル対処」を見てください。
    pause
    exit /b 1
)

echo.
echo ============================================
echo  セットアップ完了。起動.bat を実行してください。
echo ============================================
pause
