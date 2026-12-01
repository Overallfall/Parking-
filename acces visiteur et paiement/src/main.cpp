#include <Arduino.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <Keypad.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <ESP32Servo.h>

#include "config.h"

// ====================================================================
//                 MINI-PROJET PARKING INTELLIGENT
//          MISSION 7 : ACCÈS VISITEURS ET PAIEMENT - SMARTPARKING
//
//  L'ESP32 est l'automate de terrain :
//    - Il communique en Wi-Fi / HTTP JSON avec le serveur Flask
//    - Il délivre les tickets à l'entrée et commande la barrière
//    - Il vérifie auprès du serveur MySQL si le ticket a été payé
//    - Il synchronise les deux écrans en direct avec l'Effet Waouh
// ====================================================================

// --- 1. CONFIGURATION DES ÉCRANS (DOUBLE BUS I2C MATÉRIEL) ---
// Grand écran 20x4 (SORTIE) sur Bus 0 (D21 = SDA, D22 = SCL)
LiquidCrystal_I2C lcdSortie(0x27, 20, 4, &Wire);

// Petit écran 16x2 (ENTRÉE) sur Bus 1 (D32 = SDA, D33 = SCL)
TwoWire I2C_Entree = TwoWire(1);
LiquidCrystal_I2C lcdEntree(0x27, 16, 2, &I2C_Entree);

// --- 2. BOUTON POUSSOIR ENTRÉE ---
const int buttonPin = 26;
int lastButtonState = HIGH;

// --- 3. BARRIÈRE (SERVOMOTEUR SG90 SUR GPIO 25) ---
Servo servoBarriere;
const int PIN_BARRIERE = 25;
const int ANGLE_FERME = 0;    // Barrière baissée à l'horizontale (0°)
const int ANGLE_OUVERT = 90;  // Barrière levée à la verticale (90°)
const unsigned long DUREE_OUVERTURE_MS = 3000;
bool barriereOuverte = false;
unsigned long finBarriereMs = 0;

// --- 3b. BUZZER (GROVE BUZZER V1.3 ACTIF SUR D27 / GPIO 27) ---
const int PIN_BUZZER = 27;
// Grove Buzzer v1.3 = actif (pilotage HIGH/LOW). Mettre true uniquement si buzzer passif.
const bool BUZZER_PASSIF = false;
ESP32PWM pwmBuzzer(true);

struct NoteBuzzer {
  int freq;     // Frequence en Hz (0 = silence)
  int dureeMs;  // Duree en ms
};
const int MAX_NOTES_BUZZER = 6;
NoteBuzzer fileBuzzer[MAX_NOTES_BUZZER];
int nbNotesBuzzer = 0;
int indexNoteBuzzer = 0;
unsigned long finNoteBuzzerMs = 0;

// --- 4. CLAVIER MATRICIEL 4x3 (12 TOUCHES) ---
const byte ROWS = 4;
const byte COLS = 3;
char keys[ROWS][COLS] = {
  {'#','0','*'},
  {'9','8','7'},
  {'6','5','4'},
  {'3','2','1'}
};
byte rowPins[ROWS] = {19, 18, 5, 4};
byte colPins[COLS] = {13, 12, 14};
Keypad keypad = Keypad(makeKeymap(keys), rowPins, colPins, ROWS, COLS);

// --- 5. SAISIE DU CODE À LA SORTIE ---
char codeSaisi[5] = "";  // 4 chiffres + '\0'
int indexCode = 0;

// --- 6. GESTION DU DÉLAI DE L'ÉCRAN D'ENTRÉE (20 secondes non bloquantes) ---
bool entreeActive = false;
unsigned long finAffichageEntreeMs = 0;
const unsigned long DUREE_ENTREE_MS = 20000; // 20 secondes

// --- 7. RÉSEAU & HEARTBEAT ---
void envoyerHeartbeat(); // Declaration anticipee
unsigned long dernierEssaiWifiMs = 0;
const unsigned long INTERVALLE_WIFI_MS = 10000;
unsigned long dernierHeartbeatMs = 0;
const unsigned long INTERVALLE_HEARTBEAT_MS = 30000;

