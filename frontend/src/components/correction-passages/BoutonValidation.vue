<template>
  <!-- Résumé de l'émission et validation de ses Passages (🟢), dans les deux pages -->
  <div class="validation">
    <span class="resume">{{ bilan.total }} Passages · {{ nbSansPassage }} livre(s) sans Passage</span>
    <button data-test="valider" :class="['btn', 'btn-sm', valide ? 'btn-secondary' : 'btn-primary', { rebond }]"
      :disabled="!valide && !bilan.validable" :title="titre" @click="basculerValidation"
      @animationend="rebond = false">
      {{ libelle }}</button>
  </div>
</template>

<script>
import * as s from '../../services/correctionPassages.js';

export default {
  name: 'BoutonValidation',
  data: () => ({ rebond: false }),
  computed: {
    valide: () => !!s.etat.ep?.valide,
    bilan: () => s.bilanFigeage(),
    nbSansPassage: () => s.etat.ep?.livresSansPassage.length || 0,
    situation() {
      return { id: s.etat.ep?.id, validable: this.bilan.validable, valide: this.valide };
    },
    libelle() {
      if (this.valide) return '🟢 Passages validés (annuler)';
      if (this.bilan.validable) return '✅ Valider les Passages';
      const { figes, total, sansLivre } = this.bilan;
      return figes < total
        ? `✅ Valider les Passages (${figes} / ${total} figés)`
        : `✅ Valider les Passages (${sansLivre.length} livre(s) à valider)`;
    },
    titre() {
      if (this.valide) return 'Retirer la validation : les Passages redeviennent à vérifier';
      const { figes, total, sansLivre } = this.bilan;
      const raisons = [];
      if (figes < total) raisons.push(`${figes} Passage(s) figé(s) sur ${total} : figer les ${total - figes} autre(s)`);
      if (sansLivre.length) raisons.push(`livre non traité avec Babelio : ${sansLivre.map((p) => p.titre).join(' ; ')}`);
      return raisons.length ? raisons.join(' — ') : 'Valider les Passages de l\'émission';
    },
  },
  watch: {
    // le bouton rebondit quand l'émission ouverte devient validable, pas quand on en ouvre
    // une déjà prête ni quand on annule sa validation
    situation(apres, avant) {
      if (apres.id !== avant.id || !apres.validable) this.rebond = false;
      else if (!avant.validable && !avant.valide && !apres.valide) this.rebond = true;
    },
  },
  methods: { basculerValidation: s.basculerValidation },
};
</script>

<style scoped>
.validation { display: flex; align-items: center; gap: .6rem; }
.resume { color: #666; font-size: .85rem; }
.btn-secondary { background: #6c757d; color: white; }
.btn-secondary:hover:not(:disabled) { background: #545b62; }
.btn:disabled { opacity: .55; cursor: not-allowed; }
.btn-sm { padding: .3rem .6rem; font-size: .8rem; font-weight: 500; }

/* joué même avec « réduire les animations » : bref, une seule fois, et c'est le signal attendu */
.rebond { animation: rebond 1.1s ease; }
@keyframes rebond {
  0% { transform: scale(1); }
  15% { transform: scale(1.35); }
  30% { transform: scale(.92); }
  45% { transform: scale(1.2); }
  60% { transform: scale(.97); }
  75% { transform: scale(1.07); }
  100% { transform: scale(1); }
}
</style>
