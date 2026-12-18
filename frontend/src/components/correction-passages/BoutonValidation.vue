<template>
  <!-- Résumé de l'émission, auto-repérage rejoué et validation des Passages (🟢), dans les deux pages -->
  <div class="validation">
    <span class="resume">{{ resume }}</span>
    <button data-test="rejouer" class="btn btn-sm reprise"
      title="Recalculer les Passages supprimés et les livres remis à placer ; les Passages corrigés et figés sont conservés"
      @click="rejouer">🔄 Rejouer l'auto-repérage</button>
    <button data-test="valider" :class="['btn', 'btn-sm', valide ? 'btn-secondary' : 'btn-primary', { rebond }]"
      :disabled="!valide && !bilan.validable" :title="titre" @click="basculerValidation"
      @animationend="rebond = false">
      {{ libelle }}</button>
  </div>
</template>

<script>
import * as s from '../../services/correctionPassages.js';

const accorder = (n, mot) => `${n} ${mot}${n > 1 ? 's' : ''}`;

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
    resume() {
      const n = this.nbSansPassage;
      const passages = accorder(this.bilan.total, 'Passage');
      return n ? `${passages} · ${accorder(n, 'livre')} sans Passage` : passages;
    },
    libelle() {
      if (this.valide) return '🟢 Passages validés (annuler)';
      if (this.bilan.validable) return '✅ Valider les Passages';
      const { figes, total, sansLivre } = this.bilan;
      return figes < total
        ? `✅ Valider les Passages (${figes} / ${total} figés)`
        : `✅ Valider les Passages (${accorder(sansLivre.length, 'livre')} à valider)`;
    },
    titre() {
      if (this.valide) return 'Retirer la validation : les Passages redeviennent à vérifier';
      const { figes, total, sansLivre } = this.bilan;
      const raisons = [];
      if (figes < total) {
        const reste = total - figes;
        raisons.push(`${figes} Passage${figes > 1 ? 's figés' : ' figé'} sur ${total} : figer ${reste > 1 ? `les ${reste} autres` : "l'autre"}`);
      }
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
  methods: { basculerValidation: s.basculerValidation, rejouer: s.rejouer },
};
</script>

<style scoped>
.validation { display: flex; align-items: center; gap: .6rem; margin-left: auto; } /* à droite, même passé à la ligne */
.resume { color: #666; font-size: .85rem; }
.btn-secondary { background: #6c757d; color: white; }
.btn-secondary:hover:not(:disabled) { background: #545b62; }
.btn:disabled { opacity: .55; cursor: not-allowed; }
.btn-sm { padding: .3rem .6rem; font-size: .8rem; font-weight: 500; }
.reprise { background: #fff; color: #555; border: 1px solid #ced4da; }
.reprise:hover { background: #e9ecef; }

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
