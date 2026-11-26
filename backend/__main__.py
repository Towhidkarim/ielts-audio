"""Run: .venv/Scripts/python -m backend   (serves API + built UI on http://127.0.0.1:8000)"""
import uvicorn

from .config import HOST, PORT

if __name__ == "__main__":
    uvicorn.run("backend.app:app", host=HOST, port=PORT, reload=False)
