// =====================================================================
//  Parking - Mission 1 : barrière d'entrée des abonnés (ESP32)
//
//  Le badge est envoyé au serveur (GET /api/acces/<uid>).
//  La barrière ne s'ouvre QUE si le serveur répond "autorise": true
//  (abonné connu + non suspendu + abonnement en cours).
//  Chaque entrée et chaque refus (avec sa raison) est envoyé au serveur
//  (POST /api/evenements).
//  Elle refuse aussi l'entrée si le serveur central de la Raspberry
//  (GET /api/etat) indique 0 place libre.
//
//  Bibliothèques nécessaires (Outils -> Gérer les bibliothèques) :
//    - MFRC522      (GithubCommunity)
//    - ESP32Servo   (Kevin Harrington)
//
//  Câblage :
//    SBC-RFID-RC522 : VCC->3V3  RST->22  GND->GND  MISO->19  MOSI->23  SCK->18  NSS->5
//    Servo          : signal->13  +->5V  -->GND
//    LED Grove      : rouge SIG(jaune)->25  verte SIG(jaune)->26  VCC->3V3  GND->GND
//                     ROUGE = barrière fermée ou en train de descendre,
//                     VERTE = barrière ouverte,
//                     ROUGE qui clignote = accès refusé
//    Capteur IR     : 27 via optocoupleur (option : sans capteur, la broche
//                     reste à HIGH grâce au pull-up = "pas de véhicule")
// =====================================================================

#include <WiFi.h>
#include <HTTPClient.h>
#include <SPI.h>
#include <MFRC522.h>
#include <ESP32Servo.h>
#include "driver/gpio.h"

// ----------------------------------------------------- CONFIGURATION LOCALE
// Les vraies valeurs sont dans "secrets.h", un fichier local ignore par Git.
// Modele fourni : secrets.example.h
#if __has_include("secrets.h")
  #include "secrets.h"
#else
  const char* WIFI_SSID = "NOM_DU_WIFI";
  const char* WIFI_MDP  = "MOT_DE_PASSE";
  // Serveur des abonnes (Flask, port 5001) sur la Raspberry Pi
  const char* SERVEUR   = "http://IP_DE_LA_PI:5001";
  // Serveur central (port 5000) : donne le nombre de places libres
  const char* SERVEUR_CENTRAL = "http://IP_DE_LA_PI:5000";
#endif

// ----------------------------------------------------- Broches
#define PIN_RFID_SS     5
#define PIN_RFID_RST    22
#define PIN_SERVO       13
#define PIN_LED_ROUGE   25
#define PIN_LED_VERTE   26
#define PIN_CAPTEUR     27

// Niveau lu sur PIN_CAPTEUR quand un véhicule est détecté.
// Avec l'optocoupleur (montage conseillé) : LOW. À inverser si besoin.
#define CAPTEUR_ACTIF   LOW

// ----------------------------------------------------- Réglages barrière
#define ANGLE_FERME        0
#define ANGLE_OUVERT       90
#define TEMPS_PASSAGE_MS   5000   // temps minimum barrière ouverte
#define DELAI_APRES_VEHICULE_MS 2000  // attente après le départ du véhicule
#define PAS_FERMETURE_MS   15     // vitesse de fermeture (ms par degré)

MFRC522 rfid(PIN_RFID_SS, PIN_RFID_RST);
Servo barriere;
int angleActuel = ANGLE_FERME;

// =====================================================================
//  Petites fonctions utilitaires
// =====================================================================
void leds(bool rouge, bool verte) {
  digitalWrite(PIN_LED_ROUGE, rouge ? HIGH : LOW);
  digitalWrite(PIN_LED_VERTE, verte ? HIGH : LOW);
}

bool vehiculePresent() {
  return digitalRead(PIN_CAPTEUR) == CAPTEUR_ACTIF;
}

void connecterWifi() {
  if (WiFi.status() == WL_CONNECTED) return;

  WiFi.mode(WIFI_STA);
  WiFi.disconnect();            // annule une tentative encore en cours
  delay(100);

  Serial.print("Connexion au Wi-Fi ");
  Serial.print(WIFI_SSID);
  WiFi.begin(WIFI_SSID, WIFI_MDP);
  unsigned long debut = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - debut < 15000) {
    delay(500);
    Serial.print(".");
  }

  if (WiFi.status() == WL_CONNECTED) {
    Serial.print(" OK, adresse IP : ");
    Serial.println(WiFi.localIP());
    return;
  }

  int s = WiFi.status();
  Serial.printf(" ECHEC (code %d) ", s);
  if (s == WL_NO_SSID_AVAIL)       Serial.println("-> Wi-Fi introuvable");
  else if (s == WL_CONNECT_FAILED) Serial.println("-> mot de passe refuse");
  else                             Serial.println("-> pas de reponse");

  // Aide au dépannage : liste des Wi-Fi que l'ESP32 voit
  WiFi.disconnect();            // arrête la tentative, sinon la recherche échoue
  delay(100);
  Serial.println("Wi-Fi visibles par l'ESP32 (2,4 GHz uniquement) :");
  int n = WiFi.scanNetworks();
  if (n < 0)  Serial.printf("  (recherche impossible, code %d)\n", n);
  if (n == 0) Serial.println("  (aucun)");
  for (int i = 0; i < n; i++) {
    Serial.printf("  \"%s\"  signal %d dBm\n", WiFi.SSID(i).c_str(), WiFi.RSSI(i));
  }
}

