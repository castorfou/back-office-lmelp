<template>
  <!-- Résumé de l'émission et validation de ses Passages (🟢), dans les deux pages -->
  <div class="validation">
    <span class="resume">{{ nbPassages }} Passages · {{ nbSansPassage }} livre(s) sans Passage</span>
    <button data-test="valider" :class="['btn', 'btn-sm', valide ? 'btn-secondary' : 'btn-primary']" @click="basculerValidation">
      {{ valide ? '🟢 Passages validés (annuler)' : '✅ Valider les Passages' }}</button>
  </div>
</template>

<script>
import * as s from '../../services/correctionPassages.js';

export default {
  name: 'BoutonValidation',
  computed: {
    valide: () => !!s.etat.ep?.valide,
    nbPassages: () => s.visibles().length,
    nbSansPassage: () => s.etat.ep?.livresSansPassage.length || 0,
  },
  methods: { basculerValidation: s.basculerValidation },
};
</script>

<style scoped>
.validation { display: flex; align-items: center; gap: .6rem; }
.resume { color: #666; font-size: .85rem; }
.btn-secondary { background: #6c757d; color: white; }
.btn-secondary:hover:not(:disabled) { background: #545b62; }
.btn-sm { padding: .3rem .6rem; font-size: .8rem; font-weight: 500; }
</style>
