# Consignes d'installation — barrière de sortie (pour un agent IA)

> Ce document est destiné à un **agent IA** (ou à un humain pressé) qui doit remettre en
> service la barrière de sortie : flasher l'ESP8266, vérifier le serveur, tester.
> Exécute les étapes **dans l'ordre** et valide chaque « critère d'acceptation » avant
> de passer à la suivante. Ne modifie jamais les valeurs du fichier `secrets.h`.

---

## 0. Résumé machine (valeurs à utiliser)

```yaml
depot:        https://github.com/Overallfall/Parking-.git
dossier:      barriere_sortie/
carte:        ESP8266 NodeMCU 1.0 (ESP-12E)     # PAS un ESP32
fqbn_pio:     espressif8266 / nodemcuv2
fqbn_arduino: esp8266:esp8266:nodemcuv2
baud:         115200
bibliotheque: MFRC522 (miguelbalboa)            # Servo fourni avec la carte
wifi_ssid:    "S22+ "                            # 5 caracteres, ESPACE FINALE obligatoire
wifi_mdp:     fourni par le proprietaire (hors depot, voir secrets.h)
serveur_pi:   http://10.255.78.147:5002         # deja deploye, mode simulation
serveur_pc:   http://<IP_DU_PC>:5000             # si on utilise la camera Heden
sketch:       arduino/barriere_sortie_wifi/barriere_sortie_wifi.ino
              arduino/barriere_entree_camera/barriere_entree_camera.ino
```

---

## 1. Récupérer le code

```bash
git clone https://github.com/Overallfall/Parking-.git
cd Parking-/barriere_sortie
```

**Critère d'acceptation** : les dossiers `arduino/`, `serveur/`, `docs/`, `plaques/` existent.

> ⚠️ Le fichier `secrets.h` **n'est pas** dans le dépôt (il contient le mot de passe Wi‑Fi,
> il est ignoré par git). C'est normal : voir l'étape 2.

---

## 2. Créer `secrets.h` (obligatoire, sinon la compilation échoue)

Dans le dossier du sketch choisi, copie `secrets.example.h` en `secrets.h` :

```bash
cp arduino/barriere_sortie_wifi/secrets.example.h arduino/barriere_sortie_wifi/secrets.h
```

Puis remplis-le avec **exactement** :

```cpp
const char* WIFI_NOM          = "S22+ ";     // attention : espace finale, ne pas la supprimer
const char* WIFI_MOT_DE_PASSE = "<mot de passe du partage S22+>";
const char* SERVEUR           = "http://10.255.78.147:5002";
```

Si le serveur tourne sur le PC (caméra), remplace `SERVEUR` par `http://<IP_DU_PC>:5000`.

**Critère d'acceptation** : `secrets.h` existe à côté du `.ino`, avec le SSID à 5 caractères
(`"S22+ "`) et le mot de passe fourni par le propriétaire.

