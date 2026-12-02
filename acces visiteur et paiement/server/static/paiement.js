/* Borne de caisse — clavier tactile, consultation et encaissement d'un ticket. */

const $ = (id) => document.getElementById(id);

const etat = {
  pin: "",
  ticket: null,
  paiementEnCours: false,
  rechercheEnCours: false,
  dernierGeste: Date.now(),
  dernierMontantCents: 0,
};

/* Retour à l'écran d'accueil après inactivité (mode borne). */
const INACTIVITE_MS = 30000;
/* Le reçu reste affiché plus longtemps : le visiteur peut le lire. */
const INACTIVITE_MODALE_MS = 60000;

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

function heureSeule(date) {
  return date.toLocaleTimeString("fr-FR", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

/* ------------------------------------------------------------------ */
/*  Messages                                                           */
/* ------------------------------------------------------------------ */
const MESSAGES = {
  CODE_INVALIDE: "Saisissez les 4 chiffres imprimés sur le ticket.",
  TICKET_INTROUVABLE: "Aucun ticket ne correspond à ce code. Vérifiez les chiffres affichés par la borne d'entrée.",
  DEJA_SORTI: "Ce ticket a déjà servi : le véhicule est sorti du parking.",
  DEJA_PAYE: "Ce ticket est déjà réglé. Présentez-vous directement à la borne de sortie.",
  BASE_INDISPONIBLE: "La base MySQL est indisponible. Prévenez le gérant.",
  RESEAU: "Serveur injoignable. Vérifiez que Flask est démarré, puis réessayez.",
};

function messageMotif(motif) {
  return MESSAGES[motif] || "Opération impossible (" + motif + ").";
}

function afficherErreur(texte) {
  const noeud = $("pin-error");
  if (!noeud) return;
  if (!texte) {
    noeud.textContent = "";
    noeud.classList.add("hidden");
    return;
  }
  noeud.textContent = texte;
  noeud.classList.remove("hidden");
}

function majLegende(texte) {
  const noeud = $("pin-caption");
  if (noeud) noeud.textContent = texte;
}

/* ------------------------------------------------------------------ */
/*  Afficheur 4 chiffres                                                */
/* ------------------------------------------------------------------ */
function majPin() {
  for (let i = 0; i < 4; i += 1) {
    const boite = $("digit-box-" + i);
    const valeur = $("digit-val-" + i);
    const chiffre = etat.pin[i] || "";

    valeur.textContent = chiffre;
    boite.classList.toggle("opacity-40", !chiffre);
    boite.classList.toggle("pin-digit-filled", Boolean(chiffre));
    boite.classList.toggle(
      "pin-digit-active",
      !chiffre && i === etat.pin.length && etat.pin.length < 4
    );
  }

  $("pin-status-label").textContent = "Saisie active (" + etat.pin.length + "/4)";
}

/* ------------------------------------------------------------------ */
/*  Justificatif                                                       */
/* ------------------------------------------------------------------ */
const BADGES = {
  en_cours: ["À RÉGLER", "bg-amber-400/15 text-amber-300"],
  paye: ["PAYÉ", "bg-secondary/15 text-secondary"],
  sorti: ["SORTI", "bg-surface-container-highest text-on-surface-variant"],
};

const ETATS = {
  en_cours: ["À RÉGLER", "text-amber-300"],
  paye: ["PAYÉ", "text-secondary"],
  sorti: ["SORTI", "text-on-surface-variant"],
};

function viderRecuImprimable() {
  [
    "print-ticket",
    "print-plate",
    "print-entry",
    "print-pay",
    "print-duration",
    "print-extra",
    "print-tva",
    "print-total",
    "print-grace",
    "print-date",
  ].forEach((id) => {
    const noeud = $(id);
    if (noeud) noeud.textContent = "—";
  });
}

function reinitialiserTicket() {
  etat.ticket = null;

  $("receipt-ticket-id").textContent = "#TK-—-";
  $("receipt-state").textContent = "—";
  $("receipt-state").className =
    "font-label-code text-label-code font-bold text-secondary";
  $("receipt-plate").textContent = "—";
  $("receipt-entry-time").textContent = "—";
  $("receipt-pay-time").textContent = "—";
  $("receipt-duration").textContent = "—";
  $("receipt-base-fee").textContent = "0,00 €";
  $("receipt-extra-fee").textContent = "—";
  $("receipt-tva").textContent = "—";
  $("receipt-total").textContent = "—";

  const badge = $("receipt-status-badge");
  badge.textContent = "EN ATTENTE";
  badge.className =
    "rounded-lg bg-surface-container-high px-space-sm py-space-xs font-label-code text-label-code text-on-surface-variant";

  const bouton = $("pay-button");
  bouton.disabled = true;
  $("pay-button-label").textContent = "SAISISSEZ UN TICKET";

  const notice = $("receipt-notice-text");
  if (notice) {
    notice.textContent =
      "Paiement simulé : aucun débit réel. La place est libérée dès le paiement avec un délai pour franchir la sortie.";
  }

  viderRecuImprimable();
}

function afficherTicket(ticket) {
  etat.ticket = ticket;
  afficherErreur("");

  const statut = ticket.statut || "en_cours";
  const delaiDepasse = Boolean(ticket.delai_depasse);
  const montantTotal = Number(ticket.montant_cents) || 0;
  const montantAPayer =
    ticket.montant_a_payer_cents !== undefined
      ? Number(ticket.montant_a_payer_cents)
      : montantTotal;
  const montantAffiche = delaiDepasse ? montantAPayer : statut === "en_cours" ? montantAPayer : montantTotal;
  const tva = Math.round((montantAffiche * 20) / 120);

  const badge = $("receipt-status-badge");
  let [badgeTexte, badgeClasse] = BADGES[statut] || [statut, "bg-surface-container-high text-on-surface-variant"];
  let [etatTexte, etatClasse] = ETATS[statut] || [statut, "text-on-surface-variant"];

  if (statut === "paye" && delaiDepasse) {
    badgeTexte = "DÉLAI DÉPASSÉ";
    badgeClasse = "bg-error/15 text-error";
    etatTexte = "SUPPLÉMENT DÛ";
    etatClasse = "text-error";
  } else if (statut === "paye") {
    const restS = Number(ticket.grace_restante_secondes || 0);
    badgeTexte = "PAYÉ · " + restS + "s";
  }

  badge.textContent = badgeTexte;
  badge.className =
    "rounded-lg px-space-sm py-space-xs font-label-code text-label-code " + badgeClasse;

  $("receipt-ticket-id").textContent = "#TK-" + ticket.code;
  $("receipt-state").textContent = etatTexte;
  $("receipt-state").className =
    "font-label-code text-label-code font-bold " + etatClasse;

  $("receipt-plate").textContent = ticket.plaque || "—";
  $("receipt-entry-time").textContent = heure(ticket.entree);
  $("receipt-pay-time").textContent = ticket.paye_le ? heure(ticket.paye_le) : "—";
  $("receipt-duration").textContent = duree(ticket.duree_minutes);

  $("receipt-base-fee").textContent = "0,00 €";
  $("receipt-extra-fee").textContent = montantAffiche > 0 ? euro(montantAffiche) : "0,00 €";
  $("receipt-tva").textContent = montantAffiche > 0 ? euro(tva) : "—";
  $("receipt-total").textContent = euro(montantAffiche);

  const bouton = $("pay-button");
  const libelle = $("pay-button-label");
  const notice = $("receipt-notice-text");

  if (statut === "en_cours") {
    bouton.disabled = false;
    libelle.textContent =
      montantAPayer === 0 ? "VALIDER LE TICKET (GRATUIT)" : "PAYER " + euro(montantAPayer);
    if (notice) {
      notice.textContent =
        "La place est libérée dès le paiement. Vous aurez " +
        (ticket.delai_grace_minutes || 15) +
        " min simulées pour passer la barrière.";
    }
  } else if (statut === "paye" && delaiDepasse) {
    bouton.disabled = false;
    libelle.textContent = "PAYER SUPPLÉMENT " + euro(montantAPayer);
    if (notice) {
      notice.textContent =
        "Délai de sortie dépassé (déjà réglé : " +
        euro(montantTotal) +
        "). Réglez ce supplément pour débloquer la barrière.";
    }
  } else if (statut === "paye") {
    bouton.disabled = true;
    libelle.textContent = "TICKET PAYÉ — PASSEZ LA BARRIÈRE";
    if (notice) {
      notice.textContent =
        "Place libérée ! Présentez ce code à la borne de sortie avant " +
        (ticket.grace_restante_secondes || 0) +
        " s.";
    }
  } else {
    bouton.disabled = true;
    libelle.textContent = "TICKET CLÔTURÉ";
  }
}

/* ------------------------------------------------------------------ */
/*  Appels serveur                                                     */
/* ------------------------------------------------------------------ */
async function rechercher(code) {
  if (etat.rechercheEnCours) return;
  etat.rechercheEnCours = true;
  majLegende("Recherche du ticket…");

  try {
    const reponse = await fetch("/api/ticket/" + encodeURIComponent(code), {
      headers: { Accept: "application/json" },
    });
    const donnees = await reponse.json();

    if (donnees.ok) {
      afficherTicket(donnees.ticket);
      majLegende("Ticket trouvé — vérifiez le montant puis validez");
      return;
    }

    if (donnees.motif === "DEJA_SORTI" && donnees.ticket) {
      afficherTicket(donnees.ticket);
      afficherErreur(messageMotif("DEJA_SORTI"));
      majLegende("Ticket clôturé");
      return;
    }

    reinitialiserTicket();
    afficherErreur(messageMotif(donnees.motif || "REFUS"));
    majLegende("Saisissez votre code ticket");
  } catch (_erreur) {
    reinitialiserTicket();
    afficherErreur(messageMotif("RESEAU"));
    majLegende("Serveur injoignable");
  } finally {
    etat.rechercheEnCours = false;
  }
}

async function payer() {
  if (etat.paiementEnCours || !etat.ticket) return;
  if (etat.ticket.statut !== "en_cours" && !etat.ticket.delai_depasse) return;

  etat.paiementEnCours = true;
  afficherErreur("");

  const bouton = $("pay-button");
  const libelle = $("pay-button-label");
  bouton.disabled = true;
  libelle.textContent = "ENCAISSEMENT…";

  try {
    const reponse = await fetch("/api/paiement", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ code: etat.ticket.code }),
    });
    const donnees = await reponse.json();

    if (donnees.ok) {
      afficherTicket(donnees.ticket);
      ouvrirModal(donnees);
      majLegende("Paiement enregistré — ticket débloqué");
    } else {
      if (donnees.ticket) afficherTicket(donnees.ticket);
      afficherErreur(messageMotif(donnees.motif || "REFUS"));
      bouton.disabled = false;
    }
  } catch (_erreur) {
    afficherErreur(messageMotif("RESEAU"));
    bouton.disabled = false;
  } finally {
    etat.paiementEnCours = false;
    if (etat.ticket) afficherTicket(etat.ticket);
  }
}

