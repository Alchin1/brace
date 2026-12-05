"""Collect Brace /history records every minute into data/<ASSET>.json.

Set BRACE_RELAYER_URL to read from a different relayer deployment.
"""

import logging

from brace_tracker.collect import run_forever
from brace_tracker.config import DEFAULT_DATA_DIR

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        run_forever(DEFAULT_DATA_DIR)
    except KeyboardInterrupt:
        pass
