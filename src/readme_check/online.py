"""Addresses on other servers, only with `--online`."""

from __future__ import annotations

import http.client
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from .findings import Finding, Repo


def answer(url: str, seconds: float = 10) -> int | None:
    """Status of an address, None when the server does not answer."""
    code = None
    for method in ("HEAD", "GET"):
        request = urllib.request.Request(url, method=method, headers={"User-Agent": "readme-check"})
        try:
            with urllib.request.urlopen(request, timeout=seconds) as r:
                return r.status
        except urllib.error.HTTPError as e:
            code = e.code
        except (OSError, ValueError, http.client.HTTPException):
            return None
    return code


def check(repo: Repo) -> list[Finding]:
    """404 and 410 are errors. A server that is silent or refuses robots gives a hint, that proves nothing."""
    places: dict[str, tuple[str, int]] = {}
    for doc in repo.documents:
        for address, line in [(x.href, x.line) for x in doc.links] + [(x.src, x.line) for x in doc.images]:
            if address.startswith(("http://", "https://")):
                places.setdefault(address.split("#")[0], (doc.name, line))
    with ThreadPoolExecutor(8) as pool:
        codes = dict(zip(places, pool.map(answer, places), strict=True))
    out = []
    for url, code in codes.items():
        file, line = places[url]
        if code in {404, 410}:
            out.append(Finding(file, line, "dead-url", "error", f"{url} answers {code}"))
        elif code is None or code >= 400:
            out.append(Finding(file, line, "dead-url", "hint", f"{url} answers {code or 'nothing'}, look yourself"))
    return out
