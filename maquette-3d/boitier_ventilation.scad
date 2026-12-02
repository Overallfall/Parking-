// =====================================================
//  BOÎTIER PROJET 1 : ventilation + capteurs de gaz
//  ESP32 sur grande breadboard, ventilo 80 mm, capteur MQ, DHT11
//  Imprimante : Creality CR-10S (plateau 300 x 300 mm)
//  Toutes les cotes sont en millimètres.
//
//  piece = "boite"     -> le boîtier
//  piece = "couvercle" -> le couvercle (à imprimer à plat, face lisse en bas)
//  piece = "tout"      -> aperçu des deux pièces
// =====================================================

piece = "tout";

// ---------- Dimensions intérieures ----------
IX = 205;   // longueur intérieure (axe X)
IY = 130;   // largeur intérieure (axe Y)
IZ = 95;    // hauteur intérieure
ep = 2.5;   // épaisseur des parois
jeu = 0.4;  // jeu pour l'emboîtement du couvercle

// ---------- Breadboard (830 points) ----------
bb_l = 166;  bb_w = 56;     // dimensions + petit jeu
bb_x = 6;    bb_y = 6;      // position dans la boîte (coin avant gauche)

// ---------- Ventilateur 80 mm (paroi droite) ----------
fan_trou   = 76;     // diamètre de passage d'air
fan_vis    = 71.5;   // entraxe standard des vis d'un ventilo 80 mm
fan_vis_d  = 4.3;
fan_cy     = IY/2 + 10;  // décalé vers l'arrière pour laisser la breadboard devant
fan_cz     = 50;         // hauteur du centre au-dessus du fond intérieur

// ---------- Ouverture USB de l'ESP32 (paroi gauche) ----------
usb_y = bb_y + bb_w/2;   // centrée sur la breadboard
usb_w = 30;  usb_h = 18;  usb_z = 12;

$fn = 72;

if (piece == "boite") boite();
else if (piece == "couvercle") couvercle();
else {
    boite();
    translate([0, IY + 2*ep + 15, 0]) couvercle();
}

module boite() {
    OX = IX + 2*ep;  OY = IY + 2*ep;  OZ = IZ + ep;
    difference() {
        cube([OX, OY, OZ]);
        // vide intérieur
        translate([ep, ep, ep]) cube([IX, IY, IZ + 1]);

        // --- trou ventilateur + 4 vis (paroi droite, X max) ---
        translate([OX - ep - 1, ep + fan_cy, ep + fan_cz]) rotate([0, 90, 0]) {
            difference() {
                cylinder(d = fan_trou, h = ep + 2);
                // barreaux verticaux de protection (servent aussi de support à l'impression)
                for (k=[-2:2]) translate([-50, k*15 - 1.25, -1]) cube([100, 2.5, ep + 4]);
            }
            for (a=[-1,1], b=[-1,1])
                translate([a*fan_vis/2, b*fan_vis/2, 0]) cylinder(d = fan_vis_d, h = ep + 2);
        }

        // --- grille d'entrée d'air (paroi gauche, côté arrière, devant le capteur MQ) ---
        for (j=[0:6], k=[0:3])
            translate([-1, ep + 72 + j*7.5, ep + 15 + k*16])
                cube([ep + 2, 4, 11]);

        // --- ouverture USB ESP32 (paroi gauche) ---
        translate([-1, ep + usb_y - usb_w/2, ep + usb_z]) cube([ep + 2, usb_w, usb_h]);

        // --- 2 passages de câbles (paroi arrière) : capteurs parking + alimentation ---
        for (x=[40, 90])
            translate([ep + x, OY - ep - 1, ep + 15]) rotate([-90, 0, 0]) cylinder(d = 10, h = ep + 2);

        // --- fentes d'aération en façade, près du DHT11 ---
        for (j=[0:5])
            translate([ep + 120 + j*7, -1, ep + 40]) cube([4, ep + 2, 30]);

        // --- texte gravé en façade ---
        translate([ep + 55, 0.6, ep + 60]) rotate([90, 0, 0])
            linear_extrude(1) text("VENTILATION", size = 9, font = "DejaVu Sans:style=Bold", halign = "center");
    }

    // --- logement breadboard (petites bordures au fond) ---
    translate([ep, ep, ep]) {
        bord = 1.6; h = 4;
        difference() {
            translate([bb_x - bord, bb_y - bord, 0]) cube([bb_l + 2*bord, bb_w + 2*bord, h]);
            translate([bb_x, bb_y, -1]) cube([bb_l, bb_w, h + 2]);
        }
    }

    // --- support pour le relais / module de commande (à coller avec scotch double face) ---
    translate([ep + 120, ep + IY - 42, ep]) socle(34, 28);
    // --- socle surélevé pour le capteur MQ, près de la grille d'entrée ---
    translate([ep + 8, ep + IY - 42, ep]) socle(36, 26);
    // --- socle pour le DHT11 ---
    translate([ep + 60, ep + IY - 42, ep]) socle(32, 20);
}

// petit plateau avec rebord : le module se pose dedans
module socle(l, w) {
    difference() {
        cube([l + 3, w + 3, 8]);
        translate([1.5, 1.5, 3]) cube([l, w, 10]);
    }
}

module couvercle() {
    OX = IX + 2*ep;  OY = IY + 2*ep;
    difference() {
        union() {
            cube([OX, OY, ep]);
            // lèvre qui rentre dans la boîte
            translate([ep + jeu, ep + jeu, 0])
                difference() {
                    cube([IX - 2*jeu, IY - 2*jeu, ep + 6]);
                    translate([2, 2, -1]) cube([IX - 2*jeu - 4, IY - 2*jeu - 4, 20]);
                }
        }
        // fentes d'aération au-dessus des capteurs MQ / DHT11.
        // Le couvercle s'imprime lèvre vers le haut : pour le poser, on le retourne
        // en le basculant vers l'avant, donc l'arrière de la boîte = le bord Y=0 ici.
        for (j=[0:10])
            translate([ep + 12 + j*8, ep + 12, -1]) cube([4, 32, ep + 2]);
        // encoche pour soulever le couvercle
        translate([OX/2 - 12, -1, -1]) cube([24, ep + jeu + 1.5, 1.2]);
    }
}
