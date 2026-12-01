/*
  Mini-projet "Parking intelligent" - Mission 4 : zone B + panneau d'entree
  VERSION SANS WIFI : tout se passe dans l'ESP32, pas besoin de serveur.

  Carte     : ESP32 Dev Module
  Afficheur : Grove LCD RGB Backlight v4.0 (16x2, I2C)
  Bibliotheque : "Grove LCD RGB Backlight" (deja installee)

  CABLAGE
     Ecran Grove : jaune (SCL) -> D22, blanc (SDA) -> D21,
                   rouge (VCC) -> VIN (5 V obligatoire), noir -> GND
     Capteurs HC-SR04 (VCC sur rail 3V3, GND sur rail GND) :
        B1 : Trig D5   Echo D34
        B2 : Trig D18  Echo D35
        B3 : Trig D19  Echo D32   (B3 = place PMR)
     LED verte Grove "places libres"  : jaune -> D33
     LED verte Grove "zone complete"  : jaune -> D4
     Buzzer Grove (optionnel)         : jaune -> D13

  Ce que fait l'ecran :
     VERT   "Places libres: X"   tant qu'il reste de la place
     ORANGE "ZONE B COMPLETE"    quand les 3 places sont prises,
            avec "Veuillez acceder a un autre etage" qui defile en bas
*/

#include <Wire.h>
#include "rgb_lcd.h"

// ================== REGLAGES ==================
const int  NB_PLACES        = 3;      // 1 pour tester avec un seul capteur
const int  SEUIL_CM         = 15;     // en dessous de 15 cm => une voiture est la
const int  NB_CONFIRMATIONS = 3;      // 3 mesures identiques de suite (anti-parasites)
const bool BUZZER_PRESENT   = false;  // mets true si le buzzer est branche sur D13
const bool UTILISER_2E_LED  = true;   // mets false si tu n'as branche que la LED du 33
const char* MESSAGE_COMPLET = "Veuillez acceder a un autre etage";   // pas d'accents
// ==============================================

const int MAX_PLACES = 3;
const int PIN_TRIG[MAX_PLACES] = {5, 18, 19};
const int PIN_ECHO[MAX_PLACES] = {34, 35, 32};   // 34 et 35 = entrees seulement
const int PIN_LED_LIBRE   = 33;
const int PIN_LED_COMPLET = 4;
const int PIN_BUZZER      = 13;
const int LARGEUR = 16;

rgb_lcd lcd;

bool occupee[MAX_PLACES];
int  compteur[MAX_PLACES];
int  decalage = 0;
unsigned long dernierDefilement = 0;

// ---------- Affichage ----------

void ecrireLigne(int ligne, String texte) {
  while (texte.length() < LARGEUR) texte += ' ';
  lcd.setCursor(0, ligne);
  lcd.print(texte.substring(0, LARGEUR));
}

String centrer(String texte) {
  int marge = (LARGEUR - texte.length()) / 2;
  String s = "";
  for (int k = 0; k < marge; k++) s += ' ';
  return s + texte;
}

// Fait defiler un texte trop long pour l'ecran
String faireDefiler(const String& texte) {
  if (texte.length() <= LARGEUR) return texte;
  String boucle = texte + "   ";
  int i = decalage % boucle.length();
  String vue = boucle.substring(i) + boucle;
  return vue.substring(0, LARGEUR);
}

int placesLibres() {
  int n = 0;
  for (int i = 0; i < NB_PLACES; i++) if (!occupee[i]) n++;
  return n;
}

bool zoneBPleine() {
  return placesLibres() == 0;
}

// Ligne du bas : quelles places sont libres, ex. "B1:L B2:O B3:L"
String etatPlaces() {
  String s = "";
  for (int i = 0; i < NB_PLACES; i++) {
    s += "B" + String(i + 1) + ":" + (occupee[i] ? "O" : "L");
    if (i < NB_PLACES - 1) s += " ";
  }
  return s;
}

