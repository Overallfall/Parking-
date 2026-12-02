/* Cockpit de supervision — KPI, tableaux, matrice et télémétrie. */

const $ = (id) => document.getElementById(id);

const REFRESH_MS = 5000;

const ETAT = {
  auto: true,
  chargement: false,
  dernierSucces: null,
  horsLigne: false,
  minuteur: null,
};

/* ------------------------------------------------------------------ */
/*  Formatage                                                          */
/* ------------------------------------------------------------------ */
function euro(cents) {
  return (Number(cents || 0) / 100).toFixed(2).replace(".", ",") + " €";
}

function duree(minutes) {
  const total = Math.max(0, Number(minutes) || 0);
  if (total < 60) return total + " min";
  const h = Math.floor(total / 60);
  const m = total % 60;
  return h + " h " + String(m).padStart(2, "0");
}

function heure(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString("fr-FR", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function heureCourte(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
}

function heureSecondes(iso) {
  if (!iso) return "--:--:--";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "--:--:--";
  return d.toLocaleTimeString("fr-FR");
}

function memeJour(iso) {
  if (!iso) return false;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return false;
  const maintenant = new Date();
  return (
    d.getFullYear() === maintenant.getFullYear() &&
    d.getMonth() === maintenant.getMonth() &&
    d.getDate() === maintenant.getDate()
  );
}

function pourcent(valeur, total) {
  if (!total) return 0;
  return Math.max(0, Math.min(100, Math.round((valeur / total) * 100)));
}

function barre(id, pourcentage) {
  const noeud = $(id);
  if (noeud) noeud.style.width = pourcentage + "%";
}

/* ------------------------------------------------------------------ */
/*  Badges / points d'état                                             */
/* ------------------------------------------------------------------ */
const STATUTS = {
  en_cours: ["À RÉGLER", "bg-amber-400/15 text-amber-300 border border-amber-400/30"],
  paye: ["PAYÉ", "bg-secondary/15 text-secondary border border-secondary/30"],
  sorti: ["SORTI", "bg-surface-container-highest text-on-surface-variant border border-outline-variant/30"],
};

const TYPES_EVENEMENT = {
  entree: "text-tertiary",
  paiement: "text-secondary",
  sortie: "text-primary",
  entree_refusee: "text-error",
  sortie_refusee: "text-error",
  erreur: "text-error",
};

function pastille(id, ton) {
  const noeud = $(id);
  if (!noeud) return;
  const couleurs = {
    ok: "bg-secondary shadow-[0_0_8px_rgba(78,222,163,0.8)]",
    warn: "bg-amber-400 shadow-[0_0_8px_rgba(245,158,11,0.8)]",
    off: "bg-error shadow-[0_0_8px_rgba(255,180,171,0.8)]",
    idle: "bg-outline",
  };
  noeud.className = "h-2.5 w-2.5 rounded-full " + (couleurs[ton] || couleurs.idle);
}

/* ------------------------------------------------------------------ */
/*  KPI                                                                */
/* ------------------------------------------------------------------ */
function afficherKpi(donnees) {
  const capacite = Number(donnees.capacite) || 0;
  const occupes = Number(donnees.occupes) || 0;
  const libres = Number(donnees.libres) || 0;
  const pctLibres = pourcent(libres, capacite);
  const pctOccupes = pourcent(occupes, capacite);
  const pctAPayer = pourcent(donnees.a_payer, Math.max(occupes, 1));
  const pctRecette = pourcent(donnees.paiements_jour, Math.max(donnees.entrees_jour, 1));

  $("stat-libres").textContent = libres;
  $("stat-capacite").textContent = capacite;
  $("stat-libres-pct-label").textContent = pctLibres + " % libre";
  $("stat-libres-sub").textContent = occupes + " place(s) occupée(s)";
  barre("bar-libres", pctLibres);

  $("stat-occupes").textContent = occupes;
  $("stat-attente").textContent = (donnees.payes_en_attente || 0) + " en sortie";
  barre("bar-occupes", pctOccupes);

  $("stat-a-payer").textContent = donnees.a_payer || 0;
  $("stat-a-payer-sub").textContent = (donnees.a_payer || 0) + " ticket(s)";
  barre("bar-a-payer", pctAPayer);

  $("stat-recette").textContent = euro(donnees.recette_jour_cents);
  $("stat-recette-badge").textContent = (donnees.paiements_jour || 0) + " paiement(s)";
  $("stat-recette-sub").textContent = (donnees.sorties_jour || 0) + " sortie(s) aujourd'hui";
  barre("bar-recette", pctRecette);
}

/* ------------------------------------------------------------------ */
/*  Tableau des véhicules présents                                     */
/* ------------------------------------------------------------------ */
function cellule(texte, classe) {
  const td = document.createElement("td");
  td.textContent = texte;
  td.className = classe || "";
  return td;
}

function ligneVide(colonnes, texte) {
  const tr = document.createElement("tr");
  const td = document.createElement("td");
  td.colSpan = colonnes;
  td.className = "px-space-md py-space-xl text-center text-on-surface-variant";
  td.textContent = texte;
  tr.append(td);
  return tr;
}

async function cloturerSortie(code) {
  try {
    const reponse = await fetch("/api/sortie/forcer", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ code }),
    });
    if (reponse.ok) {
      await chargerEtat();
    }
  } catch (_erreur) {
    // Ignore si serveur indisponible : le refresh suivant affichera l'etat reel
  }
}

