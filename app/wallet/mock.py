import logging

from app.config import settings
from app.wallet.base import WalletProvider

log = logging.getLogger("wallet.mock")


class MockWalletProvider(WalletProvider):
    """Demo mode: our own page imitates a wallet card. No Google account needed.
    The page polls the server, so a stamp shows up live, like a real wallet sync."""
    name = "mock"

    def __init__(self):
        self.notices = []  # (serial, header, body) - handy for tests and debugging

    def add_link(self, card) -> str:
        return f"{settings.BASE_URL}/mock-wallet/{card.serial}?t={card.auth_token}"

    def update(self, card) -> None:
        return None  # the mock page reads straight from the database

    def notify(self, card, header: str, body: str) -> None:
        self.notices.append((card.serial, header, body))
        log.info("mock notification to %s: %s", card.serial, header)
