from app.config import settings
from app.wallet.base import WalletProvider

_provider = None


def get_provider() -> WalletProvider:
    """One provider per process (loads Google credentials only once)."""
    global _provider
    if _provider is None:
        if settings.WALLET_MODE == "google":
            from app.wallet.google import GoogleWalletProvider
            _provider = GoogleWalletProvider()
        else:
            from app.wallet.mock import MockWalletProvider
            _provider = MockWalletProvider()
    return _provider


def reset_provider():
    global _provider
    _provider = None
