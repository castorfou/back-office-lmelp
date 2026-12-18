<template>
  <!-- Rond devant le titre d'un livre : lit son Passage dans le lecteur du bas -->
  <template v-if="vide" />
  <button
    v-else-if="lePassage"
    type="button"
    class="passage-rond"
    :class="{ actif: enLecture, verifie: estVerifie }"
    :aria-label="enLecture ? 'Pause' : 'Écouter le Passage'"
    :title="titre"
    @click.stop.prevent="basculer(lePassage, laListe)"
  >
    <svg v-if="enLecture" viewBox="0 0 10 10" width="9" height="9" aria-hidden="true">
      <rect x="1.5" y="1" width="2.5" height="8" fill="currentColor" />
      <rect x="6" y="1" width="2.5" height="8" fill="currentColor" />
    </svg>
    <svg v-else viewBox="0 0 10 10" width="9" height="9" aria-hidden="true">
      <path d="M2.5 1 L9 5 L2.5 9 Z" fill="currentColor" />
    </svg>
  </button>
  <span v-else class="passage-rond passage-absent" :title="motif" aria-hidden="true">○</span>
</template>

<script>
import {
  lecteur, basculer, enCours, formaterDuree, dureeSecondes,
} from '../services/lecteurPassages.js';

const MOTIFS = {
  pas_de_segments: "Pas encore de Passage : l'émission n'a pas de transcription horodatée",
  supprime: 'Pas de Passage : il a été retiré à la correction',
  non_repere: "Pas de Passage : l'auto-repérage n'a pas trouvé ce livre dans l'émission",
};

export default {
  name: 'PassageBouton',
  props: {
    /** Le Passage du livre, ou null s'il n'en a pas. */
    passage: { type: Object, default: null },
    /** Les Passages du contexte, dans l'ordre : le suivant est proposé à la fin. */
    liste: { type: Array, default: () => [] },
    /**
     * Tous les Passages d'un livre hors contexte d'émission (Palmarès, OnKindle,
     * Mes recommandations, Auteur) : le premier est lu, les autres le suivent.
     * Une liste vide n'affiche rien.
     */
    passagesLivre: { type: Array, default: null },
    /** Pourquoi il n'y a pas de Passage : pas_de_segments, supprime, non_repere. */
    raison: { type: String, default: 'non_repere' },
  },
  computed: {
    vide() {
      return Array.isArray(this.passagesLivre) && this.passagesLivre.length === 0;
    },
    lePassage() {
      return this.passagesLivre ? this.passagesLivre[0] : this.passage;
    },
    laListe() {
      return this.passagesLivre || this.liste;
    },
    /** Doré quand tous les Passages du livre sont vérifiés. */
    estVerifie() {
      return this.passagesLivre
        ? this.passagesLivre.every((p) => p.verifie)
        : Boolean(this.passage.verifie);
    },
    enLecture() {
      return enCours(this.lePassage) && lecteur.statut === 'lecture';
    },
    duree() {
      return formaterDuree(dureeSecondes(this.lePassage));
    },
    titre() {
      const nombre = this.passagesLivre ? this.passagesLivre.length : 1;
      const ecouter = `Écouter les critiques en parler (${this.duree})`;
      const plusieurs = nombre > 1 ? ` — ${nombre} Passages à la suite` : '';
      return this.estVerifie ? `${ecouter}${plusieurs} — Passage vérifié` : ecouter + plusieurs;
    },
    motif() {
      return MOTIFS[this.raison] || MOTIFS.non_repere;
    },
  },
  methods: { basculer },
};
</script>

<style scoped>
.passage-rond {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1.6rem;
  height: 1.6rem;
  margin-right: 0.35rem;
  padding: 0;
  flex: none;
  vertical-align: middle;
  border: 1.5px solid #0d6efd;
  border-radius: 50%;
  background: #fff;
  color: #0d6efd;
  cursor: pointer;
}
.passage-rond:hover,
.passage-rond.actif {
  background: #0d6efd;
  color: #fff;
}
/* Passage vérifié (figé, ou émission validée) : rond doré */
.passage-rond.verifie {
  background: #ffd700;
}
.passage-rond.verifie:hover,
.passage-rond.verifie.actif {
  background: #0d6efd;
  color: #ffd700;
}
.passage-absent {
  border-color: #ccc;
  color: #bbb;
  font-size: 0.8rem;
  cursor: help;
}
</style>
