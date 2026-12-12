"""Entrypoint de Vercel. Nunca inicia workers ni ejecuta migraciones."""
from app.main import create_app

app = create_app()
