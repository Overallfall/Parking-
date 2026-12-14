// ===== Mini-projet Parking intelligent - barriere avec badge + plaque (camera) =====
// Carte : ideaspark ESP8266 0.96" OLED (ecran NON utilise)
// Outils > Carte : NodeMCU 1.0 (ESP-12E Module)
//
// Cablage :
//   RC522 : VCC->3V  GND->G  RST->D3  NSS->D8  SCK->D5  MOSI->D7  MISO->D6
//   Servo : rouge->VV (5V USB)  marron->G  orange->D1
//   Capteur inductif NPN : marron->+12V  bleu->-12V (relie au G de l'ESP)  noir->D2
//
// Fonctionnement :
//   1. Badge passe -> l'ESP demande au serveur du PC : /api/entree_badge?badge=...
//   2. Le serveur verifie le badge, lit la plaque avec la camera fixe et compare
//   3. Reponse "OUVRIR" -> la barriere monte (0 -> 100 degres en 0,8 s)
//      Reponse "REFUSER" (ou pas de reponse) -> la barriere reste fermee
//   4. Elle reste ouverte au moins 3 s, et tant qu'un vehicule est dessous
//   5. Elle redescend 2 s apres le depart du vehicule
//   6. Si un vehicule passe pendant la descente -> elle remonte (securite)
//   7. Elle envoie sa position et l'etat du capteur a l'interface web

#include <SPI.h>
#include <MFRC522.h>
#include <Servo.h>
#include <ESP8266WiFi.h>
#include <ESP8266HTTPClient.h>
#include <WiFiClient.h>

// ===================== CONFIGURATION =====================
// WIFI_NOM, WIFI_MOT_DE_PASSE et SERVEUR sont dans secrets.h (fichier non publie).
// Si secrets.h n'existe pas : copie secrets.example.h en secrets.h.
#include "secrets.h"
// =========================================================

// ----- Broches -----
#define SS_PIN     D8
#define RST_PIN    D3
#define SERVO_PIN  D1
#define DETECTEUR  D2
#define DETECTION_ACTIVE LOW   // capteur NPN : LOW = vehicule present

// ----- Servo -----
const int ANGLE_FERME  = 0;
const int ANGLE_OUVERT = 100;
const unsigned long DUREE_MOUVEMENT = 800;    // ms pour monter ou descendre

// ----- Temps -----
const unsigned long OUVERTURE_MIN   = 3000;   // ouverte au moins 3 s
const unsigned long DELAI_APRES     = 2000;   // se ferme 2 s apres le depart du vehicule
const unsigned long TIMEOUT_SERVEUR = 25000;  // le serveur tourne la camera et lit la plaque

MFRC522 rfid(SS_PIN, RST_PIN);
Servo barriere;

float position = 0.0;     // 0 = fermee, 1 = ouverte
int direction = 0;        // +1 monte, -1 descend, 0 arretee
unsigned long dernierPas = 0;
unsigned long heureOuverture = 0;
unsigned long dernierePresence = 0;
int etatPrecedent = -1;
String badgeEnCours = "";
bool vehiculeVu = false;  // une voiture est passee sous la barriere ouverte

void connecterWifi() {
  if (WiFi.status() == WL_CONNECTED) return;
  Serial.print("Connexion au Wi-Fi ");
  Serial.print(WIFI_NOM);
  WiFi.begin(WIFI_NOM, WIFI_MOT_DE_PASSE);
  unsigned long debut = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - debut < 10000) {
    delay(300);
    Serial.print(".");
  }
  if (WiFi.status() == WL_CONNECTED) {
    Serial.print(" OK, IP : ");
    Serial.println(WiFi.localIP());
  } else {
    Serial.println(" ECHEC (verifie le nom et le mot de passe)");
    Serial.println("Reseaux Wi-Fi que l'ESP voit (copie le nom EXACT) :");
    int n = WiFi.scanNetworks();
    for (int i = 0; i < n; i++) {
      Serial.print("   [");
      Serial.print(WiFi.SSID(i));
      Serial.println("]");
    }
  }
}

String lireUID() {
  String uid = "";
  for (byte i = 0; i < rfid.uid.size; i++) {
    if (rfid.uid.uidByte[i] < 0x10) uid += "0";
    uid += String(rfid.uid.uidByte[i], HEX);
    if (i < rfid.uid.size - 1) uid += " ";
  }
  uid.toUpperCase();
  return uid;
}

