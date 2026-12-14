// ===== Mini-projet Parking intelligent - Mission 2 : barriere de sortie =====
// DOUBLE SECURITE : badge RFID + lecture de plaque par la camera IP (serveur sur le PC)
//
// Carte : ideaspark ESP8266 0.96" OLED (ecran NON utilise)
// Outils > Carte : NodeMCU 1.0 (ESP-12E Module)
//
// Cablage :
//   RC522 : VCC->3V  GND->G  NSS->D8  SCK->D5  MOSI->D7  MISO->D6  RST->D3
//   Servo : rouge->VV (5V USB)  marron->G  orange->D1
//   Capteur inductif NPN : marron->+12V  bleu->0V (relie au G de l'ESP)  noir->D2
//
// Fonctionnement :
//   1. Badge lu -> l'ESP demande au serveur du PC : /api/sortie?badge=...
//   2. Le serveur lit la plaque avec la camera et verifie la base de donnees
//   3. Reponse "OUVRIR" -> la barriere monte doucement (0 -> 90 degres)
//      Reponse "REFUSER" (ou pas de reponse) -> la barriere reste fermee
//   4. Elle reste ouverte au moins 3 s, et tant qu'un vehicule est dessous
//   5. Elle redescend 2 s apres le depart du vehicule
//   6. Si un vehicule passe pendant la descente -> elle remonte (securite)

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

// ----- Capteur -----
#define DETECTION_ACTIVE LOW   // capteur NPN : LOW = vehicule present

// ----- Servo -----
const bool SERVO_360 = false;  // true seulement pour un servo a rotation continue
const int ANGLE_FERME  = 0;
const int ANGLE_OUVERT = 90;
const unsigned long DUREE_MOUVEMENT = 1500;  // ms pour monter ou descendre
const int STOP_360 = 90, VITESSE_MONTEE = 120, VITESSE_DESC = 60;

// ----- Temps -----
const unsigned long OUVERTURE_MIN = 3000;    // ouverte au moins 3 s
const unsigned long DELAI_APRES   = 2000;    // ferme 2 s apres le depart du vehicule
const unsigned long TIMEOUT_SERVEUR = 10000; // la lecture de plaque peut prendre quelques secondes

MFRC522 rfid(SS_PIN, RST_PIN);
Servo barriere;

float position = 0.0;     // 0 = fermee, 1 = ouverte
int direction = 0;        // +1 monte, -1 descend, 0 arretee
unsigned long dernierPas = 0;
unsigned long heureOuverture = 0;
unsigned long dernierePresence = 0;
int etatPrecedent = -1;

// ---------------------------------------------------------------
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

// ---------------------------------------------------------------
void connecterWifi() {
  if (WiFi.status() == WL_CONNECTED) return;
  Serial.print("Connexion au Wi-Fi ");
  Serial.print(WIFI_NOM);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_NOM, WIFI_MOT_DE_PASSE);
  unsigned long debut = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - debut < 15000) {
    delay(300);
    Serial.print(".");
  }
  if (WiFi.status() == WL_CONNECTED) {
    Serial.print(" OK, IP de l'ESP : ");
    Serial.println(WiFi.localIP());
  } else {
    Serial.println(" ECHEC (verifie le nom et le mot de passe)");
  }
}

// Demande au serveur si on peut ouvrir. Renvoie true seulement si "OUVRIR".
bool demanderAuServeur(String uid) {
  connecterWifi();
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("Pas de Wi-Fi -> REFUS par securite");
    return false;
  }

  String uidUrl = uid;
  uidUrl.replace(" ", "%20");
  String url = String(SERVEUR) + "/api/sortie?badge=" + uidUrl;

  WiFiClient client;
  HTTPClient http;
  http.setTimeout(TIMEOUT_SERVEUR);
  Serial.println("Demande au serveur (lecture de la plaque)...");
  if (!http.begin(client, url)) {
    Serial.println("URL du serveur invalide -> REFUS");
    return false;
  }
  int code = http.GET();
  bool ouvrir = false;
  if (code == 200) {
    String reponse = http.getString();     // ex : OUVRIR;AB-123-CD;Marie Dupont
    Serial.print("Serveur : ");
    Serial.println(reponse);
    ouvrir = reponse.startsWith("OUVRIR");
  } else {
    Serial.print("Serveur injoignable (code ");
    Serial.print(code);
    Serial.println(") -> REFUS par securite");
  }
  http.end();
  return ouvrir;
}

