# Capteur voiture — Zone B + panneau d'entrée

Mission 4 du mini-projet BTS CIEL A « Parking intelligent ».
Trois capteurs à ultrasons détectent les voitures sur les places B1, B2 et B3 (B3 = place PMR).
Un ESP32 compte les places libres, les affiche sur un écran LCD et les envoie à un serveur
Node.js qui les affiche sur une page web.

```
 Capteurs HC-SR04 ──► ESP32 ──► écran LCD Grove + LED
                        │
                        │  WiFi (2,4 GHz)  POST /api/place, GET /api/panneau
                        ▼
                 serveur.js (PC, port 3000) ──► interface.html + base SQLite
```

## Contenu du dossier

| Élément | Rôle |
|---|---|
| `arduino/parking_zoneB/` | **programme principal de l'ESP32** (capteurs, écran, LED, WiFi) |
| `arduino/parking_zoneB_sansWifi/` | version de secours sans réseau : écran et LED seulement |
| `serveur.js` | serveur Node.js (port 3000) : reçoit les places, sert la page web |
| `interface.html` | page web : état des places, historique, message pour le panneau, simulateur zone A |
| `base.db` | base SQLite (créée toute seule si elle est absente) |
| `LANCER_PARKING.bat` | lance le serveur et ouvre la page sous Windows |
| `docs/BASE_DE_DONNEES.md` | les 3 tables de la base expliquées |
| `tests/` | programmes de test du matériel (écran, capteurs, buzzer, LED, scan I2C) |
| `tests/wokwi_ancien/` | ancienne simulation Wokwi (écran 20x4), conservée pour l'historique |

## Matériel

- ESP32 Dev Module (NodeMCU-ESP32)
- 3 capteurs à ultrasons HC-SR04
- Écran Grove LCD RGB Backlight v4.0 (16x2, I2C)
- 2 LED vertes Grove, 1 buzzer Grove (optionnel)
- Breadboard, fils Dupont

## Câblage

| Élément | Broches ESP32 |
|---|---|
| Capteur B1 | TRIG **D5** — ECHO **D34** |
| Capteur B2 | TRIG **D18** — ECHO **D35** |
| Capteur B3 (PMR) | TRIG **D19** — ECHO **D32** |
| Alimentation capteurs | VCC sur rail **3V3**, GND sur rail **GND** |
| Écran Grove | jaune SCL **D22**, blanc SDA **D21**, rouge VCC **VIN (5 V)**, noir **GND** |
| LED verte « places libres » | **D33** (allumée tant qu'il reste une place) |
| LED verte « zone complète » | **D4** (allumée quand les 3 places sont prises) |
| Buzzer (optionnel) | **D13** |

L'écran doit être sur **VIN (5 V)** : en 3,3 V le rétroéclairage s'allume mais le texte
reste invisible. Les capteurs restent en 3,3 V, ce qui évite un pont diviseur sur ECHO.

## Installation

### Serveur (PC)

Il faut **Node.js 22 ou plus** (la base utilise le module `node:sqlite` intégré, aucun `npm install`).

Double-clic sur `LANCER_PARKING.bat`, ou :

```
node serveur.js
```

puis ouvrir `http://localhost:3000`. La fenêtre du serveur doit rester ouverte.

Sous Windows, autoriser le port 3000 dans le pare-feu, sinon l'ESP32 ne peut pas joindre le PC
(invite de commandes en administrateur) :

```
netsh advfirewall firewall add rule name="Parking 3000" dir=in action=allow protocol=TCP localport=3000
```

### ESP32

1. Arduino IDE, carte **ESP32 Dev Module**, bibliothèque **Grove LCD RGB Backlight**.
2. Ouvrir `arduino/parking_zoneB/parking_zoneB.ino` et remplir en haut du fichier :

```cpp
const char* WIFI_SSID = "NOM_DU_WIFI";                  // réseau du groupe (2,4 GHz obligatoire)
const char* WIFI_MDP  = "MOT_DE_PASSE";                 // mot de passe du réseau
const char* SERVEUR   = "http://IP_DU_PC:3000";         // IPv4 du PC qui fait tourner serveur.js
```

3. Téléverser, puis ouvrir le moniteur série à **115200**.

Le mot de passe n'est volontairement pas dans ce dépôt. L'IP du PC change selon le réseau :
la lire dans Paramètres > Réseau et Internet > Propriétés du WiFi > « Adresse IPv4 ».

## Fonctionnement

- Une place est **occupée** quand un objet est à moins de 15 cm du capteur, confirmé par
  3 mesures identiques de suite (anti-parasites).
- À chaque changement, l'ESP32 envoie `POST /api/place` au serveur, puis lit
  `GET /api/panneau` pour savoir quoi afficher.
- Écran **vert** `Places libres: X` tant qu'il reste de la place, **orange**
  `ZONE B COMPLETE` quand les 3 places sont prises, avec « Veuillez acceder a un autre etage »
  qui défile.
- Si le serveur ne répond pas, l'écran continue de compter les places tout seul et affiche
  `Hors ligne:WiFi` (pas de WiFi) ou `Hors ligne:-1` (PC injoignable) sur la ligne du bas.
- Au démarrage, le programme recherche le réseau même si son nom contient un espace en trop.

## API du serveur

| Route | Rôle |
|---|---|
| `POST /api/place` | l'ESP32 signale un changement : `{"zone":"B","place":2,"occupee":true}` |
| `GET /api/panneau` | ce que l'écran doit afficher : `{"libres":3,"complet":false,"message":"..."}` |
| `POST /api/message` | message envoyé au panneau depuis la page web |
| `GET /api/etat` | état complet, utilisé par la page web |
| `GET /api/historique?zone=B` | historique d'occupation |
| `GET /api/base` | contenu des 3 tables |

## Dépannage

| Ce que tu vois | Cause probable |
|---|---|
| Écran noir | fil rouge pas sur VIN ou noir pas sur GND |
| Couleurs mais pas de texte | fil rouge sur 3V3 au lieu de VIN |
| `Hors ligne:WiFi` | mauvais mot de passe, ou partage de connexion en 5 GHz |
| `Hors ligne:-1` | serveur pas lancé, mauvaise IP, ou pare-feu Windows |
| Une place toujours libre | TRIG et ECHO inversés sur ce capteur |
| Le compteur saute tout seul | capteurs trop proches l'un de l'autre |

## Reste à faire

- Relier le serveur de la zone B à la base centrale MariaDB de la Raspberry Pi
  (aujourd'hui il utilise sa propre base SQLite).
