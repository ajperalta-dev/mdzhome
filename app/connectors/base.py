from dataclasses import dataclass, field
import re
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from app.config import Settings
from app.cancellation import ScrapeCancelled
from app.schemas import ListingData
from .http import SourceError, SourceHTTP
from .parsers import UnsupportedListing


@dataclass
class FetchReport:
    complete: bool = True
    pages: int = 0
    found: int = 0
    skipped: int = 0
    errors: list[str] = field(default_factory=list)


class Connector:
    name: str
    base: str
    start_path: str
    card_selector: str

    def __init__(self, config: Settings):
        self.config = config
        self.report = FetchReport()

    def parse(self, html: str, url: str) -> ListingData:
        raise NotImplementedError

    def page_links(self, soup: BeautifulSoup, current: str) -> set[str]:
        raise NotImplementedError

    def fetch_listings(self) -> list[ListingData]:
        self.report = FetchReport()
        data: list[ListingData] = []
        visited: set[str] = set()
        details: set[str] = set()
        ids: set[str] = set()
        queue = [urljoin(self.base, self.start_path)]
        with SourceHTTP(self.name, self.base, self.config, getattr(self, 'stop_event', None)) as client:
            while queue:
                if len(visited) >= self.config.scraper_max_pages:
                    self.report.errors.append('Se alcanzó SCRAPER_MAX_PAGES; cobertura parcial')
                    break
                url = queue.pop(0)
                if url in visited:
                    continue
                visited.add(url)
                try:
                    soup = BeautifulSoup(client.get(url), 'html.parser')
                    links = {urljoin(self.base, a['href']) for a in soup.select(self.card_selector)}
                    if not links:
                        raise SourceError('Listado vacío o HTML inesperado; no se declara cobertura completa')
                    self.report.pages += 1
                    queue.extend(sorted(self.page_links(soup, url) - visited - set(queue)))
                    for link in sorted(links - details):
                        if len(details) >= self.config.scraper_max_listings:
                            self.report.errors.append('Se alcanzó SCRAPER_MAX_LISTINGS; cobertura parcial')
                            queue.clear()
                            break
                        details.add(link)
                        try:
                            listing = self.parse(client.get(link), link)
                            if listing.external_id not in ids:
                                ids.add(listing.external_id)
                                data.append(listing)
                        except ScrapeCancelled:
                            raise
                        except UnsupportedListing:
                            self.report.skipped += 1
                        except SourceError as exc:
                            self.report.errors.append(str(exc))
                            # No insistir en decenas de fichas ante bloqueo o límite.
                            if 'HTTP 403' in str(exc) or 'HTTP 429' in str(exc):
                                queue.clear()
                                break
                        except Exception:
                            self.report.errors.append('No se pudo normalizar una ficha; revisar parser')
                except SourceError as exc:
                    self.report.errors.append(str(exc))
                    break
        self.report.found = len(data)
        self.report.complete = not self.report.errors
        return data