/* ------------------------------------------------------------------ */
/*  Modale de confirmation                                             */
/* ------------------------------------------------------------------ */
let focusAvantModale = null;

function remplirRecuImprimable(donnees) {
  const ticket = (donnees && donnees.ticket) || etat.ticket || {};
  const montant = Number(
    (donnees && donnees.montant_cents) ||
      etat.dernierMontantCents ||
      (ticket.montant_a_payer_cents !== undefined
        ? ticket.montant_a_payer_cents
        : ticket.montant_cents) ||
      0
  );
  const graceMin = Number(
    (donnees && donnees.delai_grace_minutes) || ticket.delai_grace_minutes || 15
  );
  const graceSec = Number(ticket.grace_restante_secondes || 0);
  const tva = Math.round((montant * 20) / 120);

  $("print-ticket").textContent = "#TK-" + (ticket.code || "—-");
  $("print-plate").textContent = ticket.plaque || "—";
  $("print-entry").textContent = heure(ticket.entree);
  $("print-pay").textContent = ticket.paye_le
    ? heure(ticket.paye_le)
    : heure(new Date().toISOString());
  $("print-duration").textContent = duree(ticket.duree_minutes);
  $("print-extra").textContent = euro(montant);
  $("print-tva").textContent = montant > 0 ? euro(tva) : "—";
  $("print-total").textContent = euro(montant);
  $("print-grace").textContent =
    graceSec > 0 ? Math.max(1, Math.ceil(graceSec / 60)) + " min" : graceMin + " min";
  $("print-date").textContent = new Date().toLocaleString("fr-FR");
}

