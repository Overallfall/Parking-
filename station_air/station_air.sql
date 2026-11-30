-- Station Air : creation de la base et des tables (MySQL / MariaDB, XAMPP)
CREATE DATABASE IF NOT EXISTS `station_air` DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
USE `station_air`;

CREATE TABLE IF NOT EXISTS `mesures` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `date_heure` datetime NOT NULL DEFAULT current_timestamp(),
  `gaz` int(11) NOT NULL,
  `temperature` float DEFAULT NULL,
  `humidite` float DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `date_heure` (`date_heure`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE IF NOT EXISTS `alertes` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `date_heure` datetime NOT NULL DEFAULT current_timestamp(),
  `type_evenement` enum('ALERTE','FIN_ALERTE') NOT NULL,
  `gaz` int(11) NOT NULL,
  `seuil` int(11) NOT NULL,
  `temperature` float DEFAULT NULL,
  `humidite` float DEFAULT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