// ====================================================================
// FONCTIONS D'AFFICHAGE
// ====================================================================
void resetEcranEntree() {
  entreeActive = false;
  lcdEntree.clear();
  lcdEntree.setCursor(0, 0);
  lcdEntree.print("Borne d'entree");
  lcdEntree.setCursor(0, 1);
  lcdEntree.print("Appuyez sur *");
}

void resetEcranSortie() {
  lcdSortie.clear();
  lcdSortie.setCursor(0, 0);
  lcdSortie.print("Borne de Sortie");
  lcdSortie.setCursor(0, 1);
  lcdSortie.print("Ticket: ____");
  lcdSortie.setCursor(0, 2);
  lcdSortie.print("Tapez vos 4 chiffres");
  lcdSortie.setCursor(0, 3);
  lcdSortie.print("(*:efface  #:valide)");

  codeSaisi[0] = '\0';
  indexCode = 0;
}

// ====================================================================
// GESTION DE LA BARRIÈRE (SERVOMOTEUR SG90 SUR GPIO 25)
// ====================================================================
void ouvrirBarriere() {
  servoBarriere.write(ANGLE_OUVERT);
  barriereOuverte = true;
  finBarriereMs = millis() + DUREE_OUVERTURE_MS;
  Serial.println("[BARRIERE] Ouverture servomoteur (90 deg - GPIO 25)");
}

void majBarriere() {
  if (barriereOuverte && (long)(millis() - finBarriereMs) >= 0) {
    servoBarriere.write(ANGLE_FERME);
    barriereOuverte = false;
    Serial.println("[BARRIERE] Fermeture servomoteur (0 deg)");
  }
}

// ====================================================================
// GESTION DU BUZZER (NON BLOQUANT SUR D27 / GPIO 27)
// ====================================================================
void jouerNote(int freq) {
  if (freq <= 0) {
    if (BUZZER_PASSIF) {
      pwmBuzzer.write(0);
    } else {
      digitalWrite(PIN_BUZZER, LOW);
    }
  } else {
    if (BUZZER_PASSIF) {
      pwmBuzzer.writeTone((double)freq);
    } else {
      digitalWrite(PIN_BUZZER, HIGH);
    }
  }
}

void lancerMelodie(const NoteBuzzer* notes, int count) {
  if (count <= 0) return;
  nbNotesBuzzer = (count > MAX_NOTES_BUZZER) ? MAX_NOTES_BUZZER : count;
  for (int i = 0; i < nbNotesBuzzer; i++) {
    fileBuzzer[i] = notes[i];
  }
  indexNoteBuzzer = 0;
  jouerNote(fileBuzzer[0].freq);
  finNoteBuzzerMs = millis() + fileBuzzer[0].dureeMs;
}

void majBuzzer() {
  if (nbNotesBuzzer == 0) return;
  if ((long)(millis() - finNoteBuzzerMs) >= 0) {
    indexNoteBuzzer++;
    if (indexNoteBuzzer >= nbNotesBuzzer) {
      jouerNote(0);
      nbNotesBuzzer = 0;
    } else {
      jouerNote(fileBuzzer[indexNoteBuzzer].freq);
      finNoteBuzzerMs = millis() + fileBuzzer[indexNoteBuzzer].dureeMs;
    }
  }
}

void sonTouche() {
  static const NoteBuzzer notes[] = { {2200, 45} };
  lancerMelodie(notes, 1);
}

void sonSucces() {
  static const NoteBuzzer notes[] = { {2200, 450} };
  lancerMelodie(notes, 1);
}

void sonErreur() {
  static const NoteBuzzer notes[] = { {450, 100}, {0, 80}, {450, 100}, {0, 80}, {450, 100} };
  lancerMelodie(notes, 5);
}

