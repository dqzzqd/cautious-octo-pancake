import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import get_settings  # noqa: E402
from app.db import configure  # noqa: E402


def main() -> None:
    settings = get_settings()
    if settings.database_url.startswith("sqlite:///./"):
        Path("data").mkdir(parents=True, exist_ok=True)
    configure(settings.database_url)
    print(f"database ready: {settings.database_url}")


if __name__ == "__main__":
    main()
