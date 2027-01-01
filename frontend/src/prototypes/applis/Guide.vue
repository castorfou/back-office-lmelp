<template>
  <!-- PROTOTYPE jetable (#553) -->
  <div class="guide">
    <p class="ligne">
      <a v-if="outil.fichier" class="bouton" :href="outil.fichier">{{ outil.bouton }}</a>
      <button v-else class="bouton" @click="simule = true">{{ outil.bouton }}</button>
      <span class="version">version {{ outil.version }} · {{ outil.ou }}</span>
    </p>
    <p v-if="simule" class="simule">PROTOTYPE : le plugin n'existe pas encore, rien n'est téléchargé.</p>
    <ol><li v-for="e in outil.etapes" :key="e">{{ e }}</li></ol>
    <p v-if="outil.adresse">Adresse à saisir : <code>{{ outil.adresse }}</code> <button class="petit" @click="copier">{{ copie ? 'Copié ✓' : 'Copier' }}</button></p>
    <p v-if="outil.suite" class="suite">{{ outil.suite }}</p>
    <div v-if="outil.id === 'mobile'" class="embarque"><ConfigurationMobile /></div>
  </div>
</template>
<script>
import ConfigurationMobile from '../../views/ConfigurationMobile.vue';
export default {
  components: { ConfigurationMobile },
  props: { outil: { type: Object, required: true } },
  data: () => ({ simule: false, copie: false }),
  methods: {
    async copier() {
      await navigator.clipboard?.writeText(this.outil.adresse);
      this.copie = true;
    },
  },
};
</script>
<style scoped>
.guide { line-height: 1.6; color: #333; }
.ligne { display: flex; gap: 1rem; align-items: center; flex-wrap: wrap; margin: 0 0 1rem; }
.bouton { background: #667eea; color: #fff; border: 0; border-radius: 6px; padding: .6rem 1.2rem; font-size: 1rem; text-decoration: none; cursor: pointer; }
.version, .suite { color: #666; font-size: .9rem; }
ol { padding-left: 1.4rem; margin: 0 0 1rem; } li { margin-bottom: .4rem; }
code { background: #f1f3f5; padding: .15rem .4rem; border-radius: 4px; }
.petit { padding: .15rem .5rem; font-size: .8rem; background: #e0e0e0; border: 0; border-radius: 4px; cursor: pointer; }
.simule { color: #8a5a00; background: #fff8e6; padding: .4rem .8rem; border-radius: 6px; }
.embarque :deep(.navigation), .embarque :deep(.cm-retour) { display: none; }
.embarque :deep(.cm) { margin: 1rem 0 0; padding: 0; }
</style>
