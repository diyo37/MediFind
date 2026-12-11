-- MediFind MySQL Schema (Phase 3)
-- Database: medifind_db

CREATE DATABASE IF NOT EXISTS medifind_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE medifind_db;

CREATE TABLE IF NOT EXISTS users (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(120) NOT NULL,
    email VARCHAR(160) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('customer', 'pharmacy') NOT NULL DEFAULT 'customer',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS pharmacies (
    pharmacy_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL UNIQUE,
    shop_name VARCHAR(160) NOT NULL,
    license_no VARCHAR(80) NOT NULL,
    address VARCHAR(255) NOT NULL,
    city VARCHAR(100) NOT NULL,
    phone VARCHAR(40) NOT NULL,
    CONSTRAINT fk_pharmacies_user
        FOREIGN KEY (user_id) REFERENCES users(user_id)
        ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS medicines (
    medicine_id INT AUTO_INCREMENT PRIMARY KEY,
    brand_name VARCHAR(160) NOT NULL,
    generic_name VARCHAR(180) NOT NULL,
    active_ingredient VARCHAR(140) NOT NULL,
    strength VARCHAR(60) NOT NULL,
    dosage_form VARCHAR(60) NOT NULL,
    route VARCHAR(60) NOT NULL,
    release_type VARCHAR(60) NOT NULL,
    manufacturer VARCHAR(140) NOT NULL DEFAULT 'Generic / Unspecified',
    INDEX idx_brand_name (brand_name),
    INDEX idx_generic_name (generic_name),
    INDEX idx_equivalence_attrs (
        active_ingredient,
        strength,
        dosage_form,
        route,
        release_type
    )
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS medicine_aliases (
    alias_id INT AUTO_INCREMENT PRIMARY KEY,
    medicine_id INT NOT NULL,
    alias_text VARCHAR(160) NOT NULL,
    alias_type VARCHAR(40) NOT NULL DEFAULT 'synonym',
    INDEX idx_alias_text (alias_text),
    UNIQUE KEY uq_medicine_alias (medicine_id, alias_text),
    CONSTRAINT fk_aliases_medicine
        FOREIGN KEY (medicine_id) REFERENCES medicines(medicine_id)
        ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS pharmacy_inventory (
    inventory_id INT AUTO_INCREMENT PRIMARY KEY,
    pharmacy_id INT NOT NULL,
    medicine_id INT NOT NULL,
    stock_qty INT NOT NULL DEFAULT 0,
    price DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    is_available TINYINT(1) NOT NULL DEFAULT 0,
    last_updated DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_pharmacy_medicine (pharmacy_id, medicine_id),
    CONSTRAINT fk_inventory_pharmacy
        FOREIGN KEY (pharmacy_id) REFERENCES pharmacies(pharmacy_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_inventory_medicine
        FOREIGN KEY (medicine_id) REFERENCES medicines(medicine_id)
        ON DELETE CASCADE
) ENGINE=InnoDB;
