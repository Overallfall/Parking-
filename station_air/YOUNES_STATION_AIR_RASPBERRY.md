# Younes — Station Air : mise en place sur la Raspberry Pi

> **Pour l'agent IA qui lit ce fichier :** tu travailles sur la Raspberry Pi centrale du projet
> **Parking Intelligent (BTS CIEL)**. Ton rôle : héberger la partie **Station Air** de Younes
> (mission 5 « Qualité de l'air et ventilation ») sur la Pi, pour que l'ESP32 envoie ses mesures
> **directement** à la Pi, sans passer par le PC de Younes.
> Ne casse rien de ce qui tourne déjà (Flask sur le port 5000, base `parking`).
>
> 🔒 **Aucun mot de passe dans ce fichier** (dépôt public). Les identifiants (Wi-Fi, base de données)
> sont dans **`RACCORDEMENT_SERVEUR_CENTRAL.md`** à la racine du dépôt. La clé `CLE_SECRETE`
> est celle du code ESP32 de Younes (à lui demander). Ci-dessous : `<UTILISATEUR_BDD>`, `<MDP_BDD>`, `<CLE_SECRETE>`.

---

## 1. État actuel (vérifié le 30/11/2026)

| Élément | Valeur / état |
|---|---|
| Wi-Fi commun | `S22+ ` (**espace à la fin du nom**), 2,4 GHz — mot de passe : voir `RACCORDEMENT_SERVEUR_CENTRAL.md` |
| IP de la Raspberry Pi | `10.255.78.147` |
| Système | Debian, MariaDB `11.8` |
| Base centrale | `parking`, port `3306` — identifiants : voir `RACCORDEMENT_SERVEUR_CENTRAL.md` |
| Tables Station Air | `mesures_air` et `alertes_air` (déjà créées, vides) |
| Serveur Flask (Mission 7) | ✅ tourne sur `:5000` (`/api/sante` répond OK) — **ne pas toucher** |
| Serveur web Apache/PHP (port 80) | ❌ absent → **à installer** |
| Dossier `station_air/` sur la Pi | ❌ absent → **à déployer** |

Aujourd'hui la chaîne est : **ESP32 → PHP sur le PC de Younes (XAMPP) → MariaDB de la Pi**.
Objectif : **ESP32 → PHP sur la Pi → MariaDB de la Pi** (le PC ne sert plus).

---

## 2. Ce que contient `station_air/` (dans ce dépôt)

| Fichier | Rôle |
|---|---|
| `enregistrer.php` | Reçoit le POST de l'ESP32 (`cle`, `type`, `gaz`, `seuil`, `temp`, `hum`) et écrit dans la base |
| `index.php` | Page web : jauge de gaz, température, humidité, courbes, historique des alertes, export CSV |
| `config.example.php` | Modèle de configuration (à copier en `config.php`) |
| `station_air.sql` | Ancien schéma local — **ne pas l'exécuter**, les tables sont déjà dans `parking` |

Types envoyés par l'ESP32 : `MESURE` → table `mesures_air`, `ALERTE` / `FIN_ALERTE` → table `alertes_air`.
La clé partagée avec l'ESP32 (`CLE_SECRETE`) doit être identique dans `config.php` et dans le code ESP32 (valeur à demander à Younes).

---

## 3. Étapes à réaliser sur la Raspberry Pi

### 3.1 Installer Apache + PHP

```bash
sudo apt update
sudo apt install -y apache2 php libapache2-mod-php php-mysql git
sudo systemctl enable --now apache2
```

### 3.2 Récupérer le dépôt

```bash
cd ~
git clone https://github.com/Overallfall/Parking-.git || (cd ~/Parking- && git pull)
```

### 3.3 Déployer `station_air`

```bash
sudo mkdir -p /var/www/html/station_air
sudo cp ~/Parking-/station_air/enregistrer.php ~/Parking-/station_air/index.php /var/www/html/station_air/
sudo cp ~/Parking-/station_air/config.example.php /var/www/html/station_air/config.php
```

### 3.4 Configurer `config.php` (base locale sur la Pi)

Dans `/var/www/html/station_air/config.php`, les constantes doivent valoir :

```php
const DB_HOTE = '127.0.0.1';
const DB_NOM  = 'parking';
const DB_USER = '<UTILISATEUR_BDD>';
const DB_PASS = '<MDP_BDD>';
const CLE_SECRETE = '<CLE_SECRETE>';   // identique à CLE_SECRETE dans le code ESP32
```

Commandes possibles (hôte et nom de base), puis compléter les 3 secrets à la main :

```bash
cd /var/www/html/station_air
sudo sed -i "s/const DB_HOTE = '.*';/const DB_HOTE = '127.0.0.1';/" config.php
sudo sed -i "s/const DB_NOM  = '.*';/const DB_NOM  = 'parking';/" config.php
sudo nano config.php      # renseigner DB_USER, DB_PASS et CLE_SECRETE
grep "const " config.php
```

### 3.5 Utiliser les tables officielles `mesures_air` / `alertes_air`

La version du dépôt utilise encore les anciens noms `mesures` / `alertes`
(ils existent comme **vues** dans `parking`, mais on écrit dans les vraies tables) :

```bash
cd /var/www/html/station_air
sudo sed -i -E 's/\b(FROM|INTO) mesures\b/\1 mesures_air/g; s/\b(FROM|INTO) alertes\b/\1 alertes_air/g' enregistrer.php index.php
grep -nE "(FROM|INTO) (mesures|alertes)" enregistrer.php index.php   # chaque ligne doit finir par _air
php -l enregistrer.php && php -l index.php
```

### 3.6 Lien vers le dashboard central (optionnel, demandé par le guide de raccordement)

Dans `index.php`, juste avant `<div class="conn">`, ajouter :

```html
<a class="chip" href="http://10.255.78.147:5000/dashboard">← Dashboard central</a>
```

### 3.7 Droits et pare-feu

```bash
sudo chown -R www-data:www-data /var/www/html/station_air
sudo chmod 640 /var/www/html/station_air/config.php
sudo ufw allow 80/tcp 2>/dev/null || true    # seulement si ufw est actif
sudo systemctl restart apache2
```

---

## 4. Tests à faire (dans cet ordre)

```bash
# 1) Apache répond
curl -s -o /dev/null -w "%{http_code}\n" http://localhost/station_air/          # attendu : 200

# 2) Mauvaise clé refusée
curl -s -d "cle=faux&type=MESURE&gaz=1" http://localhost/station_air/enregistrer.php   # attendu : Cle invalide

# 3) Enregistrement d'une mesure de test
curl -s -d "cle=<CLE_SECRETE>&type=MESURE&gaz=300&seuil=500&temp=21.5&hum=45" http://localhost/station_air/enregistrer.php   # attendu : OK

# 4) Vérifier dans la base
mysql -u <UTILISATEUR_BDD> -p parking -e "SELECT * FROM mesures_air ORDER BY id DESC LIMIT 3;"

# 5) Supprimer la ligne de test
mysql -u <UTILISATEUR_BDD> -p parking -e "DELETE FROM mesures_air WHERE gaz=300 AND temperature=21.5 AND humidite=45;"
```

Depuis un PC sur le Wi-Fi `S22+ ` : ouvrir `http://10.255.78.147/station_air/` → la page « Station Air » doit s'afficher.

---

## 5. Côté ESP32 (à faire par Younes sur son PC, Arduino IDE)

Dans le sketch `sketch_oct12a_copy_20261111182158.ino`, changer **une seule ligne** :

```cpp
const char* URL_SERVEUR = "http://10.255.78.147/station_air/enregistrer.php";
```

Le reste est déjà prêt : l'ESP32 se connecte à `S22+ ` (mode AP + STA) et garde sa page locale
`http://192.168.4.1` en secours. Carte : **ESP32S3 Dev Module**, port **COM9**, puis Téléverser.
Résultat attendu : une ligne dans `mesures_air` toutes les **10 s**, même avec le PC de Younes éteint.

---

## 6. Interdits

- ❌ Ne pas exécuter `station_air.sql` (il crée une autre base `station_air`).
- ❌ Ne pas supprimer / recréer la base `parking` ni les tables des autres missions.
- ❌ Ne pas arrêter ni modifier le Flask sur le port `5000`.
- ❌ Ne pas changer la clé `CLE_SECRETE` sans changer aussi le code de l'ESP32.
- ❌ Ne jamais pousser `config.php` (avec les vrais mots de passe) sur GitHub : le dépôt est public.

---

## 7. En cas de problème

| Symptôme | Cause probable |
|---|---|
| `curl` → page par défaut Apache ou 404 | fichiers pas copiés dans `/var/www/html/station_air/` |
| Page « Impossible de lire la base de données » | mauvais `config.php` (hôte, user ou mot de passe) ou `php-mysql` non installé |
| `enregistrer.php` → `Erreur base de donnees` | tables mal renommées (refaire 3.5) ou droits MariaDB de `parking` |
| L'ESP32 n'envoie rien | ESP32 pas sur `S22+ ` (hotspot en 5 GHz ?) ou mauvaise `URL_SERVEUR` |
| Plus rien ne répond après un redémarrage du téléphone | l'IP de la Pi a changé : `hostname -I` sur la Pi, puis mettre à jour l'ESP32 |

---

## 8. Compte-rendu attendu de l'agent

À la fin, indiquer : les paquets installés, les fichiers créés/modifiés sur la Pi,
le résultat des 5 tests de la section 4, et l'URL finale de la page Station Air.
