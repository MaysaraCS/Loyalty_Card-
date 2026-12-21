import os


def _load_dotenv(path=".env"):
    if not os.path.exists(path):
        return
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


_load_dotenv()


class Settings:
    BASE_URL = os.environ.get("BASE_URL", "http://localhost:8000").rstrip("/")
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-change-me")
    DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./poc.db")
    WALLET_MODE = os.environ.get("WALLET_MODE", "mock")  # mock | google
    GOOGLE_ISSUER_ID = os.environ.get("GOOGLE_ISSUER_ID", "")
    GOOGLE_SERVICE_ACCOUNT_FILE = os.environ.get("GOOGLE_SERVICE_ACCOUNT_FILE", "./service-account.json")
    SEED_DEMO = os.environ.get("SEED_DEMO", "1") == "1"
    # Optional: demo cafe coordinates (turns on Google's nearby notification)
    DEMO_LATITUDE = os.environ.get("DEMO_LATITUDE", "")
    DEMO_LONGITUDE = os.environ.get("DEMO_LONGITUDE", "")
    # Secret part of the Google save/delete callback URL (derived from SECRET_KEY if not set)
    WALLET_CALLBACK_SECRET = os.environ.get("WALLET_CALLBACK_SECRET", "")

    @property
    def callback_secret(self) -> str:
        import hashlib
        return self.WALLET_CALLBACK_SECRET or hashlib.sha256((self.SECRET_KEY + ":wallet-callback").encode()).hexdigest()[:24]


settings = Settings()
