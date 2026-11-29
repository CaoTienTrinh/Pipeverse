ARG AIRFLOW_IMAGE_NAME=apache/airflow:3.3.0-python3.11
FROM ${AIRFLOW_IMAGE_NAME}

USER root

# Tạo sẵn cấu trúc thư mục cho DAGs, Generator và Failure Cases của Pipeverse
RUN mkdir -p /opt/airflow/dags \
             /opt/airflow/logs \
             /opt/airflow/config \
             /opt/airflow/plugins \
             /opt/airflow/generator \
             /opt/airflow/failure_cases \
    && chown -R 50000:0 /opt/airflow

USER airflow

# Cho phép import các helper module trong /opt/airflow (vd: failure_cases, generator)
ENV PYTHONPATH="/opt/airflow:${PYTHONPATH}"
