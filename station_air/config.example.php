<?php
// Réglages de connexion à la base (valeurs par défaut de XAMPP)
// Copier ce fichier en "config.php" puis adapter les valeurs.
const DB_HOTE = 'localhost';
const DB_NOM  = 'station_air';
const DB_USER = 'root';
const DB_PASS = '';              // XAMPP : pas de mot de passe par défaut

// Doit être identique à CLE_SECRETE dans le code de l'ESP32
const CLE_SECRETE = 'CHANGER_MOI';

date_default_timezone_set('Europe/Paris');

function connexion(): PDO {
    $pdo = new PDO(
        'mysql:host=' . DB_HOTE . ';dbname=' . DB_NOM . ';charset=utf8mb4',
        DB_USER,
        DB_PASS,
        [PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION]
    );
    // Heure de Paris pour la date enregistrée (même heure que le PC)
    $pdo->exec("SET time_zone = '" . date('P') . "'");
    return $pdo;
}
