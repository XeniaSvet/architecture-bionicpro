-- Схема CRM (данные клиентов и их протезов)
CREATE SCHEMA IF NOT EXISTS crm;

CREATE TABLE IF NOT EXISTS crm.clients (
    user_id VARCHAR(64) PRIMARY KEY,
    full_name VARCHAR(150) NOT NULL,
    email VARCHAR(150) NOT NULL,
    prosthesis_model VARCHAR(100) NOT NULL,
    serial_number VARCHAR(50) NOT NULL,
    installed_at DATE NOT NULL
);

INSERT INTO crm.clients (user_id, full_name, email, prosthesis_model, serial_number, installed_at) VALUES
('prothetic1', 'Иван Петров', 'prothetic1@example.com', 'BionicHand X1', 'BP-2026-001', '2026-01-15'),
('prothetic2', 'Анна Смирнова', 'prothetic2@example.com', 'BionicHand Pro', 'BP-2026-002', '2026-02-10'),
('prothetic3', 'Дмитрий Волков', 'prothetic3@example.com', 'BionicArm Ultra', 'BP-2026-003', '2026-03-05')
ON CONFLICT (user_id) DO NOTHING;

-- Схема телеметрии (сырые данные с датчиков протезов)
CREATE SCHEMA IF NOT EXISTS telemetry;

CREATE TABLE IF NOT EXISTS telemetry.sensor_logs (
    id SERIAL PRIMARY KEY,
    user_id VARCHAR(64) NOT NULL,
    recorded_at TIMESTAMP NOT NULL,
    action_type VARCHAR(50) NOT NULL,
    myo_signal_mv NUMERIC(6, 2) NOT NULL,
    response_time_ms INTEGER NOT NULL,
    battery_level INTEGER NOT NULL
);

INSERT INTO telemetry.sensor_logs (user_id, recorded_at, action_type, myo_signal_mv, response_time_ms, battery_level) VALUES
('prothetic1', '2026-11-28 10:15:00', 'grip', 1.45, 68, 92),
('prothetic1', '2026-11-28 11:20:00', 'release', 1.30, 72, 88),
('prothetic1', '2026-11-29 09:05:00', 'pinch', 1.62, 65, 95),
('prothetic1', '2026-11-29 14:40:00', 'grip', 1.50, 74, 81),
('prothetic2', '2026-11-28 12:00:00', 'grip', 1.80, 61, 90),
('prothetic2', '2026-11-29 16:30:00', 'rotate', 1.75, 64, 84),
('prothetic3', '2026-11-29 10:10:00', 'grip', 1.20, 80, 76);