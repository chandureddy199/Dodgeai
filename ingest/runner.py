from __future__ import annotations

import argparse
import logging
import os
import uuid
from pathlib import Path

from ingest.db import connect
from ingest.loaders import ingest_folder


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Ingest SAP O2C JSONL into Postgres")
    parser.add_argument(
        "--data-dir",
        default=os.environ.get("O2C_DATA_DIR"),
        help="Folder containing sap-o2c-style subfolders (default: O2C_DATA_DIR env)",
    )
    args = parser.parse_args()
    if not args.data_dir:
        raise SystemExit("Set --data-dir or O2C_DATA_DIR to your sap-o2c-data path")
    root = Path(args.data_dir).expanduser().resolve()
    if not root.is_dir():
        raise SystemExit(f"Data directory not found: {root}")

    run_id = str(uuid.uuid4())
    conn = connect()
    try:
        ok, err = ingest_folder(conn, root, run_id)
        logging.info("Ingest finished run_id=%s ok=%s err=%s", run_id, ok, err)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