function lignePresent(ticket) {
  const tr = document.createElement("tr");
  tr.className = "transition-colors hover:bg-surface-container/60";
  tr.append(
    cellule("#TK-" + ticket.code, "px-space-md py-space-sm font-label-code text-label-code font-semibold text-tertiary"),
    cellule(ticket.plaque || "—", "px-space-md py-space-sm text-on-surface-variant"),
    cellule(heureCourte(ticket.entree), "px-space-md py-space-sm font-label-code text-label-code text-on-surface-variant"),
    cellule(duree(ticket.duree_minutes), "px-space-md py-space-sm font-label-code text-label-code text-on-surface-variant")
  );

  const delaiDepasse = Boolean(ticket.delai_depasse);
  const montant = document.createElement("td");
  montant.className = "px-space-md py-space-sm font-label-code text-label-code font-semibold";
  if (delaiDepasse) {
    montant.textContent = "+" + euro(ticket.supplement_cents);
    montant.classList.add("text-error");
  } else if (ticket.gratuit) {
    montant.textContent = "Gratuit";
    montant.classList.add("text-secondary");
  } else {
    montant.textContent = euro(ticket.montant_cents);
    montant.classList.add(ticket.statut === "paye" ? "text-secondary" : "text-amber-300");
  }
  tr.append(montant);

  const statut = document.createElement("td");
  statut.className = "px-space-md py-space-sm";
  const badge = document.createElement("span");
  let [libelle, classes] = STATUTS[ticket.statut] || [ticket.statut, STATUTS.sorti[1]];
  if (ticket.statut === "paye" && delaiDepasse) {
    libelle = "DÉLAI DÉPASSÉ";
    classes = "bg-error/15 text-error border border-error/30";
  } else if (ticket.statut === "paye") {
    libelle = "PAYÉ · " + Number(ticket.grace_restante_secondes || 0) + "s";
  }
  badge.textContent = libelle;
  badge.className =
    "inline-flex rounded-full px-space-sm py-0.5 font-label-sm text-label-sm uppercase " + classes;
  statut.append(badge);
  tr.append(statut);

  const action = document.createElement("td");
  action.className = "px-space-md py-space-sm text-right";
  if (ticket.statut === "en_cours" || delaiDepasse) {
    const lien = document.createElement("a");
    lien.href = "/paiement?code=" + encodeURIComponent(ticket.code);
    lien.className =
      "inline-flex items-center gap-1 rounded-md px-space-sm py-1 font-body-sm text-body-sm font-semibold transition-colors " +
      (delaiDepasse
        ? "bg-error/15 text-error hover:bg-error/25"
        : "bg-secondary/15 text-secondary hover:bg-secondary/25");
    lien.textContent = delaiDepasse ? "Supplément" : "Encaisser";
    action.append(lien);
  } else {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className =
      "inline-flex items-center gap-1 rounded-md bg-tertiary/15 px-space-sm py-1 font-body-sm text-body-sm font-semibold text-tertiary transition-colors hover:bg-tertiary/25";
    btn.textContent = "Valider sortie";
    btn.addEventListener("click", () => {
      btn.disabled = true;
      cloturerSortie(ticket.code);
    });
    action.append(btn);
  }
  tr.append(action);

  return tr;
}

