"""Console entrypoint: b3-backend / python -m b3_backend."""

import asyncio

from b3_backend.app import run


def main() -> None:
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        pass  # signals are handled inside run(); this is a last-resort guard


if __name__ == "__main__":
    main()