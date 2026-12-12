import re
from urllib.parse import urljoin

from .base import Connector
from .parsers import parse_rem


class REMConnector(Connector):
    name = 'rem'
    base = 'https://realestatemendoza.com/'
    start_path = 'propiedades.php?con_desc=Venta'
    card_selector = 'a.property-card[href*="ficha.php?prp_id="]'
    parse = staticmethod(parse_rem)

    def page_links(self, soup, current):
        pages = set()
        for a in soup.select('[onclick]'):
            match = re.fullmatch(r'return paginar\((\d+)\)', a.get('onclick', '').strip().rstrip(';'))
            if match:
                pages.add(urljoin(self.base, f'propiedades.php?con_desc=Venta&page={match[1]}'))
        return pages
