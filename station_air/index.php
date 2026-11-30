<?php
require __DIR__ . '/config.php';

// >>> Mets ici la MÊME valeur que SEUIL_DECLENCHEMENT dans le code de l'ESP32 <<<
const SEUIL = 500;

// Périodes proposées : intervalle SQL, regroupement des points (en secondes), format des heures
$plages = [
    '10m' => ['label' => '10 min', 'sql' => '10 MINUTE', 'pas' => 10,  'fmt' => 'H:i:s'],
    '1h'  => ['label' => '1 h',    'sql' => '1 HOUR',    'pas' => 30,  'fmt' => 'H:i:s'],
    '6h'  => ['label' => '6 h',    'sql' => '6 HOUR',    'pas' => 120, 'fmt' => 'H:i'],
    '24h' => ['label' => '24 h',   'sql' => '24 HOUR',   'pas' => 300, 'fmt' => 'd/m H:i'],
];
$p = $_GET['p'] ?? '10m';
if (!isset($plages[$p])) $p = '10m';
$pl = $plages[$p];

function e($v): string { return htmlspecialchars((string)$v, ENT_QUOTES, 'UTF-8'); }
function borne(float $v, float $min, float $max): float { return max($min, min($v, $max)); }
function nb($v, int $dec = 0): string { return $v === null ? '—' : number_format((float)$v, $dec, ',', ' '); }
function duree(?int $s): string {
    if ($s === null) return 'en cours';
    if ($s < 60) return $s . ' s';
    if ($s < 3600) return floor($s / 60) . ' min ' . ($s % 60) . ' s';
    return floor($s / 3600) . ' h ' . floor(($s % 3600) / 60) . ' min';
}

// ---------- Export CSV (bouton "Exporter") ----------
$exp = $_GET['export'] ?? null;
if ($exp === 'mesures' || $exp === 'alertes') {
    try {
        $pdo = connexion();
        header('Content-Type: text/csv; charset=utf-8');
        header('Content-Disposition: attachment; filename="' . $exp . '_' . date('Ymd_His') . '.csv"');
        $out = fopen('php://output', 'w');
        fwrite($out, "\xEF\xBB\xBF");   // pour qu'Excel affiche bien les accents
        if ($exp === 'mesures') {
            fputcsv($out, ['date_heure', 'gaz', 'temperature', 'humidite'], ';');
            $r = $pdo->query("SELECT date_heure, gaz, temperature, humidite FROM mesures ORDER BY date_heure LIMIT 100000");
        } else {
            fputcsv($out, ['date_heure', 'evenement', 'gaz', 'seuil', 'temperature', 'humidite'], ';');
            $r = $pdo->query("SELECT date_heure, type_evenement, gaz, seuil, temperature, humidite FROM alertes ORDER BY date_heure");
        }
        while ($row = $r->fetch(PDO::FETCH_NUM)) fputcsv($out, $row, ';');
    } catch (PDOException $ex) {
        http_response_code(500);
        echo 'Erreur base de donnees';
    }
    exit;
}

$erreur   = null;
$recentes = [];     // 15 dernières mesures (la plus récente en premier)
$serie    = [];     // points du graphique (regroupés)
$st       = null;   // statistiques sur la période
$alertes  = [];     // événements (le plus récent en premier)
$nbAlertesPlage = 0;
$gazMax   = null;
$nbMesures = 0;

