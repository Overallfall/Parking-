// Test du servo de la barriere : monte doucement de 0 a 30 degres, attend, redescend, en boucle
// Cablage : marron->G  rouge->VV  orange->D1
#include <Servo.h>

Servo barriere;

const int ANGLE_FERME  = 0;    // barriere baissee
const int ANGLE_TEST   = 30;   // ouverture "un peu" (change si tu veux)
const int VITESSE_MS   = 20;   // temps entre chaque degre (plus grand = plus doux)

void setup() {
  Serial.begin(115200);
  barriere.attach(D1, 500, 2400);   // signal du servo sur D1
  barriere.write(ANGLE_FERME);
  delay(1000);
  Serial.println("Test barriere : ouverture / fermeture");
}

void bouger(int depart, int arrivee) {
  int pas = (arrivee > depart) ? 1 : -1;
  for (int a = depart; a != arrivee + pas; a += pas) {
    barriere.write(a);
    delay(VITESSE_MS);
  }
}

void loop() {
  Serial.println("Ouverture...");
  bouger(ANGLE_FERME, ANGLE_TEST);
  delay(1000);

  Serial.println("Fermeture...");
  bouger(ANGLE_TEST, ANGLE_FERME);
  delay(1000);
}
