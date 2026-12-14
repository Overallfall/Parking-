// ===== Mini-projet Parking intelligent - barriere SANS Wi-Fi (version de secours, "code 78") =====
// Carte : ideaspark ESP8266 0.96" OLED - Outils > Carte : NodeMCU 1.0 (ESP-12E Module)
//
// Cablage :
//   RC522 : VCC->3V  GND->G  RST->D3  NSS->D8  SCK->D5  MOSI->D7  MISO->D6
//   Servo : rouge->VV (5V USB)  marron->G  orange->D1
//   Capteur inductif NPN : marron->+12V  bleu->-12V (relie au G de l'ESP)  noir->D2
//
// Fonctionnement : seul un badge de la liste ouvre ; la barriere reste ouverte
// tant qu'un vehicule est dessous ; servo coupe a l'arret (il ne force pas).

#include <SPI.h>
#include <MFRC522.h>
#include <Servo.h>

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

// ----- Badges autorises -----
String badgesAutorises[] = { "A5 7B B4 89" };
const int NB_BADGES = sizeof(badgesAutorises) / sizeof(badgesAutorises[0]);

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

bool badgeAutorise(String uid) {
  for (int i = 0; i < NB_BADGES; i++) {
    if (uid == badgesAutorises[i]) return true;
  }
  return false;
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

// ---------------------------------------------------------------
void setup() {
  Serial.begin(115200);
  delay(200);
  Serial.println();
  Serial.println("=== Barriere sans Wi-Fi (badge local) - demarrage ===");

  pinMode(DETECTEUR, INPUT_PULLUP);
  barriere.attach(SERVO_PIN, 500, 2400);
  barriere.write(ANGLE_FERME);

  SPI.begin();
  rfid.PCD_Init();
  Serial.print("Version RC522 : 0x");
  Serial.println(rfid.PCD_ReadRegister(rfid.VersionReg), HEX);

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
    if (badgeAutorise(uid)) {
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

  delay(10);
}
