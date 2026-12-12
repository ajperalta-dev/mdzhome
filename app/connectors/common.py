from decimal import Decimal, InvalidOperation
import re
import unicodedata

MUNICIPALITIES = ['Capital', 'Godoy Cruz', 'Guaymallén', 'Las Heras', 'Luján de Cuyo', 'Maipú']
# Capital incluye la Ciudad de Mendoza; el área solicitada tiene seis municipios.


def fold(value: str) -> str:
    return ''.join(c for c in unicodedata.normalize('NFKD', value.lower()) if not unicodedata.combining(c)).strip()


def municipality(value: str | None) -> str | None:
    text = fold(value or '')
    aliases = {'mendoza': 'Capital', 'ciudad de mendoza': 'Capital', 'ciudad': 'Capital', 'capital': 'Capital'}
    if text in aliases:
        return aliases[text]
    return next((m for m in MUNICIPALITIES if fold(m) == text), None)


def number(value: str | None, *, money: bool = False) -> Decimal | None:
    if value is None:
        return None
    match = re.search(r'\d[\d.,]*', value.replace('\xa0', ''))
    if not match:
        return None
    token = match.group(0).rstrip('.,')
    if ',' in token:
        token = token.replace('.', '').replace(',', '.')
    elif '.' in token:
        # Precios argentinos: 284.700; superficies de Calle: 193.00.
        if money and len(token.rsplit('.', 1)[1]) == 3 or token.count('.') > 1:
            token = token.replace('.', '')
    try:
        return Decimal(token)
    except InvalidOperation:
        return None


def integer(value: str | None) -> int | None:
    value_number = number(value)
    return int(value_number) if value_number is not None else None


def property_type(value: str) -> str | None:
    text = fold(value)
    if 'departamento' in text or 'duplex' in text:
        return 'departamento'
    if text in ('ph', 'phs'):
        return 'ph'
    if 'casa' in text:
        return 'casa'
    if 'terreno' in text or 'lote' in text:
        return 'terreno'
    return None


def money(value: str | None) -> tuple[Decimal | None, str | None]:
    if not value or 'consult' in fold(value):
        return None, None
    currency = 'USD' if any(x in value.upper() for x in ('USD', 'U$S', 'US$', 'U$D')) else 'ARS' if '$' in value else None
    return (number(value, money=True), currency) if currency else (None, None)