> Le partage de connexion du téléphone doit être en **2,4 GHz** (l'ESP8266 ne voit pas le 5 GHz).

---

## 3. Vérifier le serveur avant de flasher

### Cas A — serveur sur la Raspberry Pi (déjà déployé, mode simulation)

```bash
curl http://10.255.78.147:5002/api/etat
```

Attendu : un JSON contenant `"barriere"`, `"camera"`, `"abonnes"`…
Réponse type à `/api/sortie?badge=B6%203C%20A3%20B4` : `REFUSER;;mode simulation`
(c'est **normal** : sur la Pi il n'y a pas de caméra, la plaque se saisit dans l'interface).

Sur la Pi : `sudo systemctl status barriere-sortie` → `active (running)`.

### Cas B — serveur sur le PC avec la caméra Heden

```bash
cd serveur
python -m venv .venv
.venv\Scripts\activate            # Windows
pip install -r requirements.txt   # flask, opencv-python, fast-alpr[onnx] (long, ~1 Go)
python serveur_parking.py
```

Renseigne dans l'en-tête de `serveur_parking.py` : `CAMERA_IP`, `CAMERA_PORT`,
`CAMERA_UTILISATEUR`, `CAMERA_MOT_DE_PASSE`, et `CAMERA_TYPE`.

Puis, dans `secrets.h` de l'ESP : `SERVEUR = "http://<IP_DU_PC>:5000"` (IP donnée par `ipconfig`).

**Critère d'acceptation** : `curl http://<adresse>:<port>/api/etat` renvoie du JSON,
et la page `http://<adresse>:<port>/` s'affiche.

---

## 4. Flasher l'ESP8266

### Méthode A — PlatformIO (recommandée pour un agent, sans interface graphique)

```bash
mkdir -p /tmp/barriere/src
cp arduino/barriere_sortie_wifi/barriere_sortie_wifi.ino /tmp/barriere/src/main.ino
cp arduino/barriere_sortie_wifi/secrets.h /tmp/barriere/src/secrets.h
```

`/tmp/barriere/platformio.ini` :

```ini
[env:nodemcuv2]
platform = espressif8266
board = nodemcuv2
framework = arduino
monitor_speed = 115200
lib_deps = miguelbalboa/MFRC522@^1.4.11
```

```bash
pio run -d /tmp/barriere                      # compiler
pio run -d /tmp/barriere -t upload            # televerser (detecte le port)
pio device monitor -d /tmp/barriere -b 115200 # voir les messages
```

### Méthode B — Arduino CLI

```bash
arduino-cli config init
arduino-cli config add board_manager.additional_urls \
  https://arduino.esp8266.com/stable/package_esp8266com_index.json
arduino-cli core update-index
arduino-cli core install esp8266:esp8266
arduino-cli lib install MFRC522
arduino-cli compile --fqbn esp8266:esp8266:nodemcuv2 arduino/barriere_sortie_wifi
arduino-cli upload  --fqbn esp8266:esp8266:nodemcuv2 -p <PORT> arduino/barriere_sortie_wifi
```

`<PORT>` : `COM3`/`COM4`… sous Windows, `/dev/ttyUSB0` sous Linux,
`/dev/cu.usbserial-*` sous macOS.

> Si l'IDE propose « ESP32 Dev Module », c'est **faux** : le sketch inclut
> `ESP8266WiFi.h`, la carte doit être **NodeMCU 1.0 (ESP-12E)**.

**Critère d'acceptation** : la compilation se termine sans erreur
(environ RAM 36 %, Flash 28 % pour `barriere_sortie_wifi`).

---

## 5. Vérifier au moniteur série (115200 bauds)

Au démarrage, on doit lire :

```
=== Barriere de sortie (badge + plaque) - demarrage ===
Connexion au Wi-Fi S22+  ... OK, IP de l'ESP : 10.255.78.xx
Serveur : http://10.255.78.147:5002
Pret. Passez un badge...
```

Puis, en passant un badge :

```
Badge : B6 3C A3 B4
Demande au serveur (lecture de la plaque)...
Serveur : OUVRIR;AB-123-CD;Abonne test
```

À la sortie (serveur sur la Pi) : `REFUSER;...;mode simulation` → c'est le serveur qui
répond, donc **la liaison fonctionne** ; il faut saisir la plaque « vue » dans l'interface
web (`http://10.255.78.147:5002/`) pour obtenir `OUVRIR`.

**Critère d'acceptation** : le Wi‑Fi se connecte (pas de `ECHEC`) et le serveur répond.

---

## 6. Contrat des endpoints utilisés par les ESP

| Appel de l'ESP | Réponse attendue |
|---|---|
| `GET /api/sortie?badge=B6%203C%20A3%20B4` | `OUVRIR;AB-123-CD;Nom` ou `REFUSER;...;raison` |
| `GET /api/entree_badge?badge=...` (entrée caméra) | `OUVRIR;...` / `REFUSER;...` |
| `POST /api/barriere?pos=..&dir=..&capteur=..` | 200 (position envoyée à l'interface) |

Format du badge : **hexadécimal majuscule, octets séparés par une espace** (`B6 3C A3 B4`).
Le serveur normalise ensuite les espaces et les tirets.

Test rapide côté serveur :

```bash
curl "http://10.255.78.147:5002/api/sortie?badge=B6%203C%20A3%20B4"
# -> REFUSER;;mode simulation   (Pi, sans camera)
# -> OUVRIR;AB-123-CD;...       (des que la plaque simulee est AB-123-CD)
```

---

## 7. Dépannage

| Symptôme | Cause probable | Solution |
|---|---|---|
| `secrets.h: No such file or directory` | fichier non créé | étape 2 (copier `secrets.example.h`) |
| `ESP8266WiFi.h: No such file` | mauvaise carte (ESP32) | choisir **NodeMCU 1.0 (ESP-12E)** |
| `ECHEC` de connexion Wi‑Fi | SSID sans l'espace finale, 5 GHz, mot de passe | `"S22+ "` exact, partage en 2,4 GHz |
| `Serveur injoignable (code -1)` | mauvaise IP/port, Pi éteinte, autre réseau | vérifier l'IP (`ip a`), le port 5002, le même Wi‑Fi |
| `REFUSER;;badge inconnu` | badge absent de la base | ajouter le badge dans l'interface (`/abonne`) |
| `REFUSER;;mode simulation` | normal sur la Pi | saisir la plaque « vue » dans l'interface |
| La barrière ne bouge pas | servo mal alimenté | alim 5 V séparée, GND commun, signal sur D1 |
| Réponses lentes / aléatoires | partage téléphone saturé (RTT > 1 s) | se rapprocher, ou routeur dédié |

---

## 8. Règles de sécurité

- **Ne jamais** committer `secrets.h` (déjà dans `.gitignore`) ni le mot de passe Wi‑Fi.
- Le dépôt est **public** : aucune donnée personnelle, aucun mot de passe dans les docs.
- Ne pas modifier la base `parking.db` de la Pi sans raison (données de démonstration).

---

## 9. Définition de « terminé »

- [ ] `secrets.h` créé dans le dossier du sketch, SSID `"S22+ "` (espace finale)
- [ ] Compilation sans erreur en NodeMCU 1.0
- [ ] Téléversement réussi, moniteur série : Wi‑Fi connecté + « Serveur : … »
- [ ] `curl .../api/etat` répond en JSON depuis le PC
- [ ] Un badge connu déclenche `OUVRIR` (serveur PC+caméra) ou `REFUSER;;mode simulation` (Pi)
- [ ] La barrière monte puis redescend après le passage du véhicule
