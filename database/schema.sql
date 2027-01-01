CREATE DATABASE IF NOT EXISTS predifix_ai;
USE predifix_ai;

CREATE TABLE IF NOT EXISTS machines (
    machine_id VARCHAR(30) PRIMARY KEY,
    machine_name VARCHAR(100) NOT NULL,
    department VARCHAR(80) NOT NULL DEFAULT 'Manufacturing',
    temperature DECIMAL(6,2) NOT NULL,
    vibration DECIMAL(6,2) NOT NULL,
    pressure DECIMAL(6,2) NOT NULL,
    runtime_hours INT NOT NULL,
    last_service DATE NULL
);

CREATE TABLE IF NOT EXISTS sensor_readings (
    reading_id INT AUTO_INCREMENT PRIMARY KEY,
    machine_id VARCHAR(30) NOT NULL,
    recorded_at DATETIME NOT NULL,
    temperature DECIMAL(6,2) NOT NULL,
    vibration DECIMAL(6,2) NOT NULL,
    pressure DECIMAL(6,2) NOT NULL,
    runtime_hours INT NOT NULL,
    FOREIGN KEY (machine_id) REFERENCES machines(machine_id)
);

CREATE TABLE IF NOT EXISTS maintenance_logs (
    log_id INT AUTO_INCREMENT PRIMARY KEY,
    log_date DATE NOT NULL,
    machine_id VARCHAR(30) NOT NULL,
    event_description VARCHAR(500) NOT NULL,
    action_taken VARCHAR(500) NOT NULL,
    technician VARCHAR(100) NOT NULL,
    downtime_hours DECIMAL(5,2) NOT NULL DEFAULT 0.00,
    maintenance_cost_inr DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    FOREIGN KEY (machine_id) REFERENCES machines(machine_id)
);

CREATE TABLE IF NOT EXISTS maintenance_tasks (
    task_id VARCHAR(30) PRIMARY KEY,
    machine_id VARCHAR(30) NOT NULL,
    title VARCHAR(200) NOT NULL,
    priority ENUM('High', 'Medium', 'Low') NOT NULL,
    scheduled_date DATE NOT NULL,
    technician VARCHAR(100) NOT NULL,
    status ENUM('Pending', 'In Progress', 'Completed') NOT NULL DEFAULT 'Pending',
    notes VARCHAR(500) NULL,
    FOREIGN KEY (machine_id) REFERENCES machines(machine_id)
);

CREATE TABLE IF NOT EXISTS uploaded_documents (
    doc_id VARCHAR(40) PRIMARY KEY,
    filename VARCHAR(255) NOT NULL,
    file_type VARCHAR(20) NOT NULL,
    uploaded_at DATETIME NOT NULL,
    records_extracted INT NOT NULL DEFAULT 0,
    summary TEXT NULL
);