function ouvrirModal(donnees) {
  const ticket = donnees.ticket || etat.ticket || {};
  const montant = Number(donnees.montant_cents) || 0;
  const graceMin = Number(donnees.delai_grace_minutes || ticket.delai_grace_minutes || 15);
  const graceSec = Number(ticket.grace_restante_secondes || graceMin);

  etat.dernierMontantCents = montant;

  $("modal-ticket-id").textContent = "#TK-" + (ticket.code || "—-");
  $("modal-amount").textContent = euro(montant);
  if ($("modal-grace")) {
    $("modal-grace").textContent = "AUTORISÉE (" + graceSec + " s max)";
  }
  $("modal-message").textContent =
    "Place libérée sur le dashboard ! Vous avez " +
    graceSec +
    " s réelles (" +
    graceMin +
    " min simulées) pour saisir votre code à la barrière de sortie.";

  remplirRecuImprimable(donnees);

  const modale = $("payment-modal");
  focusAvantModale = document.activeElement;
  modale.classList.remove("hidden");
  modale.classList.add("flex");
  modale.setAttribute("aria-hidden", "false");

  const terminer = $("modal-terminer");
  if (terminer) terminer.focus();
}

function closeModal() {
  const modale = $("payment-modal");
  modale.classList.add("hidden");
  modale.classList.remove("flex");
  modale.setAttribute("aria-hidden", "true");

  if (focusAvantModale && typeof focusAvantModale.focus === "function") {
    focusAvantModale.focus();
  }
  focusAvantModale = null;
}