function afficherPresents(tickets) {
  const corps = $("table-presents");
  corps.replaceChildren();

  $("table-count").textContent = tickets.length;

  if (tickets.length === 0) {
    corps.append(ligneVide(7, "Aucun véhicule dans le parking pour le moment."));
    return;
  }

  tickets.forEach((ticket) => corps.append(lignePresent(ticket)));
}

/* ------------------------------------------------------------------ */
/*  Matrice des places                                                 */
/* ------------------------------------------------------------------ */
function afficherMatrice(capacite, occupes) {
  const matrice = $("slot-matrix");
  matrice.replaceChildren();

  const total = Math.max(0, Number(capacite) || 0);
  const utilises = Math.max(0, Math.min(Number(occupes) || 0, total));

  for (let i = 0; i < total; i += 1) {
    const occupee = i < utilises;
    const casee = document.createElement("div");

    casee.className =
      "flex aspect-square flex-col items-center justify-center gap-0.5 rounded-lg border font-label-code text-[10px] transition-colors " +
      (occupee
        ? "border-error/40 bg-error/10 text-error"
        : "border-secondary/25 bg-secondary/5 text-secondary/80");

    const icone = document.createElement("span");
    icone.className = "material-symbols-outlined text-[16px]";
    icone.textContent = occupee ? "directions_car" : "check";

    const numero = document.createElement("span");
    numero.textContent = "P" + String(i + 1).padStart(2, "0");

    casee.append(icone, numero);
    casee.title = occupee ? "Place occupée" : "Place libre";
    matrice.append(casee);
  }
}