// UID du badge sous la forme "D9:78:EB:9D"
String lireUid() {
  String uid = "";
  for (byte i = 0; i < rfid.uid.size; i++) {
    if (uid.length()) uid += ":";
    if (rfid.uid.uidByte[i] < 0x10) uid += "0";
    uid += String(rfid.uid.uidByte[i], HEX);
  }
  uid.toUpperCase();
  return uid;
}

// =====================================================================
//  Dialogue avec le serveur
// =====================================================================

// Lit la valeur d'une clé dans une réponse JSON simple, par exemple
// {"autorise":true,"raison":"","nom":"Léa Dupont"}  ->  cle "nom" = Léa Dupont
String valeurJson(const String& json, const String& cle) {
  int i = json.indexOf("\"" + cle + "\"");
  if (i < 0) return "";
  i = json.indexOf(':', i);
  if (i < 0) return "";
  i++;
  while (i < (int)json.length() && json[i] == ' ') i++;
  if (i < (int)json.length() && json[i] == '"') {          // valeur texte
    int fin = json.indexOf('"', i + 1);
    return (fin < 0) ? "" : json.substring(i + 1, fin);
  }
  int fin = i;                                              // true/false/nombre
  while (fin < (int)json.length() && json[fin] != ',' && json[fin] != '}') fin++;
  String v = json.substring(i, fin);
  v.trim();
  return v;
}

// Demande au serveur si le badge peut entrer.
// Retourne true si autorisé. "raison" reçoit la raison du refus.
bool verifierBadge(const String& uid, String& raison, String& nom) {
  connecterWifi();
  if (WiFi.status() != WL_CONNECTED) {
    raison = "serveur_injoignable";
    return false;
  }

  String uidUrl = uid;
  uidUrl.replace(":", "");                        // "D978EB9D"

  // Le partage de connexion du telephone est lent (RTT superieur a 1 s par
  // moments) : un seul essai avec 3 s de delai provoquait des refus
  // "serveur_injoignable" alors que le serveur repondait normalement.
  // On laisse plus de temps et on reessaie jusqu'a 3 fois.
  String reponse;
  int code = -1;
  for (int essai = 1; essai <= 3; essai++) {
    HTTPClient http;
    http.setConnectTimeout(8000);
    http.setTimeout(8000);
    http.begin(String(SERVEUR) + "/api/acces/" + uidUrl);
    code = http.GET();
    if (code == 200) {
      reponse = http.getString();
      http.end();
      if (reponse.indexOf("\"autorise\"") >= 0) break;   // reponse complete
      code = -1;
    } else {
      http.end();
    }
    Serial.printf("  Essai %d : pas de reponse exploitable (code %d)\n", essai, code);
    if (WiFi.status() != WL_CONNECTED) connecterWifi();
    delay(400);
  }

  if (code != 200) {
    Serial.printf("  Erreur serveur (code HTTP %d)\n", code);
    raison = "serveur_injoignable";
    return false;
  }

  String autorise = valeurJson(reponse, "autorise");
  if (autorise != "true" && autorise != "false") {
    raison = "serveur_injoignable";                // réponse incompréhensible
    return false;
  }
  raison = valeurJson(reponse, "raison");
  nom    = valeurJson(reponse, "nom");
  return autorise == "true";
}

// Demande au serveur central combien de places sont libres (GET /api/etat).
// Retourne le nombre de places libres, ou -1 si le serveur central ne répond pas.
int placesLibres() {
  if (WiFi.status() != WL_CONNECTED) return -1;
  HTTPClient http;
  http.begin(String(SERVEUR_CENTRAL) + "/api/etat");
  http.setConnectTimeout(6000);
  http.setTimeout(6000);
  int code = http.GET();
  if (code != 200) {
    Serial.printf("  Places libres inconnues (serveur central, code HTTP %d)\n", code);
    http.end();
    return -1;
  }
  String reponse = http.getString();
  http.end();
  String libres = valeurJson(reponse, "libres");
  if (libres.length() == 0) return -1;
  return libres.toInt();
}

// Envoie une entrée ou un refus au serveur (l'heure est mise par le serveur).
void envoyerEvenement(const char* type, const char* source,
                      const String& identifiant, const String& raison) {
  if (WiFi.status() != WL_CONNECTED) return;

  // ex. {"type":"refus","source":"badge","identifiant":"D9:78:EB:9D","raison":"badge_inconnu"}
  String corps = "{\"type\":\"" + String(type) +             // "entree" ou "refus"
                 "\",\"source\":\"" + String(source) +        // "badge" ou "ticket"
                 "\",\"identifiant\":\"" + identifiant +
                 "\",\"raison\":\"" + raison + "\"}";

  HTTPClient http;
  http.begin(String(SERVEUR) + "/api/evenements");
  http.addHeader("Content-Type", "application/json");
  http.setConnectTimeout(8000);
  http.setTimeout(8000);
  int code = http.POST(corps);
  http.end();
  if (code != 201) Serial.printf("  Evenement non enregistre (code HTTP %d)\n", code);
}

