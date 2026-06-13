@echo off
echo Installing dependencies...
pip install -r requirements.txt

echo.
echo Initializing database...
python init_db.py

echo.
echo Starting server...
python -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