/* ------------------------------------------------------------------ */
/*  Statut matériel                                                    */
/* ------------------------------------------------------------------ */
function afficherMateriel(services) {
  const s = services || {};
  const flaskOk = Boolean(s.flask);
  const mysqlOk = Boolean(s.mysql);
  const borne = s.borne || null;
  const zoneb = s.zoneb || null;
  const rfid = s.rfid || null;

  pastille("hw-flask-dot", flaskOk ? "ok" : "off");
  $("hw-flask").textContent = flaskOk ? "En ligne" : "Injoignable";
  $("hw-flask").className =
    "font-label-code text-label-code font-semibold " +
    (flaskOk ? "text-secondary" : "text-error");

  pastille("hw-mysql-dot", mysqlOk ? "ok" : "off");
  $("hw-mysql").textContent = mysqlOk ? "Connectée" : "Indisponible";
  $("hw-mysql").className =
    "font-label-code text-label-code font-semibold " +
    (mysqlOk ? "text-secondary" : "text-error");

  // Borne ESP32 de la mission 7 (heartbeat toutes les 30 s).
  if (borne && borne.en_ligne) {
    pastille("hw-borne-dot", "ok");
    $("hw-borne").textContent = "En ligne";
    $("hw-borne").className = "font-label-code text-label-code font-semibold text-secondary";
    const details = [];
    if (borne.ip) details.push(borne.ip);
    if (borne.rssi !== null && borne.rssi !== undefined) details.push(borne.rssi + " dBm");
    if (borne.age_secondes !== null && borne.age_secondes !== undefined) {
      details.push("vu il y a " + borne.age_secondes + " s");
    }
    $("hw-borne-sub").textContent = details.join(" · ") || "Heartbeat reçu";
  } else if (borne && borne.derniere_vue) {
    pastille("hw-borne-dot", "warn");
    $("hw-borne").textContent = "Hors ligne";
    $("hw-borne").className = "font-label-code text-label-code font-semibold text-amber-300";
    $("hw-borne-sub").textContent = "Dernier signe " + heure(borne.derniere_vue);
  } else {
    pastille("hw-borne-dot", "idle");
    $("hw-borne").textContent = "Aucun signal";
    $("hw-borne").className = "font-label-code text-label-code font-semibold text-on-surface-variant";
    $("hw-borne-sub").textContent = "Aucun heartbeat reçu";
  }

  // ESP32 de la Zone B : elle interroge /api/panneau toutes les 2 s.
  if (zoneb && zoneb.en_ligne) {
    pastille("hw-zoneb-dot", "ok");
    $("hw-zoneb").textContent = "En ligne";
    $("hw-zoneb").className = "font-label-code text-label-code font-semibold text-secondary";
    const details = [];
    if (zoneb.ip) details.push(zoneb.ip);
    if (zoneb.age_secondes !== null && zoneb.age_secondes !== undefined) {
      details.push("vu il y a " + zoneb.age_secondes + " s");
    }
    $("hw-zoneb-sub").textContent = details.join(" · ") || "Panneau actif";
  } else if (zoneb && zoneb.derniere_vue) {
    pastille("hw-zoneb-dot", "warn");
    $("hw-zoneb").textContent = "Hors ligne";
    $("hw-zoneb").className = "font-label-code text-label-code font-semibold text-amber-300";
    $("hw-zoneb-sub").textContent = "Dernier signe " + heure(zoneb.derniere_vue);
  } else {
    pastille("hw-zoneb-dot", "idle");
    $("hw-zoneb").textContent = "Aucun signal";
    $("hw-zoneb").className = "font-label-code text-label-code font-semibold text-on-surface-variant";
    $("hw-zoneb-sub").textContent = "Aucun appel /api/panneau";
  }

  // Serveur Flask des abonnes RFID (processus separe, port 5001).
  if (rfid && rfid.en_ligne) {
    pastille("hw-rfid-dot", "ok");
    $("hw-rfid").textContent = "En ligne";
    $("hw-rfid").className = "font-label-code text-label-code font-semibold text-secondary";
    $("hw-rfid-sub").textContent =
      rfid.abonnes !== null && rfid.abonnes !== undefined
        ? rfid.abonnes + " abonné(s) · port 5001"
        : "Port 5001";
  } else if (rfid) {
    pastille("hw-rfid-dot", "off");
    $("hw-rfid").textContent = "Hors ligne";
    $("hw-rfid").className = "font-label-code text-label-code font-semibold text-error";
    $("hw-rfid-sub").textContent = "Service 5001 injoignable";
  } else {
    pastille("hw-rfid-dot", "idle");
    $("hw-rfid").textContent = "Non vérifié";
    $("hw-rfid").className =
      "font-label-code text-label-code font-semibold text-on-surface-variant";
    $("hw-rfid-sub").textContent = "Sonde indisponible";
  }

  // Badge global : vert seulement si tous les materiels repondent.
  const etats = [flaskOk, mysqlOk];
  if (borne) etats.push(Boolean(borne.en_ligne));
  if (zoneb) etats.push(Boolean(zoneb.en_ligne));
  if (rfid) etats.push(Boolean(rfid.en_ligne));

  const badge = $("hw-global-badge");
  if (!flaskOk) {
    badge.textContent = "Hors ligne";
    badge.className =
      "rounded-full bg-error/15 px-space-xs py-0.5 font-label-sm text-label-sm uppercase text-error";
  } else if (etats.every(Boolean)) {
    badge.textContent = "En ligne";
    badge.className =
      "rounded-full bg-secondary/15 px-space-xs py-0.5 font-label-sm text-label-sm uppercase text-secondary";
  } else {
    badge.textContent = "Dégradé";
    badge.className =
      "rounded-full bg-amber-400/15 px-space-xs py-0.5 font-label-sm text-label-sm uppercase text-amber-300";
  }
}

/* ------------------------------------------------------------------ */
/*  Dernières sorties                                                  */
/* ------------------------------------------------------------------ */
function afficherSorties(tickets) {
  const liste = $("list-sorties");
  liste.replaceChildren();

  const recentes = tickets.filter((ticket) => memeJour(ticket.sortie)).slice(0, 5);

  if (recentes.length === 0) {
    const vide = document.createElement("div");
    vide.className = "py-space-md text-center font-body-sm text-body-sm text-on-surface-variant";
    vide.textContent = "Aucune sortie enregistrée aujourd'hui.";
    liste.append(vide);
    return;
  }

  recentes.forEach((ticket) => {
    const ligne = document.createElement("div");
    ligne.className = "flex items-center justify-between gap-space-sm py-space-sm";

    const gauche = document.createElement("div");
    gauche.className = "flex min-w-0 flex-col";

    const code = document.createElement("span");
    code.className = "font-label-code text-label-code font-semibold text-tertiary";
    code.textContent = "#TK-" + ticket.code;

    const detail = document.createElement("span");
    detail.className = "truncate font-label-sm text-label-sm text-outline";
    detail.textContent = heureCourte(ticket.sortie) + " · " + (ticket.plaque || "sans plaque");

    gauche.append(code, detail);

    const montant = document.createElement("span");
    montant.className = "shrink-0 font-label-code text-label-code font-semibold text-secondary";
    montant.textContent = euro(ticket.montant_cents);

    ligne.append(gauche, montant);
    liste.append(ligne);
  });
}

