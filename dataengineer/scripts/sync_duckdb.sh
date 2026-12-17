#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${ROOT_DIR}"

CMD="${1:-help}"

case "${CMD}" in
  push)
    poetry run python -c "from src.config import get_settings; from src.storage import MinioStorageClient; from src.warehouse import DuckDBWarehouse; s=get_settings(); print(DuckDBWarehouse(s.resolve_duckdb_path()).push_to_minio(MinioStorageClient(s)))"
    ;;
  pull)
    poetry run python -c "from src.config import get_settings; from src.storage import MinioStorageClient; from src.warehouse import DuckDBWarehouse; s=get_settings(); print(DuckDBWarehouse(s.resolve_duckdb_path()).pull_from_minio(MinioStorageClient(s)))"
    ;;
  rebuild)
    poetry run python -c "from src.config import get_settings; from src.storage import MinioStorageClient; from src.warehouse import DuckDBWarehouse; s=get_settings(); print(DuckDBWarehouse(s.resolve_duckdb_path()).rebuild_from_minio(MinioStorageClient(s)))"
    ;;
  dvc-push)
    poetry run python -c "from src.config import get_settings; from src.warehouse import DuckDBWarehouse; s=get_settings(); DuckDBWarehouse(s.resolve_duckdb_path()).checkpoint()"
    poetry run dvc add storage/warehouse.duckdb
    poetry run dvc push
    echo "Done! Now run: git add storage/warehouse.duckdb.dvc storage/.gitignore && git commit -m 'data: sync warehouse.duckdb'"
    ;;
  dvc-pull)
    poetry run dvc pull
    ;;
  *)
    echo "Usage: ./scripts/sync_duckdb.sh {push|pull|rebuild|dvc-push|dvc-pull}"
    exit 1
    ;;
esac
