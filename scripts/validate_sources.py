"""Prueba acotada de acceso directo, no es un scraper de catálogo.

No instala dependencias, no envía credenciales y no descarga fotos. Si robots
contiene alguna prohibición, exige revisión antes de solicitar otras páginas.
El parser completo de robots del futuro cliente de scraping es otra pieza.
"""
from __future__ import annotations

import argparse
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import time
from datetime import datetime, timezone
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import ProxyHandler, Request, build_opener

USER_AGENT = "MDZHome/0.1 (property research; source validation)"
MAX_BYTES = 5_000_000
SOURCES = {
    "rem": {
        "base": "https://realestatemendoza.com/",
        "listing": "propiedades.php?con_desc=Venta",
        "detail": "ficha.php?prp_id=507&usr_id=115744",
    },
    "calle": {
        "base": "https://www.callepropiedades.com.ar/",
        "listing": "estado/en-venta/",
        "detail": "propiedad/234368_casa-en-venta-c-cochera-en-lujan-de-cuyo/",
    },
}


class Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.hrefs: set[str] = set()
        self.images = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "a" and values.get("href"):
            self.hrefs.add(values["href"] or "")
        if tag == "img" and values.get("src"):
            self.images += 1


def read_url(url: str) -> tuple[int | None, bytes, str | None]:
    request = Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with build_opener(ProxyHandler({})).open(request, timeout=20) as response:
            body = response.read(MAX_BYTES + 1)
            if len(body) > MAX_BYTES:
                return response.status, b"", "response_too_large"
            return response.status, body, None
    except HTTPError as exc:
        return exc.code, b"", f"http_{exc.code}"
    except (URLError, TimeoutError, OSError):
        # No imprimir excepciones de red: pueden contener información del entorno.
        return None, b"", "network_error"


def probe_source(
    name: str,
    config: dict[str, str],
    fetch: Callable[[str], tuple[int | None, bytes, str | None]] = read_url,
    pause: Callable[[float], None] = time.sleep,
) -> dict:
    result: dict = {"source": name, "status": "unverified", "coverage": "spot_check_only", "checks": []}
    robots_url = urljoin(config["base"], "robots.txt")
    code, body, error = fetch(robots_url)
    result["checks"].append({"kind": "robots", "url": robots_url, "http_status": code, "error": error})
    if code == 404:
        result["robots"] = "not_found_no_rules_available"
    elif code == 200 and error is None:
        text = body.decode("utf-8", errors="replace")
        prohibitions = [line.split("#", 1)[0].strip() for line in text.splitlines()]
        if any(line.lower().startswith("disallow:") and line.split(":", 1)[1].strip() for line in prohibitions):
            result.update(status="robots_review_required", robots="restrictions_present")
            return result
        result["robots"] = "no_disallow_directives"
    else:
        result["status"] = "robots_unavailable"
        return result

    valid = True
    for kind in ("listing", "detail"):
        pause(2.0)
        url = urljoin(config["base"], config[kind])
        code, body, error = fetch(url)
        check: dict = {"kind": kind, "url": url, "http_status": code, "error": error}
        if code == 200 and not error:
            parser = Links()
            parser.feed(body.decode("utf-8", errors="replace"))
            property_links = {
                urljoin(url, href) for href in parser.hrefs
                if urlsplit(urljoin(url, href)).hostname == urlsplit(config["base"]).hostname
                and ("ficha.php?prp_id=" in href if name == "rem" else "/propiedad/" in href)
            }
            check.update(bytes=len(body), sha256=hashlib.sha256(body).hexdigest(),
                         property_links=len(property_links), image_tags=parser.images)
            # Una página de challenge con status 200 no es una validación exitosa.
            expected = (b"property-card" in body if name == "rem" else b"/propiedad/" in body) if kind == "listing" else (b"507" in body if name == "rem" else b"234368" in body)
            if not expected or (kind == "listing" and not property_links):
                check["error"] = "unexpected_html_or_empty_listing"
                valid = False
        else:
            valid = False
        result["checks"].append(check)
        if code in (401, 403, 429):
            # No insistir en otra ruta si el dominio bloquea o limita la prueba.
            result["status"] = "blocked_or_rate_limited"
            return result
    result["status"] = "accessible_spot_check" if valid else "failed_spot_check"
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(".local/source-validation.json"))
    args = parser.parse_args()
    results = [probe_source(name, config) for name, config in SOURCES.items()]
    report = {"checked_at_utc": datetime.now(timezone.utc).isoformat(), "user_agent": USER_AGENT,
              "proxy": "disabled_for_direct_access_validation",
              "results": results}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for result in results:
        print(f"{result['source']}: {result['status']} ({result['coverage']})")
    print(f"Informe: {args.output.resolve()}")
    return 0 if all(r["status"] == "accessible_spot_check" for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