bool vehiculePresent() {
  return digitalRead(DETECTEUR) == DETECTION_ACTIVE;
}

// Fait avancer la barriere petit a petit ; servo coupe a l'arret pour qu'il ne force pas
void majServo() {
  static unsigned long finMouvement = 0;
  unsigned long maintenant = millis();
  unsigned long dt = maintenant - dernierPas;
  dernierPas = maintenant;

  if (direction != 0) {
    position += direction * (float)dt / DUREE_MOUVEMENT;
    if (position >= 1.0) {
      position = 1.0;
      direction = 0;
      heureOuverture = maintenant;
      Serial.println(">>> Barriere OUVERTE");
    }
    if (position <= 0.0) {
      position = 0.0;
      direction = 0;
      Serial.println(">>> Barriere FERMEE");
    }
  }

  int angle = ANGLE_FERME + (int)((ANGLE_OUVERT - ANGLE_FERME) * position);
  if (direction != 0) {
    if (!barriere.attached()) barriere.attach(SERVO_PIN, 500, 2400);
    barriere.write(angle);
    finMouvement = millis();
  } else if (barriere.attached() && millis() - finMouvement > 500) {
    barriere.write(angle);
    barriere.detach();
  }
}

void ouvrir() {
  heureOuverture = millis();
  if (position < 1.0) {
    direction = +1;
    Serial.println("Ouverture...");
  }
}

void fermer() {
  if (position > 0.0) {
    direction = -1;
    Serial.println("Fermeture...");
  }
}

String serveur = SERVEUR;   // se met a jour tout seul si le PC change d'adresse sur le partage

int envoyer(String base, String chemin, String &reponse) {
  WiFiClient client;
  HTTPClient http;
  http.setTimeout(TIMEOUT_SERVEUR);
  if (!http.begin(client, base + chemin)) return -1;
  int code = http.GET();
  if (code == 200) reponse = http.getString();
  http.end();
  return code;
}

// Le PC a peut-etre change d'adresse sur le partage de l'iPhone : on le cherche (.1 a .14)
bool trouverServeur() {
  IPAddress moi = WiFi.localIP();
  Serial.println("Recherche du serveur sur le partage...");
  for (int i = 1; i < 15; i++) {
    if (i == moi[3]) continue;
    IPAddress test(moi[0], moi[1], moi[2], i);
    WiFiClient c;
    c.setTimeout(1500);
    if (c.connect(test, 5000)) {
      c.stop();
      serveur = "http://" + test.toString() + ":5000";
      Serial.println("Serveur trouve : " + serveur);
      return true;
    }
  }
  Serial.println("Serveur introuvable (serveur_parking.py est bien lance ?)");
  return false;
}

// Barriere refermee apres un passage : le serveur lit la plaque avec la camera et l'enregistre
void signalerEntree(String uid) {
  connecterWifi();
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("Pas de Wi-Fi : entree NON enregistree");
    return;
  }
  String uidUrl = uid;
  uidUrl.replace(" ", "%20");
  String chemin = "/api/entree_passage?badge=" + uidUrl;
  String reponse;
  Serial.println("Vehicule entre -> la camera lit la plaque...");
  int code = envoyer(serveur, chemin, reponse);
  if (code < 0 && trouverServeur()) code = envoyer(serveur, chemin, reponse);
  if (code == 200) {
    Serial.print("Serveur : ");
    Serial.println(reponse);   // ex : OK;AB-123-CD;enregistree
  } else {
    Serial.print("Serveur injoignable (code ");
    Serial.print(code);
    Serial.println(")");
  }
}

// Envoie la position de la barriere et l'etat du detecteur a l'interface web
void envoyerEtat(bool present) {
  static unsigned long dernierEnvoi = 0;
  static int dernierDir = 99;
  static int dernierCapteur = -1;
  unsigned long maintenant = millis();
  bool changement = (direction != dernierDir) || ((int)present != dernierCapteur);
  unsigned long periode = (direction != 0) ? 250 : 2000;
  if (!changement && maintenant - dernierEnvoi < periode) return;
  if (WiFi.status() != WL_CONNECTED) return;
  dernierEnvoi = maintenant;
  dernierDir = direction;
  dernierCapteur = present;
  String url = serveur + "/api/barriere?pos=" + String((int)(position * 100))
             + "&dir=" + String(direction) + "&capteur=" + String(present ? 1 : 0);
  WiFiClient client;
  HTTPClient http;
  http.setTimeout(400);
  if (http.begin(client, url)) {
    http.GET();
    http.end();
  }
}

