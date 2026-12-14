# Modifications à appliquer — barrière de sortie (port 5002)

> Fichier destiné au PC désigné pour flasher l'ESP8266 de la barrière de sortie.
> Concerne le sketch `arduino/barriere_sortie_wifi/barriere_sortie_wifi.ino`.

---

## 1. Le problème constaté

L'ESP8266 de la barrière de sortie est bien en ligne sur le réseau
(`10.255.78.248`, MAC `48:55:19:6B:31:A6`), mais il interroge le **mauvais port** :

```
GET /api/barriere?pos=0&dir=0&capteur=0 HTTP/1.1" 404
GET /api/barriere?pos=0&dir=0&capteur=0 HTTP/1.1" 404
```

Ces requêtes arrivent sur le serveur **central** (`:5000`), qui ne connaît pas
`/api/barriere`. Le serveur de la barrière de sortie est sur le **port 5002**.

Résultat : l'état de la barrière n'apparaît pas dans l'interface et, au passage
d'un badge, l'ESP appelle `:5000/api/sortie` → **404** → il refuse et affiche
« serveur injoignable ».

---

## 2. La correction (une seule ligne)

Dans `barriere_sortie/arduino/barriere_sortie_wifi/secrets.h` :

```diff
- const char* SERVEUR = "http://10.255.78.147:5000";
+ const char* SERVEUR = "http://10.255.78.147:5002";
```

> ⚠️ **5002**, pas 5000. Le 5000 est le serveur central (borne visiteurs, dashboard).
> Le 5001 est le serveur des abonnés.

Si le sketch `barriere_entree_camera` est aussi flashé pour la Pi, appliquer la
même valeur dans `arduino/barriere_entree_camera/secrets.h`.

### Rappel : `secrets.h` n'est pas sur GitHub
Le fichier est ignoré par git (mot de passe Wi‑Fi). Sur le PC désigné :

```bash
cd barriere_sortie/arduino/barriere_sortie_wifi
cp secrets.example.h secrets.h
```

puis remplir **exactement** :

```cpp
const char* WIFI_NOM          = "S22+ ";                  // espace finale obligatoire
const char* WIFI_MOT_DE_PASSE = "<mot de passe du partage S22+>";
const char* SERVEUR           = "http://10.255.78.147:5002";
```

---

## 3. Adresse du serveur selon le mode

| Où tourne le serveur | Port | `SERVEUR` dans `secrets.h` | Remarque |
|---|---|---|---|
| **Raspberry Pi** (déployé) | **5002** | `http://10.255.78.147:5002` | mode simulation (pas de caméra sur la Pi) |
| PC avec la caméra Heden | 5000 | `http://<IP_DU_PC>:5000` | vraie double sécurité badge + plaque |

Dans le cas « PC », l'adresse n'est **pas** `10.255.78.147` mais l'IP du PC
(`ipconfig` → « Adresse IPv4 »), et le serveur doit être lancé sur ce PC
(`python serveur_parking.py`, dossier `serveur/`).

---

## 4. Étapes sur le PC désigné

1. Récupérer la dernière version du dépôt :
   ```bash
   git pull
   ```
2. Créer `secrets.h` (voir §2) avec `SERVEUR = "http://10.255.78.147:5002"`.
3. Brancher l'ESP8266 en USB.
4. Arduino IDE : carte **NodeMCU 1.0 (ESP-12E Module)**, port COM détecté,
   bibliothèque **MFRC522** installée.
5. Téléverser `barriere_sortie_wifi.ino`.
6. Ouvrir le moniteur série (115200 bauds).

### Vérification attendue (moniteur série)

```
=== Barriere de sortie (badge + plaque) - demarrage ===
Connexion au Wi-Fi S22+  ... OK, IP de l'ESP : 10.255.78.xxx
Serveur : http://10.255.78.147:5002
```

### Vérification côté Raspberry

Sur la Pi, les requêtes doivent maintenant répondre **200** :

```bash
journalctl -u barriere-sortie -n 5 --no-pager
# attendu : "GET /api/barriere?pos=... HTTP/1.1" 200
```

Et la page doit s'afficher : http://10.255.78.147:5002/

---

## 5. Avant / après

| | Avant | Après |
|---|---|---|
| Port appelé par l'ESP | 5000 (central) | **5002** (barrière) |
| `/api/barriere` | `404` | `200` |
| État dans l'interface | absent | position + capteur en direct |
| Lecture d'un badge | `REFUSER` (404) | `OUVRIR` / `REFUSER` selon le serveur |

---

## 6. Rappels

- Le dépôt est **public** : ne jamais committer `secrets.h` ni le mot de passe.
- La Pi est en DHCP sur le partage du téléphone : son IP peut changer.
  Vérifier avec `ip a` (interface `wlan0`) avant de flasher, et adapter `SERVEUR`.
- Le sketch utilise `ESP8266WiFi.h` : carte **NodeMCU 1.0 (ESP-12E)**, pas ESP32.
- Procédure complète : [`CONSIGNES_AGENT_IA.md`](CONSIGNES_AGENT_IA.md).