void attendreAvecMaj(unsigned long dureeMs) {
  unsigned long debut = millis();
  while ((millis() - debut) < dureeMs) {
    majBarriere();
    majBuzzer();
    delay(10);
  }
}

// ====================================================================
// GESTION DU WI-FI
// ====================================================================
void connecterWifi() {
  Serial.println("\n[WIFI] Scan des reseaux disponibles...");
  int n = WiFi.scanNetworks();
  String ssidExact = "";

  for (int i = 0; i < n; i++) {
    String s = WiFi.SSID(i);
    Serial.printf(" - '%s' (Signal: %d dBm, Canal: %d)\n", s.c_str(), WiFi.RSSI(i), WiFi.channel(i));
    
    // Détection automatique qui ignore les espaces cachés à la fin !
    String cible = String(WIFI_SSID);
    cible.trim();
    if (s.startsWith(cible)) {
      ssidExact = s;
    }
  }

  if (ssidExact.length() > 0) {
    Serial.printf("[WIFI] Reseau trouve ! Connexion avec le nom exact : '%s'\n", ssidExact.c_str());
  } else {
    ssidExact = WIFI_SSID;
    Serial.printf("[WIFI] Tentative avec : '%s'\n", ssidExact.c_str());
  }

  lcdSortie.setCursor(0, 2);
  lcdSortie.print("Connexion Wi-Fi...  ");

  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.setSleep(false);
  WiFi.begin(ssidExact.c_str(), WIFI_PASSWORD);

  // Attente de la connexion
  unsigned long debut = millis();
  while (WiFi.status() != WL_CONNECTED && (millis() - debut) < 20000) {
    delay(500);
    Serial.print(".");
  }

  if (WiFi.status() == WL_CONNECTED) {
    Serial.printf("\n[WIFI] CONNECTE ! IP ESP32 : %s (Canal %d)\n", WiFi.localIP().toString().c_str(), WiFi.channel());
    lcdSortie.clear();
    lcdSortie.setCursor(0, 0);
    lcdSortie.print("Borne de Sortie");
    lcdSortie.setCursor(0, 1);
    lcdSortie.print("Wi-Fi CONNECTE !");
    lcdSortie.setCursor(0, 2);
    lcdSortie.print("IP: ");
    lcdSortie.print(WiFi.localIP().toString());
    lcdSortie.setCursor(0, 3);
    lcdSortie.print("Systeme Pret !");
    sonSucces();
    attendreAvecMaj(3000);
  } else {
    Serial.printf("\n[WIFI] Statut actuel : %d\n", WiFi.status());
    lcdSortie.clear();
    lcdSortie.setCursor(0, 0);
    lcdSortie.print("Borne de Sortie");
    lcdSortie.setCursor(0, 1);
    lcdSortie.print("Wi-Fi EN ATTENTE...");
    lcdSortie.setCursor(0, 2);
    lcdSortie.print("Mode autonome");
    sonErreur();
    attendreAvecMaj(2000);
  }
  resetEcranSortie();
}

void maintenirWifi() {
  // L'ESP32 reconnecte automatiquement en arriere-plan grace a setAutoReconnect(true).
  // Ne pas appeler WiFi.disconnect() en boucle car cela interrompt la negociation DHCP !
  static bool etaitConnecte = false;
  bool estConnecte = (WiFi.status() == WL_CONNECTED);

  if (estConnecte && !etaitConnecte) {
    Serial.printf("[WIFI] Connexion retablie ! IP : %s\n", WiFi.localIP().toString().c_str());
    envoyerHeartbeat();
  }
  etaitConnecte = estConnecte;
}

