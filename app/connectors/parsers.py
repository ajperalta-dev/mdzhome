import re
from urllib.parse import parse_qs, urljoin, urlsplit

from bs4 import BeautifulSoup

from app.schemas import ListingData
from .common import fold, integer, money, municipality, number, property_type
from .http import SourceError


class UnsupportedListing(Exception):
    """Tipo o ubicación fuera del alcance configurado del MVP."""


def text(soup, selector: str) -> str:
    element = soup.select_one(selector)
    return element.get_text(' ', strip=True) if element else ''


def features(soup, selector: str) -> dict[str, str]:
    result = {}
    for element in soup.select(selector):
        label = element.select_one('strong')
        if label:
            key = label.get_text(' ', strip=True)
            result[fold(key).rstrip(':')] = element.get_text(' ', strip=True)[len(key):].strip()
    return result


def parse_rem(html: str, url: str) -> ListingData:
    soup = BeautifulSoup(html, 'html.parser')
    f = features(soup, '.feature-item')
    if not f.get('id#') or not f.get('tipo de construccion'):
        raise SourceError('Ficha REM inválida: faltan ID o características')
    kind = property_type(f['tipo de construccion'])
    if not kind:
        raise UnsupportedListing()
    address = text(soup, '.resumen-direccion') or text(soup, '.location-address')
    # Breadcrumb con la localidad explícita, no inferida de toda la descripción.
    locality = text(soup, '.breadcrumb a[href*="loc_id="]') or None
    for selector in ['.breadcrumb', '.breadcrumbs']:
        element = soup.select_one(selector)
        if element:
            for part in element.stripped_strings:
                if municipality(part.strip(' >')):
                    locality = part.strip(' >')
    if not locality:
        # La ubicación visible de la ficha usa «calle, localidad Mendoza».
        for element in soup.select('.property-address, .property-subtitle, .property-location'):
            value = element.get_text(' ', strip=True)
            match = re.search(r',\s*([^,]+?)\s*,?\s*Mendoza\s*$', value, re.I)
            if match and municipality(match[1]):
                locality, address = match[1], value
                break
    if not locality:
        raise SourceError('Ficha REM sin localidad reconocible')
    if municipality(locality) is None:
        raise UnsupportedListing()
    if fold(f.get('condicion', '')) != 'venta':
        raise UnsupportedListing()
    price_text = text(soup, '.resumen-precio')
    price, currency = money(price_text)
    if not price_text:
        raise SourceError('Ficha REM sin bloque de precio')
    images = [urljoin(url, img['src']) for img in soup.select('img.main-image[src], img.thumbnail[data-type="image"][src]')]
    age_value = f.get('antiguedad')
    title = address.split(',')[0].strip() if address else f['tipo de construccion']
    parking_value = fold(f.get('cochera', ''))
    return ListingData(source='rem', external_id=f['id#'], url=url, title=title,
        description=text(soup, '.property-description'), property_type=kind, operation='venta',
        price=price, currency=currency, expenses=number(f.get('valor de expensas'), money=True),
        expenses_currency='ARS' if number(f.get('valor de expensas'), money=True) is not None else None,
        covered_area=number(f.get('superficie cubierta m2')), total_area=number(f.get('superficie total m2')),
        rooms=integer(f.get('ambientes')), bedrooms=integer(f.get('dormitorios')), bathrooms=integer(f.get('banos')),
        parking=0 if 'sin cochera' in parking_value else integer(parking_value),
        age=0 if 'estrenar' in fold(age_value or '') else integer(age_value), address=address,
        locality=locality, municipality=municipality(locality), photos=list(dict.fromkeys(images)))


def parse_calle(html: str, url: str) -> ListingData:
    soup = BeautifulSoup(html, 'html.parser')
    f = features(soup, '.property-detail-wrap li')
    if not f.get('id') or not f.get('tipo'):
        raise SourceError('Ficha Calle inválida: faltan ID o características')
    kind = property_type(f['tipo'])
    if not kind:
        raise UnsupportedListing()
    if 'venta' not in fold(f.get('estado', '')):
        raise UnsupportedListing()
    locality = text(soup, '.detail-city span')
    region = text(soup, '.detail-state span')
    if fold(region) != 'mendoza' or municipality(locality) is None:
        raise UnsupportedListing()
    price, currency = money(f.get('precio'))
    if not f.get('precio'):
        raise SourceError('Ficha Calle sin precio ni indicación de consulta')
    expenses, expenses_currency = money(f.get('expensas'))
    latitude = longitude = None
    link = soup.select_one('.property-address-wrap a[href*="maps.google"]')
    if link:
        coords = parse_qs(urlsplit(link['href']).query).get('q', [''])[0]
        match = re.fullmatch(r'(-?\d+\.\d+),\s*(-?\d+\.\d+)', coords)
        if match:
            latitude, longitude = float(match[1]), float(match[2])
    images = [img['src'] for img in soup.select('#property-gallery-js img[src]') if img['src'].startswith('https://')]
    return ListingData(source='calle', external_id=f['id'], url=url, title=text(soup, 'h1'),
        description=text(soup, '.property-description-wrap .block-content-wrap'), property_type=kind, operation='venta',
        price=price, currency=currency, expenses=expenses, expenses_currency=expenses_currency,
        covered_area=number(f.get('sup. cubierta')), total_area=number(f.get('sup. total')),
        land_area=number(f.get('sup. del terreno')), rooms=integer(f.get('ambientes')),
        bedrooms=integer(f.get('dormitorios')), bathrooms=integer(f.get('banos')), parking=integer(f.get('cocheras')),
        age=0 if 'estrenar' in fold(f.get('antiguedad', '')) else integer(f.get('antiguedad')),
        address=text(soup, '.detail-address span') or None, neighborhood=text(soup, '.detail-area span') or None,
        locality=locality, municipality=municipality(locality), latitude=latitude, longitude=longitude,
        photos=list(dict.fromkeys(images)))
