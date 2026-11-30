<?php
// Reçoit les données envoyées par l'ESP32 et les enregistre dans la base.
//  - type ALERTE / FIN_ALERTE -> table "alertes"
//  - type MESURE              -> table "mesures"
require __DIR__ . '/config.php';

header('Content-Type: text/plain; charset=utf-8');

// 1) Vérification de la clé secrète
if (($_POST['cle'] ?? '') !== CLE_SECRETE) {
    http_response_code(403);
    exit('Cle invalide');
}

// 2) Vérification du type d'événement
$type = $_POST['type'] ?? '';
if (!in_array($type, ['ALERTE', 'FIN_ALERTE', 'MESURE'], true)) {
    http_response_code(400);
    exit('Type invalide');
}

// 3) Lecture des valeurs (temp / hum peuvent être vides si le DHT11 est en erreur)
$gaz   = (int)($_POST['gaz']   ?? 0);
$seuil = (int)($_POST['seuil'] ?? 0);
$temp  = (isset($_POST['temp']) && $_POST['temp'] !== '') ? (float)$_POST['temp'] : null;
$hum   = (isset($_POST['hum'])  && $_POST['hum']  !== '') ? (float)$_POST['hum']  : null;

// 4) Enregistrement (requêtes préparées : protège contre les injections SQL)
try {
    $pdo = connexion();

    if ($type === 'MESURE') {
        $req = $pdo->prepare('INSERT INTO mesures (gaz, temperature, humidite) VALUES (?, ?, ?)');
        $req->execute([$gaz, $temp, $hum]);

        // De temps en temps, on supprime les mesures de plus de 7 jours
        if (random_int(1, 200) === 1) {
            $pdo->exec("DELETE FROM mesures WHERE date_heure < (NOW() - INTERVAL 7 DAY)");
        }
    } else {
        $req = $pdo->prepare(
            'INSERT INTO alertes (type_evenement, gaz, seuil, temperature, humidite)
             VALUES (?, ?, ?, ?, ?)'
        );
        $req->execute([$type, $gaz, $seuil, $temp, $hum]);
    }
    echo 'OK';
} catch (PDOException $e) {
    http_response_code(500);
    echo 'Erreur base de donnees';
}