// ====================================================================
// COMMUNICATION HTTP / JSON AVEC FLASK
// ====================================================================
bool posterJSON(const char* route, const String& payload, JsonDocument& reponseJSON) {
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("[HTTP] Erreur : Wi-Fi non connecte");
    return false;
  }

  HTTPClient http;
  String url = String(SERVEUR_URL) + route;
  http.begin(url);
  http.addHeader("Content-Type", "application/json");
  if (strlen(API_KEY) > 0) {
    http.addHeader("X-API-Key", API_KEY);
  }
  http.setTimeout(4000);

  int httpCode = http.POST(payload);
  if (httpCode <= 0) {
    Serial.printf("[HTTP] Erreur POST vers %s : %s\n", url.c_str(), http.errorToString(httpCode).c_str());
    http.end();
    return false;
  }

  String reponseTexte = http.getString();
  http.end();

  DeserializationError erreur = deserializeJson(reponseJSON, reponseTexte);
  if (erreur) {
    Serial.printf("[JSON] Erreur de parsing : %s\n", erreur.c_str());
    return false;
  }

  return true;
}

void envoyerHeartbeat() {
  if (WiFi.status() != WL_CONNECTED) return;
  JsonDocument doc;
  String payload = String("{\"ip\":\"") + WiFi.localIP().toString() + "\",\"rssi\":" + String(WiFi.RSSI()) + "}";
  posterJSON("/api/borne/heartbeat", payload, doc);
  Serial.println("[HEARTBEAT] Signe de vie envoye au serveur");
}

// ====================================================================
// ACTION : DEMANDE DE TICKET À L'ENTRÉE (Serveur Flask & MySQL)
// ====================================================================
void delivrerTicketEntree() {
  Serial.println("\n--- [ENTREE] DEMANDE DE TICKET AU SERVEUR ---");

  lcdEntree.clear();
  lcdEntree.setCursor(0, 0);
  lcdEntree.print("Contact serveur.");
  lcdEntree.setCursor(0, 1);
  lcdEntree.print("Veuillez attendre");

  JsonDocument reponse;
  bool succes = posterJSON("/api/entree", "{}", reponse);

  if (!succes) {
    Serial.println("[ENTREE] Erreur de communication serveur");
    lcdEntree.clear();
    lcdEntree.setCursor(0, 0);
    lcdEntree.print("ERREUR SERVEUR");
    lcdEntree.setCursor(0, 1);
    lcdEntree.print("Reessayez...");
    sonErreur();
    attendreAvecMaj(2500);
    resetEcranEntree();
    return;
  }

  bool ok = reponse["ok"] | false;
  const char* motif = reponse["motif"] | "REFUS";

  // CAS 1 : REFUS DU SERVEUR (ex: Parking Plein)
  if (!ok) {
    Serial.printf("[ENTREE] Refus serveur : %s\n", motif);
    lcdEntree.clear();
    if (strcmp(motif, "PARKING_PLEIN") == 0) {
      lcdEntree.setCursor(0, 0);
      lcdEntree.print("PARKING COMPLET");
      lcdEntree.setCursor(0, 1);
      lcdEntree.print("Aucune place !");
    } else {
      lcdEntree.setCursor(0, 0);
      lcdEntree.print("ACCES REFUSE");
      lcdEntree.setCursor(0, 1);
      lcdEntree.print(motif);
    }
    sonErreur();
    attendreAvecMaj(3000);
    resetEcranEntree();
    return;
  }

  // CAS 2 : SUCCÈS -> TICKET CRÉÉ DANS MYSQL
  const char* code = reponse["ticket"]["code"] | "----";
  int places = reponse["places_libres"] | 0;

  Serial.printf("[ENTREE] Ticket %s cree avec succes ! Places restantes : %d\n", code, places);

  // Affichage sur l'écran d'entrée
  lcdEntree.clear();
  lcdEntree.setCursor(0, 0);
  lcdEntree.printf("Ticket: %s", code);
  lcdEntree.setCursor(0, 1);
  lcdEntree.print("Barriere ouverte");

  // Déclenchement du compte à rebours de 20s pour noter le code
  entreeActive = true;
  finAffichageEntreeMs = millis() + DUREE_ENTREE_MS;

  sonSucces();
  ouvrirBarriere();
}

