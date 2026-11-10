// Serveur du mini-projet "Parking intelligent" (zone B)
// Lancer avec :  node serveur.js     puis ouvrir http://localhost:3000
//
// BASE DE DONNEES : SQLite, dans le fichier base.db a cote de ce script.
// Aucune installation : le module sqlite est fourni d'origine avec Node.
// Tu peux ouvrir base.db avec "DB Browser for SQLite" pour tout voir et tout modifier.
//
// Trois tables :
//   places      l'etat actuel de chaque place
//   historique  une ligne a chaque changement d'etat
//   messages    chaque message envoye au panneau depuis l'interface

const http = require('http');
const fs   = require('fs');
const path = require('path');

let DatabaseSync;
try {
  ({ DatabaseSync } = require('node:sqlite'));
} catch (e) {
  console.error("\nERREUR : ta version de Node est trop ancienne pour SQLite.");
  console.error("Il faut Node 22 ou plus recent. Tape  node --version  pour verifier.\n");
  process.exit(1);
}

const PORT = 3000;

// Quelles zones le PANNEAU d'entree prend-il en compte ?
//   'B'  = seulement les 3 places de la zone B (ton module)
//   'AB' = les 6 places, ce que demande la feuille de mission
const ZONES_DU_PANNEAU = 'B';

// ====================== BASE DE DONNEES ======================

const db = new DatabaseSync(path.join(__dirname, 'base.db'));

db.exec(`
  CREATE TABLE IF NOT EXISTS places (
    zone     TEXT    NOT NULL,
    numero   INTEGER NOT NULL,
    occupee  INTEGER NOT NULL DEFAULT 0,     -- 0 = libre, 1 = occupee
    maj      TEXT    NOT NULL,               -- date du dernier changement
    PRIMARY KEY (zone, numero)
  );

  CREATE TABLE IF NOT EXISTS historique (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    date     TEXT    NOT NULL,
    zone     TEXT    NOT NULL,
    numero   INTEGER NOT NULL,
    occupee  INTEGER NOT NULL
  );

  CREATE TABLE IF NOT EXISTS messages (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    date     TEXT    NOT NULL,
    texte    TEXT    NOT NULL
  );

  CREATE INDEX IF NOT EXISTS idx_historique_zone ON historique(zone, id);
`);

// Cree les 6 places au premier lancement, sans ecraser celles qui existent deja
const creerPlace = db.prepare(
  `INSERT OR IGNORE INTO places (zone, numero, occupee, maj) VALUES (?, ?, 0, ?)`);
for (const zone of ['A', 'B']) {
  for (let n = 1; n <= 3; n++) creerPlace.run(zone, n, new Date().toISOString());
}

const reqEtatPlace    = db.prepare(`SELECT occupee FROM places WHERE zone = ? AND numero = ?`);
const reqMajPlace     = db.prepare(`UPDATE places SET occupee = ?, maj = ? WHERE zone = ? AND numero = ?`);
const reqAjoutHisto   = db.prepare(`INSERT INTO historique (date, zone, numero, occupee) VALUES (?, ?, ?, ?)`);
const reqToutesPlaces = db.prepare(`SELECT zone, numero, occupee FROM places ORDER BY zone, numero`);
const reqHistoZone    = db.prepare(
  `SELECT date, zone, numero, occupee FROM historique WHERE zone = ? ORDER BY id DESC LIMIT ?`);
const reqAjoutMessage = db.prepare(`INSERT INTO messages (date, texte) VALUES (?, ?)`);
const reqDernierMsg   = db.prepare(`SELECT texte FROM messages ORDER BY id DESC LIMIT 1`);

// Compte les places libres parmi les zones demandees.
function compterLibres(zones) {
  return reqToutesPlaces.all()
    .filter((p) => zones.includes(p.zone) && p.occupee === 0)
    .length;
}

// Etat des places au format attendu par la page web : { A1: false, B2: true, ... }
function placesEnObjet() {
  const o = {};
  for (const p of reqToutesPlaces.all()) o[p.zone + p.numero] = (p.occupee === 1);
  return o;
}

function dernierMessage() {
  const ligne = reqDernierMsg.get();
  return ligne ? ligne.texte : '';
}

// ====================== OUTILS ======================

