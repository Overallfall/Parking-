/*
  Parking intelligent - Zone B : VERSION SIMULATION (Wokwi)
  ---------------------------------------------------------
  Même logique que parking_zoneB.ino, mais SANS WiFi et SANS serveur :
  tout tourne dans la simulation. C'est fait pour tester les capteurs,
  les LED et l'affichage du panneau avant d'avoir le matériel.

  Pour voir "COMPLET" : la zone A est simulée comme déjà pleine
  (voir PLACES_A_OCCUPEES ci-dessous), donc il suffit d'occuper
  les 3 places de la zone B.

  Dans Wokwi : clique sur un capteur HC-SR04 pendant que ça tourne,
  et change la distance. En dessous de 15 cm, la place passe occupée.
*/

#include <LiquidCrystal_I2C.h>

// Réglages
const int SEUIL_CM = 15;          // en dessous = une voiture est là
const int NB_CONFIRMATIONS = 3;   // 3 mesures identiques de suite avant de changer d'état
const int PLACES_A_OCCUPEES = 3;  // zone A simulée (0 à 3). 3 = zone A pleine
const char* MESSAGE_PANNEAU = "Fermeture a 22 h";   // pas d'accents : le LCD ne les gère pas

// Branchements (identiques à la version réelle)
const int NB_PLACES = 3;                       // B1, B2, B3 (B3 = place PMR)
const int PIN_TRIG[NB_PLACES]      = {5, 18, 19};
const int PIN_ECHO[NB_PLACES]      = {34, 35, 32};
const int PIN_LED_VERTE[NB_PLACES] = {25, 26, 27};
const int PIN_LED_ROUGE[NB_PLACES] = {14, 16, 17};
const int PIN_LED_BLEUE = 23;                  // LED bleue de la place PMR

LiquidCrystal_I2C lcd(0x27, 20, 4);

bool occupee[NB_PLACES];
int  compteur[NB_PLACES];

long mesurerCm(int i) {
  digitalWrite(PIN_TRIG[i], LOW);
  delayMicroseconds(2);
  digitalWrite(PIN_TRIG[i], HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG[i], LOW);
  long duree = pulseIn(PIN_ECHO[i], HIGH, 30000);
  if (duree == 0) return 999;
  return duree * 0.034 / 2;
}

void majLeds(int i) {
  digitalWrite(PIN_LED_VERTE[i], occupee[i] ? LOW : HIGH);
  digitalWrite(PIN_LED_ROUGE[i], occupee[i] ? HIGH : LOW);
}

void ecrireLigne(int ligne, String texte) {
  while (texte.length() < 20) texte += ' ';
  lcd.setCursor(0, ligne);
  lcd.print(texte.substring(0, 20));
}

String centrer(String texte) {
  int marge = (20 - texte.length()) / 2;
  String s = "";
  for (int k = 0; k < marge; k++) s += ' ';
  return s + texte;
}

int compterLibres() {
  int libresB = 0;
  for (int i = 0; i < NB_PLACES; i++) if (!occupee[i]) libresB++;
  return libresB + (3 - PLACES_A_OCCUPEES);     // zone B + zone A simulée
}

void afficherPanneau() {
  int libres = compterLibres();
  ecrireLigne(0, centrer("PARKING INTELLIGENT"));
  if (libres == 0) ecrireLigne(1, centrer("COMPLET"));
  else ecrireLigne(1, "Places libres : " + String(libres));
  String msg = String(MESSAGE_PANNEAU);
  ecrireLigne(2, msg.substring(0, min(20, (int)msg.length())));
  ecrireLigne(3, msg.length() > 20 ? msg.substring(20, min(40, (int)msg.length())) : "");
}

void setup() {
  Serial.begin(115200);

  for (int i = 0; i < NB_PLACES; i++) {
    pinMode(PIN_TRIG[i], OUTPUT);
    pinMode(PIN_ECHO[i], INPUT);
    pinMode(PIN_LED_VERTE[i], OUTPUT);
    pinMode(PIN_LED_ROUGE[i], OUTPUT);
  }
  pinMode(PIN_LED_BLEUE, OUTPUT);
  digitalWrite(PIN_LED_BLEUE, HIGH);     // place PMR signalée en bleu en permanence

  lcd.init();
  lcd.backlight();

  for (int i = 0; i < NB_PLACES; i++) {
    occupee[i] = mesurerCm(i) < SEUIL_CM;
    compteur[i] = 0;
    majLeds(i);
  }
  afficherPanneau();
  Serial.println("Simulation prete. Change la distance d'un capteur pour occuper une place.");
}

void loop() {
  bool changement = false;

  for (int i = 0; i < NB_PLACES; i++) {
    bool vu = mesurerCm(i) < SEUIL_CM;
    if (vu != occupee[i]) {
      compteur[i]++;
      if (compteur[i] >= NB_CONFIRMATIONS) {
        occupee[i] = vu;
        compteur[i] = 0;
        majLeds(i);
        changement = true;
        // Ici, la version réelle enverrait l'état au serveur (POST /api/place)
        Serial.printf("Place B%d -> %s\n", i + 1, occupee[i] ? "OCCUPEE" : "libre");
      }
    } else {
      compteur[i] = 0;
    }
    delay(60);
  }

  if (changement) afficherPanneau();
}
