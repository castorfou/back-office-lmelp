/**
 * Passages des livres d'une page hors contexte d'émission (Palmarès, OnKindle,
 * Mes recommandations, Auteur) : un appel groupé, pas un par ligne.
 *
 * La page appelle `chargerPassagesLivres(ids)` une fois ses livres connus (à
 * chaque page de résultats pour un affichage progressif), puis affiche
 * `<PassageBouton :passages-livre="passagesDe(id)" />` : un livre sans Passage,
 * ou dont le chargement a échoué, n'a pas de bouton.
 */
import axios from 'axios';

// Limite du serveur (POST /api/livres/passages-resume)
const TAILLE_LOT = 1000;

export const passagesLivresMixin = {
  data() {
    return {
      // { livre_id: [Passage, ...] }
      passagesParLivre: {},
    };
  },

  methods: {
    async chargerPassagesLivres(ids) {
      const uniques = [...new Set((ids || []).filter(Boolean))];
      for (let i = 0; i < uniques.length; i += TAILLE_LOT) {
        try {
          const response = await axios.post('/api/livres/passages-resume', {
            livre_ids: uniques.slice(i, i + TAILLE_LOT),
          });
          this.passagesParLivre = { ...this.passagesParLivre, ...response.data };
        } catch (err) {
          // Dégradation silencieuse : la page reste utilisable sans le bouton
          console.error('Erreur lors du chargement des Passages:', err);
        }
      }
    },

    passagesDe(livreId) {
      return (livreId && this.passagesParLivre[livreId]) || [];
    },
  },
};