// ====================================================================
// ACTION : VÉRIFICATION ET SORTIE (Serveur Flask & MySQL)
// ====================================================================
void verifierTicketSortie() {
  Serial.printf("\n--- [SORTIE] INTERROGATION DU SERVEUR POUR : %s ---\n", codeSaisi);

  lcdSortie.setCursor(0, 2);
  lcdSortie.print("Verification...     ");

  String payload = String("{\"code\":\"") + codeSaisi + "\"}";
  JsonDocument reponse;
  bool succes = posterJSON("/api/sortie/verifier", payload, reponse);

  if (!succes) {
    Serial.println("[SORTIE] Erreur serveur");
    lcdSortie.setCursor(0, 2);
    lcdSortie.print("ERREUR SERVEUR      ");
    lcdSortie.setCursor(0, 3);
    lcdSortie.print("Serveur injoignable ");
    sonErreur();
    attendreAvecMaj(2500);
    resetEcranSortie();
    return;
  }

  bool autorise = reponse["autorise"] | false;
  const char* motif = reponse["motif"] | "REFUS";
  int cents = reponse["montant_cents"] | 0;
  int minutes = reponse["duree_minutes"] | 0;
  int heures = minutes / 60;
  int restMinutes = minutes % 60;

  // CAS 1 : SORTIE AUTORISÉE (Ticket payé ou gratuit)
  if (autorise) {
    Serial.printf("[SORTIE] Autorise ! Duree : %dh%02d, Montant : %d.%02d EUR\n", heures, restMinutes, cents / 100, cents % 100);

    lcdSortie.clear();
    lcdSortie.setCursor(0, 0);
    lcdSortie.printf("Ticket: %s", codeSaisi);
    lcdSortie.setCursor(0, 1);
    lcdSortie.printf("Duree: %dh%02d", heures, restMinutes);
    lcdSortie.setCursor(0, 2);
    if (cents == 0) {
      lcdSortie.print("Montant: GRATUIT");
    } else {
      lcdSortie.printf("Montant: %d,%02d EUR", cents / 100, cents % 100);
    }
    lcdSortie.setCursor(0, 3);
    lcdSortie.print("Paiement valide !   ");

    sonSucces();
    ouvrirBarriere();

    // ==============================================================
    //  L'EFFET WAOUH : ON EFFACE L'ÉCRAN D'ENTRÉE IMMÉDIATEMENT !
    // ==============================================================
    Serial.println("[WAOUH] Effacement instantane du petit ecran d'entree !");
    resetEcranEntree();

    attendreAvecMaj(3500);
    resetEcranSortie();
    return;
  }

  // CAS 2 : REFUS DE SORTIE
  Serial.printf("[SORTIE] Refus : %s\n", motif);
  lcdSortie.clear();
  lcdSortie.setCursor(0, 0);
  lcdSortie.printf("Ticket: %s", codeSaisi);

  if (strcmp(motif, "NON_PAYE") == 0) {
    lcdSortie.setCursor(0, 1);
    lcdSortie.printf("A PAYER: %d,%02d EUR", cents / 100, cents % 100);
    lcdSortie.setCursor(0, 2);
    lcdSortie.print("TICKET NON REGLE !  ");
    lcdSortie.setCursor(0, 3);
    lcdSortie.print("Reglez sur caisse   ");
  } else if (strcmp(motif, "DEJA_SORTI") == 0) {
    lcdSortie.setCursor(0, 1);
    lcdSortie.print("TICKET DEJA UTILISE ");
    lcdSortie.setCursor(0, 2);
    lcdSortie.print("SORTIE REFUSEE !    ");
  } else if (strcmp(motif, "TICKET_INCONNU") == 0) {
    lcdSortie.setCursor(0, 1);
    lcdSortie.print("TICKET INCONNU      ");
    lcdSortie.setCursor(0, 2);
    lcdSortie.print("Verifiez votre code ");
  } else {
    lcdSortie.setCursor(0, 1);
    lcdSortie.print("SORTIE REFUSEE      ");
    lcdSortie.setCursor(0, 2);
    lcdSortie.print(motif);
  }

  sonErreur();
  attendreAvecMaj(3000);
  resetEcranSortie();
}

