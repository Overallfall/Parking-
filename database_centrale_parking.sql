-- ============================================================================
-- BASE DE DONNÉES CENTRALE DU PARKING INTELLIGENT (SmartParking)
-- Fichier : database_centrale_parking.sql
-- 
-- Cette base unique regroupe l'ensemble des 4 missions du projet :
--   1. Mission 7 : Accès Visiteurs & Paiement (ESP32, Tickets, Caisses)
--   2. Mission 4 : Détection des Places & Panneau (Zone A & B, Noha)
--   3. Mission Environnement : Station Qualité de l'Air (Gaz, Température, Humidité)
--   4. Mission Abonnés : Contrôle d'accès par Badge RFID (RC522)
-- ============================================================================

CREATE DATABASE IF NOT EXISTS `parking`
  DEFAULT CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE `parking`;

-- ----------------------------------------------------------------------------
-- MODULE 1 : ACCÈS VISITEURS ET PAIEMENT (Mission 7)
-- ----------------------------------------------------------------------------
-- Tickets générés à l'entrée par l'ESP32 et vérifiés à la sortie
CREATE TABLE IF NOT EXISTS `tickets` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `code` CHAR(4) NOT NULL,
  `plaque` VARCHAR(20) DEFAULT NULL,
  `entree` DATETIME NOT NULL,
  `sortie` DATETIME DEFAULT NULL,
  `paye_le` DATETIME DEFAULT NULL,
  `montant_cents` INT UNSIGNED NOT NULL DEFAULT 0,
  `statut` ENUM('en_cours', 'paye', 'sorti') NOT NULL DEFAULT 'en_cours',
  `cree_le` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `maj_le` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_code` (`code`),
  KEY `idx_code_statut` (`code`, `statut`),
  KEY `idx_statut` (`statut`),
  KEY `idx_sortie` (`sortie`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Journal des actions (entrées, paiements, sorties, refus)
CREATE TABLE IF NOT EXISTS `evenements` (
  `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  `type` VARCHAR(32) NOT NULL,
  `ticket_id` INT UNSIGNED DEFAULT NULL,
  `code` CHAR(4) DEFAULT NULL,
  `message` VARCHAR(255) NOT NULL,
  `cree_le` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_cree_le` (`cree_le`),
  KEY `idx_type` (`type`),
  CONSTRAINT `fk_evenement_ticket`
    FOREIGN KEY (`ticket_id`) REFERENCES `tickets` (`id`)
    ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- État de vie / heartbeat de la borne ESP32
CREATE TABLE IF NOT EXISTS `borne_etat` (
  `id` TINYINT UNSIGNED NOT NULL,
  `derniere_vue` DATETIME NOT NULL,
  `ip` VARCHAR(45) DEFAULT NULL,
  `rssi` INT DEFAULT NULL,
  `uptime_s` BIGINT UNSIGNED DEFAULT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


-- ----------------------------------------------------------------------------
-- MODULE 2 : DÉTECTION DES PLACES ET PANNEAU D'AFFICHAGE (Mission 4 - Noha)
-- ----------------------------------------------------------------------------
-- État en direct des 6 places du parking (Zones A et B)
CREATE TABLE IF NOT EXISTS `places` (
  `zone` CHAR(1) NOT NULL,
  `numero` INT NOT NULL,
  `occupee` TINYINT(1) NOT NULL DEFAULT 0, -- 0 = libre, 1 = occupée
  `maj` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`zone`, `numero`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Historique des mouvements de stationnement (statistiques de fréquentation)
CREATE TABLE IF NOT EXISTS `historique_places` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `date` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `zone` CHAR(1) NOT NULL,
  `numero` INT NOT NULL,
  `occupee` TINYINT(1) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_historique_zone` (`zone`, `id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Messages envoyés et affichés sur le panneau LCD d'entrée
CREATE TABLE IF NOT EXISTS `messages_panneau` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `date` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `texte` VARCHAR(255) NOT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Initialisation par défaut des 6 places du parking (3 en Zone A, 3 en Zone B)
INSERT INTO `places` (`zone`, `numero`, `occupee`, `maj`) VALUES
  ('A', 1, 0, NOW()),
  ('A', 2, 0, NOW()),
  ('A', 3, 0, NOW()),
  ('B', 1, 0, NOW()),
  ('B', 2, 0, NOW()),
  ('B', 3, 0, NOW())
ON DUPLICATE KEY UPDATE `zone` = `zone`;


-- ----------------------------------------------------------------------------
-- MODULE 3 : SURVEILLANCE QUALITÉ DE L'AIR (Mission Station Air)
-- ----------------------------------------------------------------------------
-- Relevés périodiques des capteurs environnementaux
CREATE TABLE IF NOT EXISTS `mesures_air` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `date_heure` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `gaz` INT NOT NULL,
  `temperature` FLOAT DEFAULT NULL,
  `humidite` FLOAT DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_mesures_date` (`date_heure`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Journal des alertes en cas de dépassement de seuil critique de gaz
CREATE TABLE IF NOT EXISTS `alertes_air` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `date_heure` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `type_evenement` ENUM('ALERTE', 'FIN_ALERTE') NOT NULL,
  `gaz` INT NOT NULL,
  `seuil` INT NOT NULL,
  `temperature` FLOAT DEFAULT NULL,
  `humidite` FLOAT DEFAULT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


-- ----------------------------------------------------------------------------
-- MODULE 4 : GESTION DES ABONNÉS RFID (Mission Contrôle d'Accès Abonnés)
-- ----------------------------------------------------------------------------
-- Table des usagers disposant d'un badge RFID
CREATE TABLE IF NOT EXISTS `abonnes` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `uid_rfid` VARCHAR(32) NOT NULL UNIQUE,
  `nom` VARCHAR(50) NOT NULL,
  `prenom` VARCHAR(50) NOT NULL,
  `immatriculation` VARCHAR(20) DEFAULT NULL,
  `actif` TINYINT(1) NOT NULL DEFAULT 1,
  `cree_le` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_uid_rfid` (`uid_rfid`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Historique des passages abonnés aux barrières
CREATE TABLE IF NOT EXISTS `acces_abonnes` (
  `id` INT UNSIGNED NOT NULL AUTO_INCREMENT,
  `abonne_id` INT UNSIGNED NOT NULL,
  `date_heure` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `sens` ENUM('ENTREE', 'SORTIE') NOT NULL,
  PRIMARY KEY (`id`),
  CONSTRAINT `fk_acces_abonne`
    FOREIGN KEY (`abonne_id`) REFERENCES `abonnes` (`id`)
    ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Badges d'exemple pour tests immédiats du lecteur RC522
INSERT INTO `abonnes` (`uid_rfid`, `nom`, `prenom`, `immatriculation`, `actif`) VALUES
  ('A1B2C3D4', 'Dupont', 'Jean', 'AB-123-CD', 1),
  ('E5F60718', 'Martin', 'Sophie', 'EF-456-GH', 1)
ON DUPLICATE KEY UPDATE `uid_rfid` = `uid_rfid`;


-- ----------------------------------------------------------------------------
-- VUES DE COMPATIBILITÉ (Permet aux scripts existants de fonctionner sans modif)
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW `historique` AS SELECT * FROM `historique_places`;
CREATE OR REPLACE VIEW `messages` AS SELECT * FROM `messages_panneau`;
CREATE OR REPLACE VIEW `mesures` AS SELECT * FROM `mesures_air`;
CREATE OR REPLACE VIEW `alertes` AS SELECT * FROM `alertes_air`;