// ---------------------------------------------------------------
void majServo() {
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

  if (SERVO_360) {
    if (direction == 0) {
      if (barriere.attached()) barriere.detach();
    } else {
      if (!barriere.attached()) barriere.attach(SERVO_PIN, 500, 2400);
      barriere.write(direction > 0 ? VITESSE_MONTEE : VITESSE_DESC);
    }
  } else {
    int angle = ANGLE_FERME + (int)((ANGLE_OUVERT - ANGLE_FERME) * position);
    barriere.write(angle);
  }
}

void ouvrir() {
  if (position < 1.0) {
    direction = +1;
    Serial.println("Ouverture...");
  }
  heureOuverture = millis();
  dernierePresence = millis();
}

void fermer() {
  direction = -1;
  Serial.println("Fermeture...");
}

// Envoie la position de la barriere et l'etat du detecteur au serveur (interface web)
void envoyerEtat(bool present) {
  static unsigned long dernierEnvoi = 0;
  static int dernierDir = 99;
  static int dernierCapteur = -1;
  unsigned long maintenant = millis();
  bool changement = (direction != dernierDir) || ((int)present != dernierCapteur);
  unsigned long periode = (direction != 0) ? 250 : 2000;   // plus souvent quand elle bouge
  if (!changement && maintenant - dernierEnvoi < periode) return;
  if (WiFi.status() != WL_CONNECTED) return;
  dernierEnvoi = maintenant;
  dernierDir = direction;
  dernierCapteur = present;

  String url = String(SERVEUR) + "/api/barriere?pos=" + String((int)(position * 100))
             + "&dir=" + String(direction) + "&capteur=" + String(present ? 1 : 0);
  WiFiClient client;
  HTTPClient http;
  http.setTimeout(400);
  if (http.begin(client, url)) {
    http.GET();
    http.end();
  }
}

// ---------------------------------------------------------------
void setup() {
  Serial.begin(115200);
  delay(200);
  Serial.println();
  Serial.println("=== Barriere de sortie (badge + plaque) - demarrage ===");

  pinMode(DETECTEUR, INPUT_PULLUP);

  if (!SERVO_360) {
    barriere.attach(SERVO_PIN, 500, 2400);
    barriere.write(ANGLE_FERME);
  }
  position = 0.0;
  direction = 0;

  SPI.begin();
  rfid.PCD_Init();
  delay(50);
  byte version = rfid.PCD_ReadRegister(MFRC522::VersionReg);
  Serial.print("Version RC522 : 0x");
  Serial.println(version, HEX);
  if (version == 0x00 || version == 0xFF) {
    Serial.println("ERREUR : le RC522 ne repond pas -> verifie le cablage");
  }

  connecterWifi();
  Serial.print("Serveur : ");
  Serial.println(SERVEUR);
  Serial.println("Pret, passe un badge...");
  dernierPas = millis();
}

void loop() {
  unsigned long maintenant = millis();

  // 1) Capteur de presence
  bool present = vehiculePresent();
  if ((int)present != etatPrecedent) {
    Serial.println(present ? "Capteur : VEHICULE sous la barriere" : "Capteur : rien");
    etatPrecedent = present;
  }
  if (present) {
    dernierePresence = maintenant;
    if (direction < 0) {
      direction = +1;
      Serial.println("!!! Vehicule sous la barriere -> REOUVERTURE");
    }
  }

  // 2) Badge -> demande au serveur (badge + plaque)
  if (rfid.PICC_IsNewCardPresent() && rfid.PICC_ReadCardSerial()) {
    String uid = lireUID();
    rfid.PICC_HaltA();
    rfid.PCD_StopCrypto1();
    Serial.print("Badge detecte : ");
    Serial.println(uid);

    if (demanderAuServeur(uid)) {
      Serial.println("Acces AUTORISE (badge + plaque OK)");
      ouvrir();
    } else {
      Serial.println("Acces REFUSE");
    }
    dernierPas = millis();  // la demande a pris du temps : on ne fait pas sauter le servo
  }

  // 3) Fermeture automatique
  if (position >= 1.0 && direction == 0) {
    bool tempsMiniPasse = maintenant - heureOuverture > OUVERTURE_MIN;
    bool vehiculeParti  = maintenant - dernierePresence > DELAI_APRES;
    if (tempsMiniPasse && vehiculeParti) {
      fermer();
    }
  }

  // 4) Mouvement du servo
  majServo();

  // 5) Etat envoye a l'interface web (position, feu, detecteur)
  envoyerEtat(present);
  delay(10);
}