// ====================================================================
// SETUP
// ====================================================================
void setup() {
  Serial.begin(115200);
  delay(1000);
  Serial.println("\n=======================================================");
  Serial.println("  MISSION 7 : BORNE CONNECTEE AVEC FLASK & MYSQL      ");
  Serial.println("=======================================================");

  pinMode(buttonPin, INPUT_PULLUP);

  // Configuration servomoteur SG90 (Barriere sur GPIO 25)
  ESP32PWM::allocateTimer(0);
  ESP32PWM::allocateTimer(1);
  ESP32PWM::allocateTimer(2);
  ESP32PWM::allocateTimer(3);
  servoBarriere.setPeriodHertz(50);             // 50Hz standard pour servomoteur SG90
  servoBarriere.attach(PIN_BARRIERE, 500, 2400); // 500us a 2400us pour course 0-180 deg
  servoBarriere.write(ANGLE_FERME);             // Position fermee au depart (0 deg)

  // Configuration Buzzer (sur D27 / GPIO 27)
  if (BUZZER_PASSIF) {
    pwmBuzzer.attachPin(PIN_BUZZER, 2000, 8);
    pwmBuzzer.write(0);
  } else {
    pinMode(PIN_BUZZER, OUTPUT);
    digitalWrite(PIN_BUZZER, LOW);
  }

  // Initialisation écran Sortie (20x4 sur D21/D22)
  Wire.begin(21, 22);
  lcdSortie.init();
  lcdSortie.backlight();

  // Initialisation écran Entrée (16x2 sur D32/D33)
  I2C_Entree.begin(32, 33);
  lcdEntree.init();
  lcdEntree.backlight();

  resetEcranEntree();
  resetEcranSortie();

  // Connexion au Wi-Fi
  connecterWifi();
  envoyerHeartbeat();

  Serial.println("Systeme operationnel !");
}

// ====================================================================
// LOOP PRINCIPALE
// ====================================================================
void loop() {
  majBarriere();
  majBuzzer();
  maintenirWifi();

  // Signe de vie au serveur toutes les 30s
  if ((millis() - dernierHeartbeatMs) >= INTERVALLE_HEARTBEAT_MS) {
    dernierHeartbeatMs = millis();
    envoyerHeartbeat();
  }

  // Fin du délai d'affichage de 20s de l'entrée
  if (entreeActive && millis() >= finAffichageEntreeMs) {
    resetEcranEntree();
  }

  // Bouton poussoir physique d'entrée
  int buttonState = digitalRead(buttonPin);
  if (buttonState == LOW && lastButtonState == HIGH) {
    sonTouche();
    attendreAvecMaj(40);
    delivrerTicketEntree();
  }
  lastButtonState = buttonState;

  // Clavier 4x3
  char key = keypad.getKey();
  if (key) {
    // Touche '*' : Effacer ou Demander ticket
    if (key == '*') {
      sonTouche();
      if (indexCode > 0) {
        Serial.println("[SORTIE] Saisie annulee");
        resetEcranSortie();
      } else {
        attendreAvecMaj(40);
        delivrerTicketEntree();
      }
    }

    // Touche '#' : Validation de la sortie auprès du serveur
    else if (key == '#') {
      if (indexCode == 4) {
        sonTouche();
        attendreAvecMaj(40);
        verifierTicketSortie();
      } else {
        sonErreur();
        Serial.println("[SORTIE] Code incomplet (4 chiffres requis)");
      }
    }

    // Chiffres 0 à 9 : Saisie du code à la sortie
    else if (key >= '0' && key <= '9' && indexCode < 4) {
      sonTouche();
      codeSaisi[indexCode] = key;
      indexCode++;
      codeSaisi[indexCode] = '\0';

      // Affichage direct du chiffre tapé
      lcdSortie.setCursor(8 + (indexCode - 1), 1);
      lcdSortie.print(key);

      Serial.print("Chiffre : ");
      Serial.println(key);
    }
  }
}
