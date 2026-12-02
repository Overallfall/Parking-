# Capteur voiture — Zone B + panneau d'entrée

Module **Zone B** de SmartParking : trois capteurs à ultrasons détectent les voitures
sur les places B1, B2 et B3 (B3 = place PMR). Un ESP32 compte les places libres,
les affiche sur un écran LCD et les envoie au **serveur central Flask de la Raspberry Pi**,
qui les enregistre dans la base MySQL `parking` et les affiche sur la page `/zoneb`.

```
 Capteurs HC-SR04 ──► ESP32 ──► écran LCD Grove + LED
                        │
                        │  WiFi (2,4 GHz)  POST /api/place, GET /api/panneau
                        ▼
        serveur central Flask (Raspberry Pi, port 5000) ──► MySQL « parking »
                                                          places, historique_places,
                                                          messages_panneau
```

> Le serveur Node.js `serveur.js` et la base SQLite `base.db` restent fournis pour
> travailler **hors ligne**, sans Raspberry Pi. En mode connecté, seul le serveur
> central de la Pi est utilisé : un seul endroit reçoit les données.

## Contenu du dossier

| Élément | Rôle |
|---|---|
| `arduino/parking_zoneB/` | **programme principal de l'ESP32** (capteurs, écran, LED, WiFi) |
| `arduino/parking_zoneB_sansWifi/` | version de secours sans réseau : écran et LED seulement |
| `serveur.js` | serveur Node.js local (port 3000), pour le mode hors ligne |
| `interface.html` | page web locale du mode hors ligne |
| `base.db` | base SQLite du mode hors ligne (créée toute seule si absente) |
| `LANCER_PARKING.bat` | lance le serveur local et ouvre la page sous Windows |
| `docs/BASE_DE_DONNEES.md` | les 3 tables de la base locale expliquées |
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

### Serveur central (Raspberry Pi)

Aucun serveur à lancer sur le PC : la Zone B est intégrée au **serveur Flask central**.

| Adresse | Rôle |
|---|---|
| `http://<IP_DE_LA_PI>:5000/zoneb` | page de supervision de la zone B |
| `http://<IP_DE_LA_PI>:5000/dashboard` | supervision générale SmartParking |

Les routes Zone B sont servies par le même serveur que les visiteurs et les abonnés :

| Route | Rôle |
|---|---|
| `POST /api/place` | l'ESP32 signale un changement : `{"zone":"B","place":2,"occupee":true}` |
| `GET /api/panneau` | ce que l'écran doit afficher : `{"libres":3,"complet":false,"message":"..."}` |
| `POST /api/message` | message envoyé au panneau depuis la page web |
| `GET /api/zoneb/etat` | état complet, utilisé par la page `/zoneb` |
| `GET /api/zoneb/historique?zone=B` | historique d'occupation |
| `GET /api/zoneb/base` | contenu des tables `places`, `historique_places`, `messages_panneau` |

Les tables sont créées automatiquement dans la base MySQL `parking` au premier appel.

### Mode hors ligne (facultatif)

Pour travailler sans Raspberry Pi, `serveur.js` et `interface.html` restent utilisables
sur un PC avec **Node.js 22 ou plus** (module `node:sqlite` intégré, aucun `npm install`) :

```
node serveur.js
```

puis ouvrir `http://localhost:3000`. Dans ce cas, mettre `SERVEUR = "http://IP_DU_PC:3000"`
dans `secrets.h` et autoriser le port 3000 dans le pare-feu Windows.

### ESP32

> Guide de flashage détaillé (câblage, bibliothèques, `secrets.h`, dépannage,
> checklist) : [`arduino/parking_zoneB/FLASH_ESP32.md`](arduino/parking_zoneB/FLASH_ESP32.md).

1. Arduino IDE, carte **ESP32 Dev Module**, bibliothèque **Grove LCD RGB Backlight**.
2. Copier `arduino/parking_zoneB/secrets.example.h` en `arduino/parking_zoneB/secrets.h`,
   puis renseigner le Wi-Fi et l'adresse de la Pi :

```cpp
const char* WIFI_SSID = "NOM_DU_WIFI";                  // réseau du groupe (2,4 GHz obligatoire)
const char* WIFI_MDP  = "MOT_DE_PASSE";                 // mot de passe du réseau
const char* SERVEUR   = "http://IP_DE_LA_PI:5000";      // serveur central SmartParking
```

3. Téléverser, puis ouvrir le moniteur série à **115200**.

`secrets.h` est ignoré par Git : le mot de passe et l'adresse réelle ne sont jamais publiés.
Le programme de secours `arduino/parking_zoneB_sansWifi/` fonctionne sans `secrets.h`.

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
| `GET /api/zoneb/etat` | état complet, utilisé par la page `/zoneb` |
| `GET /api/zoneb/historique?zone=B` | historique d'occupation |
| `GET /api/zoneb/base` | contenu des tables `places`, `historique_places`, `messages_panneau` |

## Dépannage

| Ce que tu vois | Cause probable |
|---|---|
| Écran noir | fil rouge pas sur VIN ou noir pas sur GND |
| Couleurs mais pas de texte | fil rouge sur 3V3 au lieu de VIN |
| `Hors ligne:WiFi` | mauvais mot de passe, ou partage de connexion en 5 GHz |
| `Hors ligne:-1` | serveur central arrêté, mauvaise IP de la Pi, ou Pi hors du Wi-Fi |
| Une place toujours libre | TRIG et ECHO inversés sur ce capteur |
| Le compteur saute tout seul | capteurs trop proches l'un de l'autre |

## Intégration

La Zone B est reliée à la base centrale MariaDB de la Raspberry Pi : les places,
l'historique et les messages du panneau sont stockés dans `parking` et affichés
sur `http://<IP_DE_LA_PI>:5000/zoneb`.