/* ------------------------------------------------------------------ */
/*  Console du journal serveur                                         */
/* ------------------------------------------------------------------ */
function afficherEvenements(evenements) {
  const console_ = $("console-log");
  console_.replaceChildren();

  if (!evenements.length) {
    const vide = document.createElement("div");
    vide.innerHTML = '<span class="text-outline">[…]</span> Aucun événement enregistré.';
    console_.append(vide);
    return;
  }

  evenements
    .slice()
    .reverse()
    .forEach((evenement) => {
      const ligne = document.createElement("div");
      ligne.className = "flex flex-wrap items-baseline gap-2";

      const horodatage = document.createElement("span");
      horodatage.className = "shrink-0 text-outline";
      horodatage.textContent =
        "[" + heureSecondes(evenement.cree_le) + "]";

      const type = document.createElement("span");
      type.className =
        "shrink-0 uppercase " +
        (TYPES_EVENEMENT[evenement.type] || "text-on-surface-variant");
      type.textContent = evenement.type;

      const message = document.createElement("span");
      message.className = "text-on-surface-variant";
      message.textContent = evenement.message || "";

      ligne.append(horodatage, type, message);
      console_.append(ligne);
    });

  console_.scrollTop = console_.scrollHeight;
}

/* ------------------------------------------------------------------ */
/*  Synchronisation                                                    */
/* ------------------------------------------------------------------ */
const CLASSES_SYNC = ["text-tertiary-fixed", "text-amber-300", "text-error"];

function majPastilleSync(ton) {
  const ping = $("sync-ping");
  const core = $("sync-core");
  if (!ping || !core) return;

  const couleurs = {
    ok: "bg-tertiary",
    warn: "bg-amber-400",
    off: "bg-error",
    idle: "bg-outline",
  };
  ["bg-tertiary", "bg-amber-400", "bg-error", "bg-outline"].forEach((classe) => {
    ping.classList.remove(classe);
    core.classList.remove(classe);
  });

  const couleur = couleurs[ton] || couleurs.ok;
  ping.classList.add(couleur);
  core.classList.add(couleur);
}

function majSync() {
  const noeud = $("sync-timer");
  if (!noeud) return;

  noeud.classList.remove(...CLASSES_SYNC);

  if (ETAT.horsLigne) {
    noeud.textContent = "Hors ligne";
    noeud.classList.add("text-error");
    noeud.title = "Le serveur Flask ne répond plus.";
    majPastilleSync("off");
    return;
  }

  if (!ETAT.dernierSucces) {
    noeud.textContent = "Connexion…";
    noeud.title = "Première synchronisation en cours.";
    majPastilleSync("warn");
    return;
  }

  const secondes = Math.max(
    0,
    Math.round((Date.now() - ETAT.dernierSucces) / 1000)
  );

  if (!ETAT.auto) {
    noeud.textContent = "Manuel · MAJ il y a " + secondes + " s";
    noeud.classList.add("text-tertiary-fixed");
    noeud.title = "Mode manuel : cliquez sur Rafraîchir pour mettre à jour.";
    majPastilleSync("idle");
    return;
  }

  if (secondes <= 8) {
    noeud.textContent = secondes < 2 ? "À jour" : "MAJ il y a " + secondes + " s";
    noeud.classList.add("text-tertiary-fixed");
    noeud.title = "Dernière synchronisation réussie.";
    majPastilleSync("ok");
  } else if (secondes <= 15) {
    noeud.textContent = "MAJ il y a " + secondes + " s";
    noeud.classList.add("text-amber-300");
    noeud.title = "La synchronisation ralentit.";
    majPastilleSync("warn");
  } else {
    noeud.textContent = "Données périmées · " + secondes + " s";
    noeud.classList.add("text-error");
    noeud.title = "Aucune mise à jour depuis plus de 15 s.";
    majPastilleSync("off");
  }
}

function tournerBouton(actif) {
  const icone = document.querySelector("#refresh-btn .material-symbols-outlined");
  if (!icone) return;
  icone.classList.toggle("animate-spin", actif);
}

