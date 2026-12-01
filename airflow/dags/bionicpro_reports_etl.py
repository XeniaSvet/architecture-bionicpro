from datetime import datetime, timedelta
import psycopg2
import requests
from airflow import DAG
from airflow.operators.python import PythonOperator

PG_CONFIG = {
    "host": "data_db",
    "port": 5432,
    "dbname": "bionicpro_db",
    "user": "bionic_user",
    "password": "bionic_password",
}

CLICKHOUSE_URL = "http://clickhouse:8123/"
CLICKHOUSE_AUTH = ("default", "")


def run_ch_query(query: str, data=None):
    params = {"query": query}
    resp = requests.post(
        CLICKHOUSE_URL,
        params=params,
        data=data.encode("utf-8") if data else None,
        auth=CLICKHOUSE_AUTH,
        timeout=15,
    )
    resp.raise_for_status()
    return resp.text


def extract_transform_load(**context):
    # 1. Извлекаем данные из CRM и агрегируем телеметрию из PostgreSQL по пользователям и дням
    conn = psycopg2.connect(**PG_CONFIG)
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    c.user_id,
                    c.full_name,
                    c.email,
                    c.prosthesis_model,
                    c.serial_number,
                    DATE(t.recorded_at) AS report_date,
                    COUNT(t.id) AS total_actions,
                    ROUND(AVG(t.myo_signal_mv)::numeric, 2) AS avg_myo_signal_mv,
                    ROUND(AVG(t.response_time_ms)::numeric, 2) AS avg_response_time_ms,
                    MIN(t.battery_level) AS min_battery_level
                FROM crm.clients c
                JOIN telemetry.sensor_logs t ON c.user_id = t.user_id
                GROUP BY
                    c.user_id,
                    c.full_name,
                    c.email,
                    c.prosthesis_model,
                    c.serial_number,
                    DATE(t.recorded_at)
                ORDER BY c.user_id, report_date;
                """
            )
            rows = cur.fetchall()
    finally:
        conn.close()

    if not rows:
        return

    # 2. Загружаем готовую витрину в ClickHouse
    values_sql = []
    max_date = None
    for row in rows:
        (
            user_id,
            full_name,
            email,
            prosthesis_model,
            serial_number,
            report_date,
            total_actions,
            avg_myo,
            avg_resp,
            min_bat,
        ) = row
        date_str = report_date.strftime("%Y-%m-%d")
        if max_date is None or date_str > max_date:
            max_date = date_str

        values_sql.append(
            f"('{user_id}', '{full_name}', '{email}', '{prosthesis_model}', "
            f"'{serial_number}', '{date_str}', {int(total_actions)}, "
            f"{float(avg_myo)}, {float(avg_resp)}, {int(min_bat)}, now())"
        )

    insert_query = (
        "INSERT INTO bionicpro_olap.user_reports_mart "
        "(user_id, full_name, email, prosthesis_model, serial_number, "
        "report_date, total_actions, avg_myo_signal_mv, avg_response_time_ms, "
        "min_battery_level, updated_at) VALUES " + ", ".join(values_sql)
    )
    run_ch_query(insert_query)

    # 3. Фиксируем границу обработанного периода, чтобы API не отдавал необработанные даты
    if max_date:
        meta_query = (
            "INSERT INTO bionicpro_olap.etl_metadata "
            "(pipeline_name, last_processed_date, updated_at) VALUES "
            f"('bionicpro_reports_etl', '{max_date}', now())"
        )
        run_ch_query(meta_query)


default_args = {
    "owner": "bionicpro",
    "depends_on_past": False,
    "retries": 1,
    "retry_delay": timedelta(minutes=2),
}

with DAG(
    dag_id="bionicpro_reports_etl",
    default_args=default_args,
    description="ETL из CRM и PostgreSQL телеметрии в витрину ClickHouse",
    schedule="@hourly",
    start_date=datetime(2026, 11, 1),
    catchup=False,
    tags=["bionicpro", "etl", "reports"],
) as dag:
    etl_task = PythonOperator(
        task_id="build_user_reports_mart",
        python_callable=extract_transform_load,
    )