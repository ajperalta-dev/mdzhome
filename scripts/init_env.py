"""Crear .env de desarrollo sin sobrescribir configuración existente."""
from getpass import getpass
from pathlib import Path
import secrets

from argon2 import PasswordHasher


def main():
    target = Path('.env')
    if target.exists():
        raise SystemExit('.env ya existe; no se sobrescribió.')
    username = input('Tu usuario: ').strip()
    if not 1 <= len(username) <= 100 or any(c in username for c in "'\r\n"):
        raise SystemExit('Usuario inválido.')
    password = getpass('Contraseña (mínimo 12 caracteres): ')
    if len(password) < 12 or password != getpass('Repetí la contraseña: '):
        raise SystemExit('La contraseña necesita 12 caracteres y confirmación idéntica.')
    pg_password = secrets.token_urlsafe(30)
    content = Path('.env.example').read_text(encoding='utf-8')
    content = content.replace('mdz:REEMPLAZAR@', f'mdz:{pg_password}@')
    content = content.replace('POSTGRES_PASSWORD=REEMPLAZAR', f'POSTGRES_PASSWORD={pg_password}')
    content = content.replace('ADMIN_USERNAME=REEMPLAZAR', f"ADMIN_USERNAME='{username}'")
    content = content.replace('REEMPLAZAR_CON_HASH_ARGON2ID', PasswordHasher().hash(password))
    content = content.replace('REEMPLAZAR_CON_SECRETO_ALEATORIO_DE_AL_MENOS_32_CARACTERES', secrets.token_urlsafe(48))
    with target.open('x', encoding='utf-8') as file:
        file.write(content)
    print('.env creado. La contraseña no se guardó en texto plano. Completá el contacto del user-agent.')


if __name__ == '__main__':
    main()
