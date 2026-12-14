"""Local development server entry point: ``uv run python -m app``."""

import uvicorn

from app.config import get_settings


def main() -> None:
    settings = get_settings()  # Validates configuration, including the loopback bind address.
    uvicorn.run(
        "app.main:create_app",
        factory=True,
        host=settings.api_host,
        port=settings.api_port,
        log_config=None,
        server_header=False,
        proxy_headers=False,
    )


if __name__ == "__main__":
    main()
