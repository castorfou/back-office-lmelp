<template>
  <!-- La raison d'une correction refusée, sous les boutons de lecture (Issue #490) -->
  <div v-if="etat.refus" class="bandeau-refus" role="alert">⚠️ Correction non enregistrée : {{ etat.refus }}</div>
</template>

<script>
import { etat } from '../../services/correctionPassages.js';

export default {
  name: 'BandeauRefus',
  computed: { etat: () => etat },
};
</script>

<style scoped>
.bandeau-refus { flex: none; margin-bottom: .6rem; padding: .5rem .8rem; border: 1px solid #f5c6cb;
  border-radius: 4px; background: #f8d7da; color: #721c24; font-weight: 600; }
</style>
