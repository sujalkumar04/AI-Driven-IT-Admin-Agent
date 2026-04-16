@echo off
echo ============================================
echo   IT Admin Agent - Development Setup
echo ============================================
echo.

echo [1/3] Installing Python dependencies...
pip install -r requirements.txt
echo.

echo [2/3] Installing Playwright browsers...
playwright install chromium
echo.

echo [3/3] Setup complete!
echo.
echo ============================================
echo   Next steps:
echo   - Add your OPENAI_API_KEY to .env
echo   - Run: runapplication.bat
echo ============================================
pause