// =====================================================================
//  Barrière
// =====================================================================
void ouvrirBarriere() {
  angleActuel = ANGLE_OUVERT;
  barriere.write(ANGLE_OUVERT);
}

// Ferme degré par degré. Si un véhicule est détecté pendant la fermeture,
// la barrière remonte immédiatement et on recommence plus tard.
// Retourne true si la fermeture est complète.
bool fermerBarriere() {
  leds(true, false);                        // la barrière descend -> ROUGE
  while (angleActuel != ANGLE_FERME) {
    if (vehiculePresent()) {
      Serial.println("  Vehicule detecte : la barriere remonte !");
      leds(false, true);                    // elle remonte -> VERT
      ouvrirBarriere();
      return false;
    }
    angleActuel += (ANGLE_FERME > angleActuel) ? 1 : -1;
    barriere.write(angleActuel);
    delay(PAS_FERMETURE_MS);
  }
  return true;
}

// Laisse passer le véhicule, puis referme sans jamais fermer sur lui.
void laisserPasser() {
  leds(false, true);                      // ouverte -> vert
  ouvrirBarriere();
  delay(TEMPS_PASSAGE_MS);

  while (true) {
    // attendre que le capteur ne voie plus de véhicule
    while (vehiculePresent()) delay(50);
    delay(DELAI_APRES_VEHICULE_MS);
    if (vehiculePresent()) continue;      // un véhicule est revenu
    if (fermerBarriere()) break;          // fermé complètement
  }
  leds(true, false);                      // fermée -> rouge
  Serial.println("  Barriere fermee");
}

void signalerRefus() {
  for (int i = 0; i < 3; i++) {           // LED rouge clignote 3 fois
    leds(false, false); delay(200);
    leds(true, false); delay(200);
  }
  // puis reste allumée : barrière fermée
}

// =====================================================================
void setup() {
  Serial.begin(115200);
  delay(500);
  Serial.println();
  Serial.println("=== Barriere d'entree du parking ===");

  pinMode(PIN_LED_ROUGE, OUTPUT);
  pinMode(PIN_LED_VERTE, OUTPUT);
  pinMode(PIN_CAPTEUR, INPUT_PULLUP);
  // courant maximum sur les broches des LED (luminosité max)
  gpio_set_drive_capability((gpio_num_t)PIN_LED_ROUGE, GPIO_DRIVE_CAP_3);
  gpio_set_drive_capability((gpio_num_t)PIN_LED_VERTE, GPIO_DRIVE_CAP_3);
  leds(true, false);  delay(500);     // test des LED au démarrage : rouge...
  leds(false, true);  delay(500);     // ... puis verte
  leds(true, false);                  // repos : barrière fermée = ROUGE

  barriere.setPeriodHertz(50);
  barriere.attach(PIN_SERVO, 500, 2400);
  barriere.write(ANGLE_FERME);

  SPI.begin(18, 19, 23, PIN_RFID_SS);
  rfid.PCD_Init();
  delay(50);
  rfid.PCD_SetAntennaGain(rfid.RxGain_max);
  byte version = rfid.PCD_ReadRegister(rfid.VersionReg);
  Serial.printf("Lecteur RC522 : version 0x%02X %s\n", version,
                (version == 0x00 || version == 0xFF) ? "-> NE REPOND PAS" : "-> OK");

  connecterWifi();
  Serial.print("Serveur abonnes : ");
  Serial.println(SERVEUR);
  Serial.print("Serveur central : ");
  Serial.println(SERVEUR_CENTRAL);
  Serial.println("Pret. Passez un badge...");
}

void loop() {
  if (!rfid.PICC_IsNewCardPresent() || !rfid.PICC_ReadCardSerial()) {
    delay(50);
    return;
  }
  String uid = lireUid();
  rfid.PICC_HaltA();
  Serial.println();
  Serial.println("Badge : " + uid);

  String raison, nom;
  bool autorise = verifierBadge(uid, raison, nom);

  // Badge valide : il faut aussi au moins 1 place libre.
  // Si le serveur central ne répond pas (-1), on ne bloque pas l'abonné.
  if (autorise) {
    int libres = placesLibres();
    if (libres >= 0) Serial.printf("  Places libres : %d\n", libres);
    if (libres == 0) {
      autorise = false;
      raison = "parking_complet";
    }
  }

  if (autorise) {
    Serial.println("  ACCES AUTORISE - " + nom);
    envoyerEvenement("entree", "badge", uid, "");
    laisserPasser();
  } else {
    Serial.println("  ACCES REFUSE - raison : " + raison);
    envoyerEvenement("refus", "badge", uid, raison);
    signalerRefus();
  }
}
