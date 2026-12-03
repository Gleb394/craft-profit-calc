"""Settings, read from environment variables (docker compose passes .env)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _list(name: str) -> list[str]:
    return [x.strip() for x in os.getenv(name, "").split(",") if x.strip()]


@dataclass(frozen=True)
class Settings:
    bot_token: str = field(default_factory=lambda: os.getenv("TELEGRAM_BOT_TOKEN", ""))
    admin_ids: frozenset[int] = field(
        default_factory=lambda: frozenset(int(x) for x in _list("ADMIN_IDS") if x.isdigit()))
    database_url: str = field(default_factory=lambda: os.getenv(
        "DATABASE_URL", "postgresql://app:app@localhost:5432/craft"))
    price_sources: list[str] = field(default_factory=lambda: _list("PRICE_SOURCE") or ["csv"])
    blizzard_client_id: str = field(default_factory=lambda: os.getenv("BLIZZARD_CLIENT_ID", ""))
    blizzard_client_secret: str = field(default_factory=lambda: os.getenv("BLIZZARD_CLIENT_SECRET", ""))
    region: str = field(default_factory=lambda: os.getenv("FOREVER_REGION", "eu").lower())
    ruleset: int = field(default_factory=lambda: int(os.getenv("FOREVER_RULESET", "2")))
    houses: list[int] = field(default_factory=lambda: [int(x) for x in _list("FOREVER_HOUSES")])
    default_market: str = field(default_factory=lambda: os.getenv("DEFAULT_MARKET", ""))
    default_ruleset: str = field(default_factory=lambda: os.getenv("DEFAULT_RULESET", "pvp").lower())
    default_faction: str = field(default_factory=lambda: os.getenv("DEFAULT_FACTION", "alliance").lower())
    # How often to ask Blizzard for new snapshots (cheap: unchanged houses answer 304).
    # Replaces SCRAPE_EVERY_MINUTES, which is ignored.
    check_every_minutes: int = field(default_factory=lambda: int(os.getenv("CHECK_EVERY_MINUTES", "10")))
    keep_days: int = field(default_factory=lambda: int(os.getenv("KEEP_DAYS", "30")))
    import_dir: Path = field(default_factory=lambda: Path(os.getenv("IMPORT_DIR", str(ROOT / "import"))))
    data_dir: Path = ROOT / "data"
    # Share of the sale the auction house keeps. Neutral (Blackwater) houses take 15%.
    ah_cut: float = 0.05
    neutral_ah_cut: float = 0.15
    # Deposit lost per listing that doesn't sell, in copper (refunded on sale in Forever).
    deposit_copper: int = field(default_factory=lambda: int(os.getenv("DEPOSIT_COPPER", "0")))


settings = Settings()
