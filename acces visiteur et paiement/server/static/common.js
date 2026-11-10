/* Statut global : serveur Flask + base MySQL (présent sur toutes les pages). */

(() => {
  const INTERVALLE_MS = 10000;

  function afficher(ok, texte, detail) {
    const conteneur = document.getElementById("global-status");
    const libelle = document.getElementById("global-status-label");
    const pastille = document.getElementById("global-status-dot");
    if (!conteneur || !libelle || !pastille) return;

    libelle.textContent = texte;
    conteneur.title = detail || texte;
    pastille.className =
      "h-2 w-2 rounded-full " +
      (ok
        ? "bg-secondary shadow-[0_0_8px_rgba(78,222,163,0.9)]"
        : "bg-error shadow-[0_0_8px_rgba(255,180,171,0.9)]");
  }

  async function verifier() {
    try {
      const reponse = await fetch("/api/sante", {
        headers: { Accept: "application/json" },
      });
      const donnees = await reponse.json().catch(() => ({}));

      if (reponse.ok && donnees.ok) {
        afficher(
          true,
          "Flask + MySQL OK",
          "Serveur connecté · base « " + (donnees.base || "connectee") + " »"
        );
        return;
      }

      const texte =
        donnees.motif === "BASE_INDISPONIBLE" || donnees.base === "indisponible"
          ? "MySQL indisponible"
          : "Serveur en erreur";
      afficher(false, texte, donnees.detail || texte);
    } catch (_erreur) {
      afficher(false, "Serveur injoignable", "Aucune réponse de Flask sur /api/sante");
    }
  }

  verifier();
  setInterval(verifier, INTERVALLE_MS);
})();
