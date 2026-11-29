# ==============================================================================
# PIPEVERSE — Developer Automation Makefile
# ==============================================================================
.PHONY: help env infra-up infra-down infra-ps infra-logs infra-reset db-upgrade poc generate-dags demo-seed benchmark test

help:
	@echo "Pipeverse Developer Commands:"
	@echo "  make env           - Tạo file .env từ .env.example nếu chưa tồn tại"
	@echo "  make infra-up      - Khởi động Airflow 3.x + Platform PostgreSQL (Docker Compose)"
	@echo "  make infra-down    - Dừng các container hạ tầng"
	@echo "  make infra-ps      - Kiểm tra trạng thái các container"
	@echo "  make infra-logs    - Xem log realtime của Airflow API Server & Scheduler"
	@echo "  make infra-reset   - Xóa toàn bộ container và volumes để khởi tạo lại sạch"
	@echo "  make db-upgrade    - Chạy Alembic migration lên Platform PostgreSQL"
	@echo "  make poc           - Chạy kiểm chứng Airflow 3 REST API v2 PoC"
	@echo "  make generate-dags - Sinh manifest 32 DAG doanh nghiệp thuộc 4 nhóm nghiệp vụ"
	@echo "  make demo-seed     - Khởi tạo & nạp dữ liệu mẫu 35 DAGs + lỗi E-01 vào DB"
	@echo "  make benchmark     - Chạy benchmark hiệu năng đồng bộ 50 DAGs (p95 <= 5s) & Chaos test"
	@echo "  make test          - Chạy toàn bộ Unit Test & Integration Test bằng pytest"

env:
	@python -c "import os, shutil; shutil.copyfile('.env.example', '.env') if not os.path.exists('.env') else print('.env already exists')"

infra-up: env
	docker compose up -d --build

infra-down:
	docker compose down

infra-ps:
	docker compose ps

infra-logs:
	docker compose logs -f airflow-apiserver airflow-scheduler airflow-dag-processor

infra-reset:
	docker compose down -v --remove-orphans

db-upgrade:
	cd backend && python -m alembic upgrade head

poc:
	python scripts/poc_airflow_api.py --mode mock

generate-dags:
	python airflow/generator/dag_factory.py

demo-seed:
	python scripts/prepare_demo_env.py --mode offline-seed

benchmark:
	python evaluation/benchmarks/sync_reliability_benchmark.py

test:
	cd backend && python -m pytest -v
