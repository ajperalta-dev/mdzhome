from decimal import Decimal
from pathlib import Path
import os
import unittest
from unittest.mock import patch

from pydantic import ValidationError
from protego import Protego

from app.connectors.base import Connector
from app.connectors.common import money, municipality, number
from app.connectors.http import SourceError
from app.connectors.parsers import parse_rem, parse_calle, UnsupportedListing
from app.connectors.rem import REMConnector
from app.filters import Filters

FIXTURES = Path(__file__).parent / 'fixtures'


class ParserTests(unittest.TestCase):
    def test_rem_does_not_take_title_address_or_price_from_related_cards(self):
        data = parse_rem((FIXTURES/'rem.html').read_text(encoding='utf-8'), 'https://realestatemendoza.com/ficha.php?prp_id=507&usr_id=115744')
        self.assertEqual(data.title, 'Casa de prueba 123')
        self.assertEqual(data.municipality, 'Godoy Cruz')
        self.assertEqual(data.price, Decimal('50000'))
        self.assertEqual(data.parking, 0)
        self.assertEqual(data.total_area, Decimal(9))
        self.assertEqual(data.covered_area, Decimal(35))
        self.assertEqual(len(data.quality_warnings), 1)
        self.assertIsNone(data.published_at)

    def test_calle_preserves_total_and_land_separately(self):
        data = parse_calle((FIXTURES/'calle.html').read_text(encoding='utf-8'), 'https://www.callepropiedades.com.ar/propiedad/234368_prueba/')
        self.assertEqual(data.price, Decimal('284700'))
        self.assertEqual(data.covered_area, Decimal('193'))
        self.assertEqual(data.total_area, Decimal('193'))
        self.assertEqual(data.land_area, Decimal('500'))
        self.assertEqual(data.age, 0)
        self.assertEqual(data.latitude, -32.98)
        self.assertIsNone(data.published_at)

    def test_block_page_is_error_not_empty_success(self):
        with self.assertRaises(SourceError):
            parse_calle('<h1>Acceso bloqueado</h1>', 'https://www.callepropiedades.com.ar/')

    def test_unsupported_locality_is_not_guessed(self):
        html = (FIXTURES/'calle.html').read_text(encoding='utf-8').replace('Luján de Cuyo', 'Tunuyán')
        with self.assertRaises(UnsupportedListing):
            parse_calle(html, 'https://www.callepropiedades.com.ar/propiedad/1/')
        self.assertIsNone(municipality('Chacras'))
        self.assertEqual(municipality('Guaymallen'), 'Guaymallén')

    def test_currency_and_decimals(self):
        self.assertEqual(money('USD 284.700'), (Decimal('284700'), 'USD'))
        self.assertEqual(money('$ 1.500.000,50'), (Decimal('1500000.50'), 'ARS'))
        self.assertEqual(number('193.00 m²'), Decimal('193'))
        self.assertEqual(money('Consultar'), (None, None))


class FilterTests(unittest.TestCase):
    def test_price_requires_currency(self):
        with self.assertRaises(ValidationError):
            Filters(min_price=10000)
        with self.assertRaises(ValidationError):
            Filters(sort='price_asc')

    def test_rejects_invalid_ranges_and_pagination(self):
        for values in [{'min_area': 50, 'max_area': 20}, {'page': 0}, {'page_size': 1000}, {'sort': 'SQL'}]:
            with self.assertRaises(ValidationError):
                Filters(**values)


class ConfigurationTests(unittest.TestCase):
    def test_invalid_configuration_does_not_reveal_environment_secrets(self):
        from app.config import settings
        secret = 'private-sentinel-not-for-logs'
        with patch.dict(os.environ, {'ADMIN_PASSWORD_HASH': secret, 'DATABASE_URL': secret}, clear=True):
            settings.cache_clear()
            with self.assertRaises(RuntimeError) as error:
                settings()
            self.assertNotIn(secret, str(error.exception))
        settings.cache_clear()


class RobotsTests(unittest.TestCase):
    def test_wildcard_and_specific_allow(self):
        rules = Protego.parse('User-agent: *\nDisallow: /*?pagina-\nAllow: /*?pagina-2$\nDisallow: /api/')
        self.assertTrue(rules.can_fetch('https://example.com/casas?pagina-2', 'MDZHome'))
        self.assertFalse(rules.can_fetch('https://example.com/casas?pagina-4', 'MDZHome'))
        self.assertFalse(rules.can_fetch('https://example.com/api/listings', 'MDZHome'))


class ConnectorTests(unittest.TestCase):
    def config(self):
        from types import SimpleNamespace
        return SimpleNamespace(scraper_max_pages=3, scraper_max_listings=20)

    def test_pagination_deduplicates_links_and_marks_partial_on_detail_failure(self):
        fixture = (FIXTURES/'rem.html').read_text(encoding='utf-8')
        page = '<a class="property-card" href="ficha.php?prp_id=507&amp;usr_id=115744">A</a><a class="property-card" href="ficha.php?prp_id=508&amp;usr_id=115744">B</a><a onclick="return paginar(2)">2</a>'
        class FakeClient:
            def __init__(self, *args): pass
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def get(self, url):
                if 'propiedades.php' in url: return page
                if '508' in url: raise SourceError('HTTP 403; sin datos de esta página')
                return fixture
        connector = REMConnector(self.config())
        with patch('app.connectors.base.SourceHTTP', FakeClient):
            data = connector.fetch_listings()
        self.assertEqual(len(data), 1)
        self.assertFalse(connector.report.complete)
        self.assertEqual(connector.report.pages, 1)

    def test_page_limit_is_partial_and_ids_do_not_duplicate(self):
        config = self.config()
        config.scraper_max_pages = 1
        page = '<a class="property-card" href="ficha.php?prp_id=507&amp;usr_id=115744">A</a><a onclick="return paginar(2)">2</a>'
        fixture = (FIXTURES/'rem.html').read_text(encoding='utf-8')
        class FakeClient:
            def __init__(self, *args): pass
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def get(self, url): return page if 'propiedades.php' in url else fixture
        connector = REMConnector(config)
        with patch('app.connectors.base.SourceHTTP', FakeClient):
            data = connector.fetch_listings()
        self.assertEqual(len(data), 1)
        self.assertFalse(connector.report.complete)
        self.assertIn('MAX_PAGES', connector.report.errors[0])