// Badge passe : le serveur verifie le badge ET lit la plaque avec la camera
bool demanderEntree(String uid) {
  connecterWifi();
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("Pas de Wi-Fi -> REFUS par securite");
    return false;
  }
  String uidUrl = uid;
  uidUrl.replace(" ", "%20");
  String chemin = "/api/entree_badge?badge=" + uidUrl;
  String reponse;
  Serial.println("Demande au serveur (badge + lecture de la plaque)...");
  int code = envoyer(serveur, chemin, reponse);
  if (code < 0 && trouverServeur()) code = envoyer(serveur, chemin, reponse);
  dernierPas = millis();   // la demande a pris du temps : on ne fait pas sauter le servo
  if (code != 200) {
    Serial.print("Serveur injoignable (code ");
    Serial.print(code);
    Serial.println(") -> REFUS par securite");
    return false;
  }
  Serial.print("Serveur : ");
  Serial.println(reponse);   // ex : OUVRIR;AB-123-CD;Abdel
  return reponse.startsWith("OUVRIR");
}

// ---------------------------------------------------------------
void setup() {
  Serial.begin(115200);
  delay(200);
  Serial.println();
  Serial.println("=== Barriere d'entree (badge + camera fixe) - demarrage ===");

  pinMode(DETECTEUR, INPUT_PULLUP);
  barriere.attach(SERVO_PIN, 500, 2400);
  barriere.write(ANGLE_FERME);

  SPI.begin();
  rfid.PCD_Init();
  Serial.print("Version RC522 : 0x");
  Serial.println(rfid.PCD_ReadRegister(rfid.VersionReg), HEX);

  WiFi.mode(WIFI_STA);
  connecterWifi();
  { // le PC a peut-etre une autre adresse aujourd'hui : on le cherche des le demarrage
    String r;
    if (WiFi.status() == WL_CONNECTED && envoyer(serveur, "/api/barriere?pos=0&dir=0&capteur=0", r) < 0) trouverServeur();
  }
  Serial.print("Serveur : ");
  Serial.println(serveur);
  Serial.println("Pret, passe un badge...");
  dernierPas = millis();
}

void loop() {
  unsigned long maintenant = millis();
  bool present = vehiculePresent();

  if ((int)present != etatPrecedent) {
    Serial.println(present ? "Capteur : VEHICULE sous la barriere" : "Capteur : rien");
    etatPrecedent = present;
  }

  // 1) Vehicule sous la barriere
  if (present) {
    dernierePresence = maintenant;
    if (position > 0.0) vehiculeVu = true;          // il passe pendant que c'est ouvert
    if (direction < 0) {
      Serial.println("!!! Vehicule sous la barriere -> REOUVERTURE");
      ouvrir();
    }
  }

  // 2) Badge
  if (rfid.PICC_IsNewCardPresent() && rfid.PICC_ReadCardSerial()) {
    String uid = lireUID();
    Serial.print("Badge detecte : ");
    Serial.println(uid);
    if (demanderEntree(uid)) {
      Serial.println("Acces AUTORISE");
      badgeEnCours = uid;
      vehiculeVu = false;
      ouvrir();
    } else {
      Serial.println("Acces REFUSE");
    }
    rfid.PICC_HaltA();
    rfid.PCD_StopCrypto1();
  }

  // 3) Fermeture automatique
  if (position >= 1.0 && direction == 0) {
    bool tempsMiniPasse = maintenant - heureOuverture > OUVERTURE_MIN;
    bool vehiculeParti  = maintenant - dernierePresence > DELAI_APRES;
    if (tempsMiniPasse && vehiculeParti && !present) fermer();
  }

  // 4) Mouvement du servo
  majServo();

  // 4 bis) Etat envoye a l'interface web (barriere, feu, detecteur)
  envoyerEtat(present);

  // 5) Barriere refermee apres le passage d'une voiture -> photo de la plaque
  if (vehiculeVu && position <= 0.0 && direction == 0) {
    vehiculeVu = false;
    // (entree deja enregistree par le serveur au moment du badge)
    dernierPas = millis();   // la demande a pris du temps : on ne fait pas sauter le servo
  }

  delay(10);
}
