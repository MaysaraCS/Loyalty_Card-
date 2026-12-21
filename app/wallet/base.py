from abc import ABC, abstractmethod


class WalletProvider(ABC):
    """One interface for every wallet. The stamping logic never knows which one is used."""
    name = "base"

    @abstractmethod
    def add_link(self, card) -> str:
        """Return the URL the customer opens to save the card."""

    @abstractmethod
    def update(self, card) -> None:
        """Push the card's new stamps to the wallet. Must never raise into the stamping flow."""

    def notify(self, card, header: str, body: str) -> None:
        """Send a notification to the card holder (optional; default does nothing)."""
        return None
