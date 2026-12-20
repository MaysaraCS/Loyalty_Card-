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
    GOOGLE_LOGO_URL = os.environ.get("GOOGLE_LOGO_URL", "https://example.com/logo.png")
    SEED_DEMO = os.environ.get("SEED_DEMO", "1") == "1"


settings = Settings()
