@echo off
echo ==============================================
echo   Starting ASRS Pharmacy Dashboard...
echo ==============================================
echo.
echo Installing requirements (if missing)...
pip install -r requirements.txt

echo.
echo Starting Server...
start "" http://127.0.0.1:5000/admin

echo (Keep this black window open while using the dashboard!)
echo To stop the server, click in this window and press Ctrl+C.
echo.
python app.py
pause
