#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

if command -v python3 >/dev/null 2>&1; then
    PYTHON_CMD="python3"
elif command -v python >/dev/null 2>&1; then
    PYTHON_CMD="python"
else
    echo "[ERROR] Python is not installed. Install Python 3.10+ and try again."
    exit 1
fi

if [ ! -x ".venv/bin/python" ]; then
    echo "[1/3] First-time setup: creating virtual environment..."
    "$PYTHON_CMD" -m venv .venv
fi

if [ ! -f ".venv/.setup_done" ]; then
    echo "[2/3] Installing dependencies from requirements.txt..."
    .venv/bin/python -m pip install -r requirements.txt

    echo "[3/3] Applying database migrations..."
    .venv/bin/python manage.py migrate

    touch .venv/.setup_done
    echo "Setup complete!"
    echo
fi

echo "=================================================="
echo " MediCare HMS is starting..."
echo " Login:    http://127.0.0.1:8000/login/"
echo " Register: http://127.0.0.1:8000/register/"
echo " Admin:    http://127.0.0.1:8000/admin/"
echo " Press Ctrl+C to stop the server."
echo "=================================================="
.venv/bin/python manage.py runserver