void afficherPanneau() {
  if (zoneBPleine()) {
    lcd.setRGB(255, 90, 0);                       // orange
    ecrireLigne(0, centrer("ZONE B COMPLETE"));
    ecrireLigne(1, faireDefiler(String(MESSAGE_COMPLET)));
  } else {
    lcd.setRGB(0, 180, 0);                        // vert
    ecrireLigne(0, "Places libres: " + String(placesLibres()));
    ecrireLigne(1, etatPlaces());
  }
}

// ---------- Capteurs ----------

long mesurerCm(int i) {
  digitalWrite(PIN_TRIG[i], LOW);
  delayMicroseconds(2);
  digitalWrite(PIN_TRIG[i], HIGH);      // impulsion de 10 us = "envoie un ultrason"
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG[i], LOW);
  long duree = pulseIn(PIN_ECHO[i], HIGH, 30000);
  if (duree == 0) return 999;           // rien recu = rien devant
  return duree * 0.034 / 2;             // vitesse du son 0,034 cm/us, aller-retour
}

// ---------- LED et buzzer ----------

void majLeds() {
  bool pleine = zoneBPleine();
  digitalWrite(PIN_LED_LIBRE, pleine ? LOW : HIGH);
  if (UTILISER_2E_LED) digitalWrite(PIN_LED_COMPLET, pleine ? HIGH : LOW);
}

void bip(int frequence, int duree) {
  if (!BUZZER_PRESENT) return;
  tone(PIN_BUZZER, frequence);
  delay(duree);
  noTone(PIN_BUZZER);
}

void signalerChangement(int i) {
  if (!BUZZER_PRESENT) return;
  if (occupee[i]) {
    if (i == 2) { bip(2600, 100); delay(80); bip(2600, 100); }   // place PMR
    else bip(1400, 120);
    if (zoneBPleine()) { delay(150); bip(900, 400); }            // zone complete
  } else {
    bip(2200, 100);                                              // place liberee
  }
}

// ---------- Programme principal ----------

void setup() {
  Serial.begin(115200);

  for (int i = 0; i < NB_PLACES; i++) {
    pinMode(PIN_TRIG[i], OUTPUT);
    pinMode(PIN_ECHO[i], INPUT);
  }
  pinMode(PIN_LED_LIBRE, OUTPUT);
  if (UTILISER_2E_LED) pinMode(PIN_LED_COMPLET, OUTPUT);
  if (BUZZER_PRESENT) pinMode(PIN_BUZZER, OUTPUT);

  Wire.begin(21, 22);                   // I2C : SDA 21, SCL 22
  lcd.begin(16, 2);
  lcd.setRGB(0, 0, 255);                // bleu au demarrage
  ecrireLigne(0, centrer("PARKING BTS"));
  ecrireLigne(1, centrer("Demarrage..."));
  delay(1500);

  for (int i = 0; i < NB_PLACES; i++) {
    occupee[i] = mesurerCm(i) < SEUIL_CM;
    compteur[i] = 0;
    delay(50);
  }
  majLeds();
  afficherPanneau();
  Serial.println("Parking pret (version sans WiFi)");
}

void loop() {
  for (int i = 0; i < NB_PLACES; i++) {
    bool vu = mesurerCm(i) < SEUIL_CM;
    if (vu != occupee[i]) {
      compteur[i]++;
      if (compteur[i] >= NB_CONFIRMATIONS) {      // changement confirme
        occupee[i] = vu;
        compteur[i] = 0;
        Serial.printf("Place B%d : %s  -> %d libre(s)\n",
                      i + 1, occupee[i] ? "occupee" : "libre", placesLibres());
        majLeds();
        signalerChangement(i);
        afficherPanneau();
      }
    } else {
      compteur[i] = 0;
    }
    delay(60);
  }

  // Fait defiler le message quand la zone est complete
  if (zoneBPleine() && millis() - dernierDefilement > 400) {
    dernierDefilement = millis();
    decalage++;
    ecrireLigne(1, faireDefiler(String(MESSAGE_COMPLET)));
  }
}
