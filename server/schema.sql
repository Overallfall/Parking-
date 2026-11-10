-- =====================================================================
--  Base de donnees du projet "Parking intelligent" - BTS CIEL
--  Execution :  mysql -u root -p < schema.sql
--  (ou plus simple : python init_db.py)
-- =====================================================================

CREATE DATABASE IF NOT EXISTS parking
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE parking;

-- Un ticket = un vehicule. Il occupe une place tant qu'il n'est pas sorti.
CREATE TABLE IF NOT EXISTS tickets (
  id            INT UNSIGNED NOT NULL AUTO_INCREMENT,
  code          CHAR(4)      NOT NULL,
  plaque        VARCHAR(20)  DEFAULT NULL,
  entree        DATETIME     NOT NULL,
  sortie        DATETIME     DEFAULT NULL,
  paye_le       DATETIME     DEFAULT NULL,
  montant_cents INT UNSIGNED NOT NULL DEFAULT 0,
  statut        ENUM('en_cours', 'paye', 'sorti') NOT NULL DEFAULT 'en_cours',
  cree_le       DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  maj_le        DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
                             ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_code (code),
  KEY idx_code_statut (code, statut),
  KEY idx_statut (statut),
  KEY idx_sortie (sortie)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4;

-- Journal des actions (entrees, paiements, sorties, refus).
CREATE TABLE IF NOT EXISTS evenements (  id        BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  type      VARCHAR(32)     NOT NULL,
  ticket_id INT UNSIGNED    DEFAULT NULL,
  code      CHAR(4)         DEFAULT NULL,
  message   VARCHAR(255)    NOT NULL,
  cree_le   DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_cree_le (cree_le),
  KEY idx_type (type),
  CONSTRAINT fk_evenement_ticket
    FOREIGN KEY (ticket_id) REFERENCES tickets (id)
    ON DELETE SET NULL
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4;

-- Dernier signe de vie de la borne ESP32 (une seule ligne, id = 1).
CREATE TABLE IF NOT EXISTS borne_etat (
  id           TINYINT UNSIGNED NOT NULL,
  derniere_vue DATETIME         NOT NULL,
  ip           VARCHAR(45)      DEFAULT NULL,
  rssi         INT              DEFAULT NULL,
  uptime_s     BIGINT UNSIGNED  DEFAULT NULL,
  PRIMARY KEY (id)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4;