async function chargerEtat() {
  if (ETAT.chargement) return;
  ETAT.chargement = true;
  tournerBouton(true);

  try {
    const reponse = await fetch("/api/etat", {
      headers: { Accept: "application/json" },
    });
    const donnees = await reponse.json();

    if (!reponse.ok || !donnees.ok) {
      throw new Error(donnees.motif || "HTTP " + reponse.status);
    }

    afficherKpi(donnees);
    afficherPresents(donnees.tickets_presents || []);
    afficherMatrice(donnees.capacite, donnees.occupes);

    let services = {
      flask: true,
      mysql: true,
      borne: donnees.borne,
      zoneb: null,
      rfid: null,
    };
    try {
      const sante = await fetch("/api/sante?complet=1", {
        headers: { Accept: "application/json" },
      });
      const donneesSante = await sante.json();
      if (sante.ok && donneesSante.ok && donneesSante.services) {
        services = Object.assign(services, donneesSante.services);
      }
    } catch (_erreur) {
      // Le dashboard reste utilisable avec les infos de /api/etat.
    }

    afficherMateriel(services);

    ETAT.horsLigne = false;
    ETAT.dernierSucces = Date.now();
    majSync();

    const [historique, evenements] = await Promise.all([
      fetch("/api/historique?limit=20", { headers: { Accept: "application/json" } })
        .then((r) => (r.ok ? r.json() : { tickets: [] }))
        .catch(() => ({ tickets: [] })),
      fetch("/api/evenements?limit=12", { headers: { Accept: "application/json" } })
        .then((r) => (r.ok ? r.json() : { evenements: [] }))
        .catch(() => ({ evenements: [] })),
    ]);

    if (historique && historique.ok) afficherSorties(historique.tickets || []);
    if (evenements && evenements.ok) afficherEvenements(evenements.evenements || []);
  } catch (erreur) {
    afficherMateriel({ flask: false, mysql: false, borne: null, zoneb: null, rfid: null });
    ETAT.horsLigne = true;
    ETAT.dernierSucces = null;
    majSync();
    $("sync-timer").title = erreur.message || "Serveur injoignable";
  } finally {
    ETAT.chargement = false;
    tournerBouton(false);
  }
}

/* ------------------------------------------------------------------ */
/*  Mode Auto / Manuel                                                 */
/* ------------------------------------------------------------------ */
function appliquerMode() {
  const auto = $("mode-auto");
  const manuel = $("mode-manual");

  const actif =
    "rounded-md bg-primary px-space-md py-space-xs font-body-sm text-body-sm font-semibold text-on-primary transition-all";
  const inactif =
    "rounded-md px-space-md py-space-xs font-body-sm text-body-sm text-on-surface-variant transition-all hover:text-on-surface";

  auto.className = ETAT.auto ? actif : inactif;
  manuel.className = ETAT.auto ? inactif : actif;
}

function planifier() {
  if (ETAT.minuteur) {
    clearInterval(ETAT.minuteur);
    ETAT.minuteur = null;
  }
  if (ETAT.auto) {
    ETAT.minuteur = setInterval(chargerEtat, REFRESH_MS);
  }
}

/* ------------------------------------------------------------------ */
/*  Initialisation                                                     */
/* ------------------------------------------------------------------ */
document.addEventListener("DOMContentLoaded", () => {
  appliquerMode();

  $("refresh-btn").addEventListener("click", chargerEtat);

  $("mode-auto").addEventListener("click", () => {
    ETAT.auto = true;
    appliquerMode();
    planifier();
    chargerEtat();
  });

  $("mode-manual").addEventListener("click", () => {
    ETAT.auto = false;
    appliquerMode();
    planifier();
  });

  const btnReinit = $("btn-reinitialiser");
  if (btnReinit) {
    btnReinit.addEventListener("click", async () => {
      const ok = confirm("Voulez-vous vraiment vider le parking ?\nTous les véhicules sortiront et toutes les 20 places redeviendront libres.");
      if (!ok) return;
      btnReinit.disabled = true;
      try {
        const rep = await fetch("/api/parking/reinitialiser", { method: "POST" });
        const data = await rep.json();
        if (data && data.ok) {
          chargerEtat();
        } else {
          alert("Erreur lors de la réinitialisation : " + (data ? data.message : "Inconnue"));
        }
      } catch (err) {
        alert("Erreur réseau : " + err.message);
      } finally {
        btnReinit.disabled = false;
      }
    });
  }

  setInterval(majSync, 1000);

  chargerEtat();
  planifier();
});