try {
    $pdo = connexion();
    $pas = (int)$pl['pas'];
    $sql = $pl['sql'];

    $recentes = $pdo->query(
        "SELECT gaz, temperature, humidite,
                DATE_FORMAT(date_heure, '%d/%m/%Y') AS jour,
                DATE_FORMAT(date_heure, '%H:%i:%s') AS heure,
                TIMESTAMPDIFF(SECOND, date_heure, NOW()) AS age
         FROM mesures ORDER BY date_heure DESC, id DESC LIMIT 15"
    )->fetchAll(PDO::FETCH_ASSOC);

    $serie = $pdo->query(
        "SELECT (UNIX_TIMESTAMP(date_heure) DIV $pas) * $pas AS t,
                MAX(gaz) AS gaz, AVG(temperature) AS temperature, AVG(humidite) AS humidite
         FROM mesures
         WHERE date_heure >= (NOW() - INTERVAL $sql)
         GROUP BY t ORDER BY t"
    )->fetchAll(PDO::FETCH_ASSOC);

    $st = $pdo->query(
        "SELECT COUNT(*) AS nb, MIN(gaz) AS gmin, AVG(gaz) AS gmoy, MAX(gaz) AS gmax,
                AVG(temperature) AS tmoy, MIN(temperature) AS tmin, MAX(temperature) AS tmax,
                AVG(humidite) AS hmoy
         FROM mesures WHERE date_heure >= (NOW() - INTERVAL $sql)"
    )->fetch(PDO::FETCH_ASSOC);

    $alertes = $pdo->query(
        "SELECT type_evenement, gaz, seuil, temperature, humidite,
                UNIX_TIMESTAMP(date_heure) AS ts,
                DATE_FORMAT(date_heure, '%d/%m/%Y') AS jour,
                DATE_FORMAT(date_heure, '%H:%i:%s') AS heure,
                TIMESTAMPDIFF(SECOND, date_heure, NOW()) AS age
         FROM alertes ORDER BY date_heure DESC, id DESC LIMIT 50"
    )->fetchAll(PDO::FETCH_ASSOC);

    $nbAlertesPlage = (int)$pdo->query(
        "SELECT COUNT(*) FROM alertes WHERE type_evenement = 'ALERTE' AND date_heure >= (NOW() - INTERVAL $sql)"
    )->fetchColumn();

    $gazMax    = $pdo->query("SELECT MAX(gaz) FROM mesures")->fetchColumn();
    $nbMesures = (int)$pdo->query("SELECT COUNT(*) FROM mesures")->fetchColumn();
} catch (PDOException $ex) {
    $erreur = "Impossible de lire la base de données. Vérifie que MySQL est démarré dans XAMPP et que le script SQL (alertes + mesures) a été exécuté.";
}

// ---------- Durée de chaque alerte (ALERTE -> FIN_ALERTE suivant) ----------
$asc = array_reverse($alertes);
foreach ($asc as $i => $ev) {
    $asc[$i]['duree'] = null;
    if ($ev['type_evenement'] !== 'ALERTE') continue;
    for ($j = $i + 1; $j < count($asc); $j++) {
        if ($asc[$j]['type_evenement'] === 'FIN_ALERTE') {
            $asc[$i]['duree'] = (int)$asc[$j]['ts'] - (int)$ev['ts'];
            break;
        }
    }
}
$alertes = array_reverse($asc);

// ---------- État du système (déduit de la base) ----------
$derniere = $recentes[0] ?? null;
$enLigne  = $derniere !== null && (int)$derniere['age'] <= 40;

$derniereAlerte = $alertes[0] ?? null;
$alerteActive = $derniereAlerte !== null
    && $derniereAlerte['type_evenement'] === 'ALERTE'
    && ($enLigne || (int)$derniereAlerte['age'] <= 40);

$pic = $enLigne && !$alerteActive && (int)$derniere['gaz'] > SEUIL;

if ($derniere === null && !$alerteActive) {
    [$cls, $ico, $titre, $sous] = ['warn', '📡', "En attente de l’ESP32", 'Aucune mesure reçue pour le moment'];
} elseif ($alerteActive) {
    [$cls, $ico, $titre, $sous] = ['bad', '🚨', 'ALERTE GAZ', 'Ventilateur et sirène activés, aérez et quittez la zone'];
} elseif (!$enLigne) {
    [$cls, $ico, $titre, $sous] = ['warn', '📡', 'ESP32 hors ligne', 'Dernière mesure le ' . $derniere['jour'] . ' à ' . $derniere['heure']];
} elseif ($pic) {
    [$cls, $ico, $titre, $sous] = ['warn', '⚠️', 'Pic détecté', 'Le gaz dépasse le seuil, confirmation en cours…'];
} else {
    [$cls, $ico, $titre, $sous] = ['ok', '✅', 'Air normal', 'Aucun gaz dangereux détecté'];
}

