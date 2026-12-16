from urllib.parse import urlparse
from .jsonld import JSONLDConnector

class TicketmasterWebConnector(JSONLDConnector):
    """Opt-in JSON-LD reader for explicitly approved public pages only."""
    def fetch(self):
        if not self.config.get("terms_reviewed", False):
            raise PermissionError("Ticketmaster web extraction requires a documented terms review")
        allowed = set(self.config.get("allowed_hosts", ["www.ticketmaster.es", "ticketmaster.es"]))
        for url in self.config.get("urls", []):
            if urlparse(url).hostname not in allowed:
                raise PermissionError(f"Host not in allowlist: {urlparse(url).hostname}")
        return super().fetch()