function piegerFocus(evenement) {
  if (evenement.key !== "Tab") return;
  const modale = $("payment-modal");
  if (!modale || modale.classList.contains("hidden")) return;

  const focusables = modale.querySelectorAll(
    'button:not([disabled]), [href], input, select, textarea, [tabindex]:not([tabindex="-1"])'
  );
  if (!focusables.length) return;

  const premier = focusables[0];
  const dernier = focusables[focusables.length - 1];

  if (evenement.shiftKey && document.activeElement === premier) {
    evenement.preventDefault();
    dernier.focus();
  } else if (!evenement.shiftKey && document.activeElement === dernier) {
    evenement.preventDefault();
    premier.focus();
  }
}

function imprimerRecu() {
  remplirRecuImprimable();
  document.body.classList.add("impression-recu");
  window.print();
}

function nouveauTicket() {
  closeModal();
  etat.pin = "";
  etat.dernierMontantCents = 0;
  reinitialiserTicket();
  afficherErreur("");
  majPin();
  majLegende("Saisissez votre code ticket");
}

function verifierInactivite() {
  if (etat.paiementEnCours || etat.rechercheEnCours) return;

  const modaleOuverte = !$("payment-modal").classList.contains("hidden");
  const seuil = modaleOuverte ? INACTIVITE_MODALE_MS : INACTIVITE_MS;
  if (Date.now() - etat.dernierGeste < seuil) return;

  if (modaleOuverte || etat.pin || etat.ticket) {
    nouveauTicket();
    majLegende("Session réinitialisée après inactivité");
  }

  etat.dernierGeste = Date.now();
}