// ---------- Valeurs affichées ----------
$gaz  = $derniere ? (int)$derniere['gaz'] : null;
$temp = ($derniere && $derniere['temperature'] !== null) ? (float)$derniere['temperature'] : null;
$hum  = ($derniere && $derniere['humidite']    !== null) ? (float)$derniere['humidite']    : null;

$C = 389.6;
$decalage = $gaz === null ? $C : $C * (1 - borne($gaz / 4095, 0, 1));
$ang = min(SEUIL / 4095, 1) * 2 * M_PI;
$tick = [
    'x1' => 75 + 55 * cos($ang), 'y1' => 75 + 55 * sin($ang),
    'x2' => 75 + 69 * cos($ang), 'y2' => 75 + 69 * sin($ang),
];

function labelTemp(float $t): string {
    if ($t < 16) return 'Frais';
    if ($t < 26) return 'Confortable';
    if ($t < 32) return 'Chaud';
    return 'Très chaud';
}
function labelHum(float $h): string {
    if ($h < 30) return 'Air sec';
    if ($h <= 60) return 'Confortable';
    return 'Air humide';
}

// ---------- Données des graphiques ----------
$donnees = [
    'seuil'  => SEUIL,
    't'      => array_map(fn($r) => (int)$r['t'], $serie),
    'labels' => array_map(fn($r) => date($pl['fmt'], (int)$r['t']), $serie),
    'gaz'    => array_map(fn($r) => (int)$r['gaz'], $serie),
    'temp'   => array_map(fn($r) => $r['temperature'] === null ? null : round((float)$r['temperature'], 1), $serie),
    'hum'    => array_map(fn($r) => $r['humidite']    === null ? null : round((float)$r['humidite'], 0),    $serie),
    'ev'     => array_map(fn($a) => ['ts' => (int)$a['ts'], 'type' => $a['type_evenement']], $asc),
];
?>
<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title><?= $alerteActive ? '🚨 ALERTE GAZ' : 'Station Air · Historique' ?></title>
<style>
  :root{
    --bg1:#0b1220; --bg2:#16213a; --card:rgba(255,255,255,.06); --line:rgba(255,255,255,.10);
    --txt:#e8eefc; --mut:#8fa0c0; --accent:#38bdf8;
    --ok:#22c55e; --warn:#f59e0b; --bad:#ef4444; --state:var(--ok);
  }
  body.warn{ --state:var(--warn); }
  body.bad { --state:var(--bad); }
  *{ box-sizing:border-box; margin:0; padding:0; }
  body{
    min-height:100vh; color:var(--txt);
    font-family:-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
    background:radial-gradient(1200px 600px at 10% -10%, #1d3b6b55, transparent),
               linear-gradient(160deg,var(--bg1),var(--bg2));
    padding:18px 14px 40px; transition:background .6s;
  }
  body.bad{ background:radial-gradient(900px 500px at 50% -10%, #ef444455, transparent),
                       linear-gradient(160deg,#1a0b0f,#2a1218); }
  body.bad::before{ content:""; position:fixed; inset:0; pointer-events:none; z-index:5;
                    box-shadow:inset 0 0 0 6px #ef4444cc; animation:cadre 1s infinite; }
  @keyframes cadre{ 50%{ box-shadow:inset 0 0 0 6px transparent; } }
  .wrap{ max-width:900px; margin:0 auto; }

  header{ display:flex; align-items:center; justify-content:space-between; margin-bottom:16px; gap:10px; flex-wrap:wrap; }
  h1{ font-size:1.25rem; font-weight:700; letter-spacing:.3px; }
  h1 small{ display:block; font-size:.75rem; font-weight:400; color:var(--mut); margin-top:2px; }
  .conn{ display:flex; align-items:center; gap:8px; font-size:.8rem; color:var(--mut); }
  .dot{ width:10px; height:10px; border-radius:50%; background:var(--bad); }
  .dot.on{ background:var(--ok); animation:pulse 2s infinite; }
  @keyframes pulse{ 0%{box-shadow:0 0 0 0 #22c55e88} 100%{box-shadow:0 0 0 10px transparent} }

  .banner{
    display:flex; align-items:center; gap:16px; padding:18px 20px; border-radius:18px;
    background:linear-gradient(135deg, color-mix(in srgb,var(--state) 28%, transparent), var(--card));
    border:1px solid color-mix(in srgb,var(--state) 60%, transparent);
    margin-bottom:16px;
  }
  body.bad .banner{ animation:flash 1s infinite; }
  @keyframes flash{ 50%{ background:linear-gradient(135deg,#ef444499,#ef444433); } }
  .banner .ico{ font-size:2.4rem; line-height:1; }
  .banner .t{ font-size:1.25rem; font-weight:800; color:var(--state); }
  .banner .s{ font-size:.9rem; color:var(--mut); margin-top:3px; }

  .grid{ display:grid; grid-template-columns:repeat(auto-fit,minmax(250px,1fr)); gap:14px; }
  .card{
    background:var(--card); border:1px solid var(--line); border-radius:18px; padding:18px;
    backdrop-filter:blur(8px); -webkit-backdrop-filter:blur(8px);
  }
  .card h2{ font-size:.78rem; text-transform:uppercase; letter-spacing:1.2px; color:var(--mut); font-weight:600; margin-bottom:12px; }
  .full{ grid-column:1 / -1; }

  .gauge{ position:relative; width:150px; height:150px; margin:4px auto 10px; }
  .gauge svg{ transform:rotate(-90deg); }
  .gauge .bg{ stroke:rgba(255,255,255,.10); }
  .gauge .fg{ stroke:var(--state); }
  .gauge .tick{ stroke:#f59e0b; stroke-width:3; stroke-linecap:round; }
  .gauge .val{ position:absolute; inset:0; display:flex; flex-direction:column; align-items:center; justify-content:center; }
  .gauge .val b{ font-size:2rem; font-variant-numeric:tabular-nums; }
  .gauge .val span{ font-size:.72rem; color:var(--mut); }
  .meta{ display:flex; justify-content:space-between; font-size:.82rem; color:var(--mut); }
  .meta b{ color:var(--txt); font-variant-numeric:tabular-nums; }

  .big{ font-size:2.6rem; font-weight:800; font-variant-numeric:tabular-nums; line-height:1; }
  .big small{ font-size:1.1rem; font-weight:500; color:var(--mut); margin-left:4px; }
  .lbl{ margin:8px 0 12px; font-size:.9rem; color:var(--mut); }
  .bar{ height:8px; border-radius:6px; background:rgba(255,255,255,.10); overflow:hidden; }
  .bar i{ display:block; height:100%; border-radius:6px; }
  #bT{ background:linear-gradient(90deg,#38bdf8,#f59e0b,#ef4444); }
  #bH{ background:linear-gradient(90deg,#fbbf24,#38bdf8,#6366f1); }

  .row{ display:flex; align-items:center; justify-content:space-between; padding:10px 0; border-bottom:1px solid var(--line); gap:8px; }
  .row:last-child{ border-bottom:0; }
  .row span:first-child{ font-size:.92rem; }
  .row b{ font-variant-numeric:tabular-nums; }
  .pill{ padding:5px 14px; border-radius:999px; font-size:.76rem; font-weight:700; letter-spacing:.5px; white-space:nowrap; }
  .pill.off{ background:rgba(255,255,255,.08); color:var(--mut); }
  .pill.good{ background:#22c55e26; color:#86efac; }
  .pill.on{ background:var(--bad); color:#fff; animation:blink 1s infinite; }
  @keyframes blink{ 50%{ opacity:.55; } }

  .outils{ display:flex; align-items:center; gap:8px; flex-wrap:wrap; }
  .outils .tit{ font-size:.78rem; text-transform:uppercase; letter-spacing:1.2px; color:var(--mut); font-weight:600; margin-right:4px; }
  .outils .espace{ flex:1; }
  .chip{
    display:inline-block; padding:7px 15px; border-radius:999px; font-size:.82rem; font-weight:600;
    color:var(--txt); text-decoration:none; background:rgba(255,255,255,.07); border:1px solid var(--line);
  }
  .chip:hover{ background:rgba(255,255,255,.14); }
  .chip.actif{ background:var(--accent); color:#06223a; border-color:var(--accent); }

  canvas{ width:100%; height:210px; display:block; }

  .defil{ overflow-x:auto; }
  table{ width:100%; border-collapse:collapse; min-width:520px; }
  th{ text-align:left; font-size:.72rem; text-transform:uppercase; letter-spacing:1.1px; color:var(--mut);
      padding:10px 12px; border-bottom:1px solid var(--line); }
  td{ padding:10px 12px; border-bottom:1px solid var(--line); font-variant-numeric:tabular-nums; font-size:.92rem; }
  tr:last-child td{ border-bottom:0; }
  .badge{ display:inline-block; padding:4px 12px; border-radius:999px; font-size:.74rem; font-weight:700; }
  .badge.alerte{ background:#ef444433; color:#fca5a5; border:1px solid #ef444477; }
  .badge.fin{ background:#22c55e22; color:#86efac; border:1px solid #22c55e66; }
  .haut{ color:#fca5a5; font-weight:700; }
  .vide, .err{ padding:22px; text-align:center; color:var(--mut); }
  .err{ color:#fca5a5; }
  footer{ margin-top:18px; text-align:center; font-size:.75rem; color:var(--mut); }
</style>
</head>
<body class="<?= e($cls) ?>">
<div class="wrap">

  <header>
    <h1>Station Air<small>Historique · base de données</small></h1>
    <div class="conn">
      <span class="dot <?= $enLigne ? 'on' : '' ?>"></span>
      <span><?= $enLigne ? 'ESP32 en ligne · mesure de ' . e($derniere['heure']) : ($derniere ? 'ESP32 hors ligne' : 'Aucune mesure') ?></span>
    </div>
  </header>

  <?php if ($erreur): ?>
    <div class="card err"><?= e($erreur) ?></div>
  <?php else: ?>

  <div class="banner">
    <div class="ico"><?= $ico ?></div>
    <div>
      <div class="t"><?= e($titre) ?></div>
      <div class="s"><?= e($sous) ?></div>
    </div>
  </div>

  <div class="grid">

    <div class="card">
      <h2>Taux de gaz</h2>
      <div class="gauge">
        <svg width="150" height="150" viewBox="0 0 150 150">
          <circle class="bg" cx="75" cy="75" r="62" fill="none" stroke-width="12"/>
          <circle class="fg" cx="75" cy="75" r="62" fill="none" stroke-width="12" stroke-linecap="round"
                  stroke-dasharray="389.6" stroke-dashoffset="<?= number_format($decalage, 1, '.', '') ?>"/>
          <line class="tick" x1="<?= number_format($tick['x1'], 1, '.', '') ?>" y1="<?= number_format($tick['y1'], 1, '.', '') ?>"
                             x2="<?= number_format($tick['x2'], 1, '.', '') ?>" y2="<?= number_format($tick['y2'], 1, '.', '') ?>"/>
        </svg>
        <div class="val"><b><?= $gaz !== null ? e($gaz) : '--' ?></b><span>sur 4095</span></div>
      </div>
      <div class="meta"><span>Seuil d’alerte <b><?= SEUIL ?></b></span><span>Max enregistré <b><?= $gazMax !== null ? e($gazMax) : '--' ?></b></span></div>
    </div>

    <div class="card">
      <h2>🌡️ Température</h2>
      <div class="big"><span><?= $temp !== null ? e(number_format($temp, 1)) : '--' ?></span><small>°C</small></div>
      <div class="lbl"><?= $temp !== null ? e(labelTemp($temp)) : 'Pas de mesure' ?></div>
      <div class="bar"><i id="bT" style="width:<?= $temp !== null ? number_format(borne($temp / 50 * 100, 0, 100), 1, '.', '') : 0 ?>%"></i></div>
    </div>

    <div class="card">
      <h2>💧 Humidité</h2>
      <div class="big"><span><?= $hum !== null ? e(number_format($hum, 0)) : '--' ?></span><small>%</small></div>
      <div class="lbl"><?= $hum !== null ? e(labelHum($hum)) : 'Pas de mesure' ?></div>
      <div class="bar"><i id="bH" style="width:<?= $hum !== null ? number_format(borne($hum, 0, 100), 1, '.', '') : 0 ?>%"></i></div>
    </div>

    <div class="card">
      <h2>Statistiques · <?= e($pl['label']) ?></h2>
      <div class="row"><span>Gaz min / moy / max</span><b><?= nb($st['gmin']) ?> / <?= nb($st['gmoy']) ?> / <?= nb($st['gmax']) ?></b></div>
      <div class="row"><span>Température moyenne</span><b><?= nb($st['tmoy'], 1) ?> °C</b></div>
      <div class="row"><span>Température min – max</span><b><?= nb($st['tmin'], 1) ?> – <?= nb($st['tmax'], 1) ?></b></div>
      <div class="row"><span>Humidité moyenne</span><b><?= nb($st['hmoy']) ?> %</b></div>
      <div class="row"><span>Alertes sur la période</span><b><?= $nbAlertesPlage ?></b></div>
    </div>

    <div class="card">
      <h2>Actionneurs et système</h2>
      <div class="row"><span>🌀 Ventilateur</span><span class="pill <?= $alerteActive ? 'on' : 'off' ?>"><?= $alerteActive ? 'MARCHE' : 'ARRÊT' ?></span></div>
      <div class="row"><span>🔊 Sirène</span><span class="pill <?= $alerteActive ? 'on' : 'off' ?>"><?= $alerteActive ? 'ACTIVE' : 'ARRÊT' ?></span></div>
      <div class="row"><span>📡 Capteur DHT11</span>
        <span class="pill <?= ($derniere && $temp === null) ? 'on' : ($derniere ? 'good' : 'off') ?>"><?= !$derniere ? '—' : ($temp === null ? 'ERREUR' : 'OK') ?></span></div>
      <div class="row"><span>📶 ESP32</span><span class="pill <?= $enLigne ? 'good' : 'off' ?>"><?= $enLigne ? 'EN LIGNE' : 'HORS LIGNE' ?></span></div>
      <div class="row"><span>🗄️ Mesures stockées</span><b><?= nb($nbMesures) ?></b></div>
    </div>

    <div class="card">
      <h2>Exporter les données</h2>
      <div class="outils" style="flex-direction:column;align-items:stretch">
        <a class="chip" href="?export=mesures">⬇ Mesures (CSV)</a>
        <a class="chip" href="?export=alertes">⬇ Alertes (CSV)</a>
      </div>
      <div class="lbl" style="margin:12px 0 0;font-size:.78rem">Les fichiers s’ouvrent dans Excel.</div>
    </div>

    <div class="card full">
      <div class="outils">
        <span class="tit">Période</span>
        <?php foreach ($plages as $cle => $info): ?>
          <a class="chip <?= $cle === $p ? 'actif' : '' ?>" href="?p=<?= e($cle) ?>"><?= e($info['label']) ?></a>
        <?php endforeach; ?>
      </div>
    </div>

    <div class="card full">
      <h2>Historique du gaz · <?= e($pl['label']) ?></h2>
      <?php if (!$serie): ?>
        <div class="vide">Aucune mesure sur cette période. Vérifie que l’ESP32 est allumé et que le PC est connecté à son Wi-Fi.</div>
      <?php else: ?>
        <canvas id="gGaz"></canvas>
      <?php endif; ?>
    </div>

    <?php if ($serie): ?>
    <div class="card full">
      <h2>Température et humidité · <?= e($pl['label']) ?></h2>
      <canvas id="gTH"></canvas>
    </div>
    <?php endif; ?>

    <div class="card full">
      <h2>Dernières mesures</h2>
      <?php if (!$recentes): ?>
        <div class="vide">Aucune mesure enregistrée pour le moment.</div>
      <?php else: ?>
      <div class="defil">
        <table>
          <thead><tr><th>Date</th><th>Heure</th><th>Gaz</th><th>Température</th><th>Humidité</th></tr></thead>
          <tbody>
          <?php foreach ($recentes as $m): ?>
            <tr>
              <td><?= e($m['jour']) ?></td>
              <td><?= e($m['heure']) ?></td>
              <td class="<?= (int)$m['gaz'] > SEUIL ? 'haut' : '' ?>"><?= e($m['gaz']) ?></td>
              <td><?= $m['temperature'] !== null ? e(number_format((float)$m['temperature'], 1)) . ' °C' : '—' ?></td>
              <td><?= $m['humidite'] !== null ? e(number_format((float)$m['humidite'], 0)) . ' %' : '—' ?></td>
            </tr>
          <?php endforeach; ?>
          </tbody>
        </table>
      </div>
      <?php endif; ?>
    </div>

    <div class="card full">
      <h2>Historique des alertes</h2>
      <?php if (!$alertes): ?>
        <div class="vide">Aucune alerte enregistrée pour le moment.</div>
      <?php else: ?>
      <div class="defil">
        <table>
          <thead><tr><th>Date</th><th>Heure</th><th>Événement</th><th>Durée</th><th>Gaz</th><th>Seuil</th><th>Temp.</th><th>Humidité</th></tr></thead>
          <tbody>
          <?php foreach ($alertes as $l): ?>
            <tr>
              <td><?= e($l['jour']) ?></td>
              <td><?= e($l['heure']) ?></td>
              <td>
                <?php if ($l['type_evenement'] === 'ALERTE'): ?>
                  <span class="badge alerte">🚨 ALERTE</span>
                <?php else: ?>
                  <span class="badge fin">✅ Retour à la normale</span>
                <?php endif; ?>
              </td>
              <td><?= $l['type_evenement'] === 'ALERTE' ? e(duree($l['duree'])) : '' ?></td>
              <td class="<?= $l['type_evenement'] === 'ALERTE' ? 'haut' : '' ?>"><?= e($l['gaz']) ?></td>
              <td><?= e($l['seuil']) ?></td>
              <td><?= $l['temperature'] !== null ? e(number_format((float)$l['temperature'], 1)) . ' °C' : '—' ?></td>
              <td><?= $l['humidite'] !== null ? e(number_format((float)$l['humidite'], 0)) . ' %' : '—' ?></td>
            </tr>
          <?php endforeach; ?>
          </tbody>
        </table>
      </div>
      <?php endif; ?>
    </div>

  </div>

  <footer>Mise à jour automatique · données enregistrées dans MySQL (XAMPP)</footer>

  <script type="application/json" id="donnees"><?= json_encode($donnees) ?></script>
  <?php endif; ?>
</div>

<script>
function lireDonnees(){
  const el = document.getElementById('donnees');
  return el ? JSON.parse(el.textContent) : null;
}

// Courbes avec échelle de temps, aire colorée, seuil et zones d'alerte
function courbes(D, id, series, opt){
  const cv = document.getElementById(id); if (!cv) return;
  const dpr = window.devicePixelRatio || 1, w = cv.clientWidth, h = cv.clientHeight;
  cv.width = w*dpr; cv.height = h*dpr;
  const g = cv.getContext('2d'); g.scale(dpr, dpr);

  const padG = 40, padB = 24, padH = 18, padD = 12;
  const n = D.t.length;
  const vals = series.flatMap(s => s.data).filter(v => v !== null);
  if (!vals.length) return;

  let min, max;
  if (opt.zero){ min = 0; max = Math.max(...vals, D.seuil*1.4, 100); }
  else {
    min = Math.min(...vals); max = Math.max(...vals);
    if (max-min < 4){ min -= 2; max += 2; }
    const m = (max-min)*.12; min -= m; max += m;
  }
  const t0 = D.t[0], t1 = D.t[n-1], span = Math.max(t1-t0, 1);
  const largeur = w - padG - padD;
  const x = ts => n > 1 ? padG + (ts-t0)/span*largeur : padG + largeur/2;
  const y = v => h - padB - (v-min)/(max-min)*(h-padB-padH);

  // grille + axe Y
  g.font = '11px sans-serif'; g.lineWidth = 1;
  for (let k = 0; k <= 4; k++){
    const v = min + (max-min)*k/4, yy = y(v);
    g.strokeStyle = 'rgba(255,255,255,.07)';
    g.beginPath(); g.moveTo(padG, yy); g.lineTo(w-padD, yy); g.stroke();
    g.fillStyle = '#8fa0c0'; g.textAlign = 'right'; g.fillText(Math.round(v), padG-6, yy+4);
  }
  // axe X : début, milieu, fin
  g.fillStyle = '#8fa0c0';
  g.textAlign = 'left';   g.fillText(D.labels[0], padG, h-6);
  g.textAlign = 'center'; g.fillText(D.labels[Math.floor((n-1)/2)], padG + largeur/2, h-6);
  g.textAlign = 'right';  g.fillText(D.labels[n-1], w-padD, h-6);

  if (opt.zero){
    // zones d'alerte (de ALERTE jusqu'à FIN_ALERTE)
    let debut = null;
    const zone = (a, b) => {
      const xa = Math.max(padG, Math.min(x(a), w-padD)), xb = Math.max(padG, Math.min(x(b), w-padD));
      if (xb - xa < 3) { g.fillStyle = 'rgba(239,68,68,.35)'; g.fillRect(xa-1.5, padH, 3, h-padB-padH); return; }
      g.fillStyle = 'rgba(239,68,68,.14)'; g.fillRect(xa, padH, xb-xa, h-padB-padH);
    };
    D.ev.forEach(ev => {
      if (ev.type === 'ALERTE') debut = ev.ts;
      else if (debut !== null){ if (ev.ts >= t0 && debut <= t1) zone(debut, ev.ts); debut = null; }
    });
    if (debut !== null && debut <= t1) zone(debut, t1);

    // ligne du seuil
    g.setLineDash([6,5]); g.strokeStyle = '#f59e0b'; g.lineWidth = 1.5;
    g.beginPath(); g.moveTo(padG, y(D.seuil)); g.lineTo(w-padD, y(D.seuil)); g.stroke();
    g.setLineDash([]); g.fillStyle = '#f59e0b'; g.textAlign = 'left';
    g.fillText('Seuil', padG+6, y(D.seuil)-5);
  }

  series.forEach((s, si) => {
    const pts = [];
    s.data.forEach((v, i) => { if (v !== null) pts.push([x(D.t[i]), y(v), v]); });
    if (!pts.length) return;
    const gr = g.createLinearGradient(0, padH, 0, h-padB);
    gr.addColorStop(0, s.fill); gr.addColorStop(1, s.fill0);
    g.beginPath(); g.moveTo(pts[0][0], h-padB);
    pts.forEach(p => g.lineTo(p[0], p[1]));
    g.lineTo(pts[pts.length-1][0], h-padB); g.closePath(); g.fillStyle = gr; g.fill();
    g.beginPath();
    pts.forEach((p, i) => i ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1]));
    g.strokeStyle = s.color; g.lineWidth = 2.5; g.lineJoin = 'round'; g.stroke();
    const d = pts[pts.length-1];
    g.beginPath(); g.arc(d[0], d[1], 4.5, 0, 7);
    g.fillStyle = (opt.zero && d[2] > D.seuil) ? '#ef4444' : s.color; g.fill();
    if (series.length > 1){ g.fillStyle = s.color; g.textAlign = 'left'; g.fillText('● ' + s.nom, padG + 8 + si*110, padH - 4); }
  });
}

function tout(){
  const D = lireDonnees();
  if (!D || !D.t.length) return;
  courbes(D, 'gGaz', [
    {data:D.gaz, color:'#38bdf8', fill:'rgba(56,189,248,.45)', fill0:'rgba(56,189,248,0)'}
  ], {zero:true});
  courbes(D, 'gTH', [
    {nom:'Température', data:D.temp, color:'#f59e0b', fill:'rgba(245,158,11,.25)', fill0:'rgba(245,158,11,0)'},
    {nom:'Humidité',    data:D.hum,  color:'#818cf8', fill:'rgba(129,140,248,.25)', fill0:'rgba(129,140,248,0)'}
  ], {});
}

// Mise à jour automatique sans recharger la page (garde la période choisie)
async function rafraichir(){
  try{
    const r = await fetch(location.pathname + location.search, {cache:'no-store'});
    const doc = new DOMParser().parseFromString(await r.text(), 'text/html');
    const nouveau = doc.querySelector('.wrap');
    if (!nouveau) return;
    document.querySelector('.wrap').innerHTML = nouveau.innerHTML;
    document.body.className = doc.body.className;
    document.title = doc.title;
    tout();
  } catch(e){ /* on garde l'affichage actuel */ }
}

tout();
window.addEventListener('resize', tout);
setInterval(rafraichir, 5000);
</script>
</body>
</html>
