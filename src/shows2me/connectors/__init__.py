from .rss import RSSConnector
from .jsonld import JSONLDConnector
from .ticketmaster import TicketmasterAPIConnector
from .kulturklik import KulturklikConnector
from .kulturklik_dataset import KulturklikDatasetConnector
from .ticketmaster_web import TicketmasterWebConnector

CONNECTORS = {
    "rss": RSSConnector,
    "jsonld": JSONLDConnector,
    "ticketmaster_api": TicketmasterAPIConnector,
    "kulturklik_api": KulturklikConnector,
    "kulturklik_dataset": KulturklikDatasetConnector,
    "ticketmaster_web": TicketmasterWebConnector,
}
