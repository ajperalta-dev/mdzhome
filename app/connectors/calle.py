from urllib.parse import urljoin, urlsplit

from .base import Connector
from .parsers import parse_calle


class CalleConnector(Connector):
    name = 'calle'
    base = 'https://www.callepropiedades.com.ar/'
    start_path = 'estado/en-venta/'
    card_selector = '.item-listing-wrap .item-title a[href*="/propiedad/"]'
    parse = staticmethod(parse_calle)

    def page_links(self, soup, current):
        return {urljoin(self.base, a['href']) for a in soup.select('a[href]')
                if urlsplit(urljoin(self.base, a['href'])).netloc == urlsplit(self.base).netloc
                and urlsplit(urljoin(self.base, a['href'])).path.startswith('/estado/en-venta/page/')}
