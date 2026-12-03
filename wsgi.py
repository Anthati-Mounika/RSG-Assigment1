"""Run the web app:  python wsgi.py   (or: flask --app wsgi run)"""
import os

from app.api import create_app
from app.envfile import load_env

load_env()          # reads .env (GEMINI_API_KEY etc.) before the app starts

app = create_app()

if __name__ == "__main__":
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "8000")))