/* ------------------------------------------------------------------ */
/*  Clavier tactile & clavier physique                                 */
/* ------------------------------------------------------------------ */
function appendPin(chiffre) {
  if (etat.paiementEnCours) return;
  if (!/^\d$/.test(chiffre)) return;

  afficherErreur("");

  if (etat.pin.length >= 4) {
    return;
  }

  etat.pin += chiffre;

  if (etat.ticket) {
    reinitialiserTicket();
    majLegende("Saisie en cours…");
  }

  majPin();

  if (etat.pin.length === 4) {
    rechercher(etat.pin);
  } else {
    majLegende("Encore " + (4 - etat.pin.length) + " chiffre(s)");
  }
}

function backspacePin() {
  if (etat.paiementEnCours) return;
  if (!etat.pin) return;

  etat.pin = etat.pin.slice(0, -1);
  afficherErreur("");
  reinitialiserTicket();
  majPin();
  majLegende("Saisissez votre code ticket");
}

function validateCurrentTicket() {
  if (etat.pin.length !== 4) {
    afficherErreur("Il manque des chiffres : le code comporte 4 chiffres.");
    majLegende("Code incomplet");
    return;
  }
  rechercher(etat.pin);
}

function callIntercom() {
  afficherErreur("");
  majLegende("Aucun interphone n'est raccordé à cette maquette : adressez-vous à l'accueil.");
}

/* ------------------------------------------------------------------ */
/*  Horloge                                                            */
/* ------------------------------------------------------------------ */
function majHorloge() {
  const noeud = $("clock");
  if (noeud) noeud.textContent = heureSeule(new Date());
}

/* ------------------------------------------------------------------ */
/*  Initialisation                                                     */
/* ------------------------------------------------------------------ */
document.addEventListener("DOMContentLoaded", () => {
  majHorloge();
  setInterval(majHorloge, 1000);

  reinitialiserTicket();
  majPin();

  $("pay-button").addEventListener("click", payer);

  // Clavier tactile : délégation, sans onclick inline.
  document.querySelectorAll("[data-digit]").forEach((bouton) => {
    bouton.addEventListener("click", () => appendPin(bouton.dataset.digit));
  });

  document.querySelectorAll("[data-action]").forEach((bouton) => {
    bouton.addEventListener("click", () => {
      const action = bouton.dataset.action;
      if (action === "backspace") backspacePin();
      else if (action === "valider") validateCurrentTicket();
      else if (action === "interphone") callIntercom();
      else if (action === "imprimer") imprimerRecu();
      else if (action === "fermer") closeModal();
    });
  });

  $("payment-modal").addEventListener("click", (evenement) => {
    if (evenement.target === $("payment-modal")) closeModal();
  });

  // Toute interaction repousse le retour automatique à l'accueil.
  ["pointerdown", "keydown", "touchstart"].forEach((type) => {
    document.addEventListener(
      type,
      () => {
        etat.dernierGeste = Date.now();
      },
      { passive: true }
    );
  });
  setInterval(verifierInactivite, 1000);

  window.addEventListener("afterprint", () => {
    document.body.classList.remove("impression-recu");
  });

  document.addEventListener("keydown", (evenement) => {
    if (evenement.key === "Tab") {
      piegerFocus(evenement);
      return;
    }

    // La modale de confirmation capte le clavier : pas de saisie derrière.
    if (!$("payment-modal").classList.contains("hidden")) {
      if (evenement.key === "Escape") closeModal();
      return;
    }

    if (evenement.key >= "0" && evenement.key <= "9") {
      appendPin(evenement.key);
      return;
    }
    if (evenement.key === "Backspace") {
      evenement.preventDefault();
      backspacePin();
      return;
    }
    if (evenement.key === "Enter") {
      // Laisser les boutons focalisés gérer leur propre activation.
      if (evenement.target && evenement.target.tagName === "BUTTON") return;
      validateCurrentTicket();
      return;
    }
    if (evenement.key === "Escape") closeModal();
  });

  // Lien direct depuis le tableau de bord : /paiement?code=4589
  const codeUrl = (new URLSearchParams(window.location.search).get("code") || "").trim();
  if (/^\d{4}$/.test(codeUrl)) {
    etat.pin = codeUrl;
    majPin();
    rechercher(codeUrl);
  }
});
