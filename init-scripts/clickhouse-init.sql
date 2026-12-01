CREATE DATABASE IF NOT EXISTS bionicpro_olap;

-- Витрина отчётности в разрезе пользователей и дат
CREATE TABLE IF NOT EXISTS bionicpro_olap.user_reports_mart
(
    user_id String,
    full_name String,
    email String,
    prosthesis_model String,
    serial_number String,
    report_date Date,
    total_actions UInt32,
    avg_myo_signal_mv Float64,
    avg_response_time_ms Float64,
    min_battery_level UInt8,
    updated_at DateTime DEFAULT now()
)
ENGINE = ReplacingMergeTree(updated_at)
ORDER BY (user_id, report_date);

-- Таблица контроля последнего обработанного Airflow периода
CREATE TABLE IF NOT EXISTS bionicpro_olap.etl_metadata
(
    pipeline_name String,
    last_processed_date Date,
    updated_at DateTime DEFAULT now()
)
ENGINE = ReplacingMergeTree(updated_at)
ORDER BY pipeline_name;