// Le LCD ne sait pas afficher les accents : on les enleve.
function nettoyerPourLCD(texte) {
  return texte
    .normalize('NFD').replace(/[\u0300-\u036f]/g, '')
    .replace(/["\\]/g, '')                             // casseraient la lecture cote ESP32
    .slice(0, 40);
}

function repondreJSON(res, code, objet) {
  res.writeHead(code, { 'Content-Type': 'application/json; charset=utf-8' });
  res.end(JSON.stringify(objet));
}

function lireCorpsJSON(req, callback) {
  let corps = '';
  req.on('data', (m) => (corps += m));
  req.on('end', () => {
    try { callback(null, JSON.parse(corps)); } catch (e) { callback(e); }
  });
}

// ====================== SERVEUR ======================

const serveur = http.createServer((req, res) => {
  const url = new URL(req.url, 'http://x');

  // --- Page web ---
  if (req.method === 'GET' && (url.pathname === '/' || url.pathname === '/index.html')) {
    return fs.readFile(path.join(__dirname, 'interface.html'), (err, contenu) => {
      if (err) { res.writeHead(500); return res.end('interface.html introuvable'); }
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
      res.end(contenu);
    });
  }

  // --- L'ESP32 envoie l'etat d'une place ---
  // Corps attendu : {"zone":"B","place":2,"occupee":true}
  if (req.method === 'POST' && url.pathname === '/api/place') {
    return lireCorpsJSON(req, (err, data) => {
      if (err || !data || typeof data.occupee !== 'boolean') {
        return repondreJSON(res, 400, { erreur: 'JSON invalide (zone, place, occupee)' });
      }
      const ligne = reqEtatPlace.get(data.zone, data.place);
      if (!ligne) return repondreJSON(res, 400, { erreur: 'place inconnue' });

      const nouvelEtat = data.occupee ? 1 : 0;
      if (ligne.occupee !== nouvelEtat) {                 // on n'enregistre que les CHANGEMENTS
        const maintenant = new Date().toISOString();
        reqMajPlace.run(nouvelEtat, maintenant, data.zone, data.place);
        reqAjoutHisto.run(maintenant, data.zone, data.place, nouvelEtat);
        console.log(`Place ${data.zone}${data.place} -> ${nouvelEtat ? 'OCCUPEE' : 'libre'}`);
      }
      repondreJSON(res, 200, { ok: true, libres: compterLibres(ZONES_DU_PANNEAU) });
    });
  }

  // --- L'ESP32 demande ce qu'il doit afficher a l'entree ---
  if (req.method === 'GET' && url.pathname === '/api/panneau') {
    const libres = compterLibres(ZONES_DU_PANNEAU);
    return repondreJSON(res, 200, {
      libres, complet: libres === 0, message: nettoyerPourLCD(dernierMessage())
    });
  }

  // --- L'interface envoie un nouveau message pour le panneau ---
  if (req.method === 'POST' && url.pathname === '/api/message') {
    return lireCorpsJSON(req, (err, data) => {
      if (err || typeof data.message !== 'string') {
        return repondreJSON(res, 400, { erreur: 'JSON invalide (message)' });
      }
      reqAjoutMessage.run(new Date().toISOString(), data.message.slice(0, 40));
      console.log('Nouveau message panneau :', data.message || '(vide)');
      repondreJSON(res, 200, { ok: true });
    });
  }

  // --- L'interface lit tout l'etat ---
  if (req.method === 'GET' && url.pathname === '/api/etat') {
    const historiqueB = reqHistoZone.all('B', 50)
      .map((h) => ({ date: h.date, zone: h.zone, place: h.numero, occupee: h.occupee === 1 }));
    return repondreJSON(res, 200, {
      places: placesEnObjet(),
      libres: compterLibres(ZONES_DU_PANNEAU),
      libresTotal: compterLibres('AB'),
      message: dernierMessage(),
      historiqueB
    });
  }

  // --- Historique complet d'une zone : /api/historique?zone=B&limite=200 ---
  if (req.method === 'GET' && url.pathname === '/api/historique') {
    const zone = (url.searchParams.get('zone') || 'B').toUpperCase().slice(0, 1);
    const limite = Math.min(parseInt(url.searchParams.get('limite') || '200', 10) || 200, 1000);
    return repondreJSON(res, 200, { zone, lignes: reqHistoZone.all(zone, limite) });
  }

  // --- Contenu de la base, pour verifier d'un coup d'oeil ---
  if (req.method === 'GET' && url.pathname === '/api/base') {
    const compte = (t) => db.prepare(`SELECT COUNT(*) AS n FROM ${t}`).get().n;
    return repondreJSON(res, 200, {
      fichier: path.join(__dirname, 'base.db'),
      tables: {
        places: {
          lignes: compte('places'),
          contenu: db.prepare(`SELECT zone, numero, occupee, maj FROM places ORDER BY zone, numero`).all()
        },
        historique: {
          lignes: compte('historique'),
          contenu: db.prepare(`SELECT id, date, zone, numero, occupee FROM historique ORDER BY id DESC LIMIT 100`).all()
        },
        messages: {
          lignes: compte('messages'),
          contenu: db.prepare(`SELECT id, date, texte FROM messages ORDER BY id DESC LIMIT 50`).all()
        }
      }
    });
  }

  repondreJSON(res, 404, { erreur: 'route inconnue' });
});

// '0.0.0.0' = accessible depuis le reseau (l'ESP32 doit pouvoir joindre ton PC)
serveur.listen(PORT, '0.0.0.0', () => {
  console.log(`Serveur pret : http://localhost:${PORT}`);
  console.log(`Base de donnees : ${path.join(__dirname, 'base.db')}`);
  console.log(`(l'avertissement jaune "SQLite is an experimental feature" est normal)`);
});
