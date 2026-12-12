from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import time
from threading import Event
from urllib.parse import urlsplit

import httpx
from protego import Protego

from app.config import Settings
from app.cancellation import ScrapeCancelled


class SourceError(Exception):
    """Mensaje seguro para guardar en logs; no contiene URLs ni secretos."""


class SourceHTTP:
    def __init__(self, source: str, base: str, config: Settings, stop_event: Event | None = None):
        self.stop_event = stop_event
        self.base = base
        self.agent = config.scraper_user_agent
        self.delay = config.scraper_delay_seconds
        self.last_request = 0.0
        proxy = getattr(config, f'{source}_proxy_url') or config.scraper_proxy_url
        self.client = httpx.Client(headers={'User-Agent': self.agent}, timeout=25,
                                   follow_redirects=False, trust_env=False,
                                   proxy=proxy.get_secret_value() if proxy else None)
        self.robots: Protego | None = None

    def __enter__(self):
        try:
            return self._load_robots()
        except Exception:
            self.close()
            raise

    def _load_robots(self):
        response = self._request(self.base + 'robots.txt')
        if response.status_code in (404, 410):
            self.robots = Protego.parse('User-agent: *\nAllow: /')
        elif response.status_code == 200:
            self.robots = Protego.parse(response.text)
            crawl_delay = self.robots.crawl_delay(self.agent)
            if crawl_delay:
                self.delay = max(self.delay, float(crawl_delay))
        else:
            raise SourceError(f'robots.txt no disponible (HTTP {response.status_code})')
        return self

    def __exit__(self, *args):
        self.close()

    def close(self):
        self.client.close()

    def _pause(self, seconds: float):
        if self.stop_event is not None:
            if self.stop_event.wait(max(0, seconds)):
                raise ScrapeCancelled()
        else:
            time.sleep(max(0, seconds))

    def _request(self, url: str) -> httpx.Response:
        for attempt in range(3):
            self._pause(self.delay - (time.monotonic() - self.last_request))
            self.last_request = time.monotonic()
            try:
                response = self.client.get(url)
            except httpx.TransportError:
                if attempt == 2:
                    raise SourceError('Error de conexión o timeout') from None
                self._pause(2 ** attempt)
                continue
            if response.status_code not in (429, 500, 502, 503, 504) or attempt == 2:
                return response
            wait = float(2 ** (attempt + 1))
            retry = response.headers.get('Retry-After', '')
            if retry:
                try:
                    wait = float(retry)
                except ValueError:
                    try:
                        wait = (parsedate_to_datetime(retry) - datetime.now(timezone.utc)).total_seconds()
                    except (ValueError, TypeError):
                        pass
            # No reintentar antes de Retry-After si supera el presupuesto del job.
            if wait > 120:
                raise SourceError('Rate limit: Retry-After excede 120 segundos; reintentar en otra corrida')
            self._pause(wait)
        raise SourceError('Solicitud agotada')

    def get(self, url: str) -> str:
        if urlsplit(url).netloc != urlsplit(self.base).netloc or not url.startswith('https://'):
            raise SourceError('URL fuera del dominio permitido')
        if self.robots is None or not self.robots.can_fetch(url, self.agent):
            raise SourceError('Ruta no permitida por robots.txt')
        response = self._request(url)
        if response.status_code != 200:
            raise SourceError(f'HTTP {response.status_code}; sin datos de esta página')
        if len(response.content) > 5_000_000:
            raise SourceError('Respuesta supera límite de tamaño')
        response.encoding = 'utf-8'
        return response.text
