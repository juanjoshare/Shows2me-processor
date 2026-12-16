from __future__ import annotations
from abc import ABC, abstractmethod
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser
import os, time, requests

class SourceConnector(ABC):
    def __init__(self, config: dict):
        self.config = config
        self.source_key = config["key"]
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": os.getenv("SHOWS2ME_USER_AGENT", "Shows2meEventDiscovery/0.1 (contact: configure-me)")})
        self.delay = float(os.getenv("SHOWS2ME_REQUEST_DELAY_SECONDS", "1.5"))
        self._last_request = 0.0

    def get(self, url: str, *, params=None, headers=None):
        self._respect_delay()
        response = self.session.get(url, params=params, headers=headers, timeout=30)
        response.raise_for_status()
        return response

    def _respect_delay(self):
        wait = self.delay - (time.monotonic() - self._last_request)
        if wait > 0:
            time.sleep(wait)
        self._last_request = time.monotonic()

    def robots_allowed(self, url: str) -> bool:
        parsed = urlparse(url)
        robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
        try:
            rp = RobotFileParser()
            rp.set_url(robots_url)
            content = self.get(robots_url).text
            rp.parse(content.splitlines())
            return rp.can_fetch(self.session.headers["User-Agent"], url)
        except Exception:
            return False

    @abstractmethod
    def fetch(self):
        raise NotImplementedError
