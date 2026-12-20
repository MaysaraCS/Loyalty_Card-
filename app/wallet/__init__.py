from app.config import settings
from app.wallet.base import WalletProvider


def get_provider() -> WalletProvider:
    if settings.WALLET_MODE == "google":
        from app.wallet.google import GoogleWalletProvider
        return GoogleWalletProvider()
    from app.wallet.mock import MockWalletProvider
    return MockWalletProvider()
