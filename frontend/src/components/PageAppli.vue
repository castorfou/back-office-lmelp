<template>
  <!-- Gabarit d'une page « Applis et extensions » : rôle, état, installation, puis le contenu propre à l'outil -->
  <div>
    <Navigation :pageTitle="nom" />
    <main class="pa">
      <button class="pa-retour" @click="retour">← Retour</button>

      <header class="pa-entete">
        <span class="pa-icone" aria-hidden="true">{{ icone }}</span>
        <div>
          <h1>{{ nom }}</h1>
          <p>{{ role }}</p>
        </div>
      </header>

      <section class="card pa-installation">
        <h2>Installer</h2>
        <p v-if="chargement" class="pa-note">Recherche de la dernière version…</p>
        <p v-else-if="!version" class="pa-introuvable" data-test="version-introuvable">
          Dernière version introuvable pour l'instant.
          <a v-if="lienVersions" :href="lienVersions" target="_blank" rel="noopener">Voir toutes les versions</a>
        </p>
        <div v-else class="pa-telecharger">
          <a class="pa-bouton" data-test="installer" :href="version.url">{{ libelleBouton }}</a>
          <span class="pa-note" data-test="version">Version {{ version.numero }}<template v-if="version.publieeLe">, publiée le {{ datePubliee }}</template></span>
        </div>
        <ol data-test="etapes">
          <li v-for="etape in etapes" :key="etape">{{ etape }}</li>
        </ol>
      </section>

      <slot />
    </main>
  </div>
</template>

<script>
import Navigation from './Navigation.vue';

export default {
  name: 'PageAppli',
  components: { Navigation },
  props: {
    icone: { type: String, required: true },
    nom: { type: String, required: true },
    role: { type: String, required: true },
    /** {numero, url, publieeLe (ISO, facultatif)} ; null si introuvable */
    version: { type: Object, default: null },
    chargement: { type: Boolean, default: false },
    libelleBouton: { type: String, required: true },
    lienVersions: { type: String, default: null },
    etapes: { type: Array, required: true },
  },
  computed: {
    datePubliee() {
      return new Date(this.version.publieeLe).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' });
    },
  },
  methods: {
    retour() {
      if (window.history.state?.back) this.$router.back();
      else this.$router.push('/');
    },
  },
};
</script>

<style scoped>
.pa { max-width: 900px; margin: 2rem auto; padding: 0 1rem; }
.pa-retour { margin-bottom: 1rem; padding: .5rem 1.2rem; background: #e0e0e0; border: none;
  border-radius: 6px; color: #2c3e50; font-size: 1rem; cursor: pointer; }
.pa-retour:hover { background: #bdbdbd; }
.pa-entete { display: flex; gap: 1rem; align-items: center; margin-bottom: 1.5rem; }
.pa-entete h1 { margin: 0; font-size: 1.6rem; }
.pa-entete p { margin: .2rem 0 0; color: #666; }
.pa-icone { font-size: 2.5rem; }
.pa-installation { padding: 1.5rem 2rem; margin-bottom: 1.5rem; }
.pa-installation h2 { margin-top: 0; }
.pa-installation ol { margin: 1.2rem 0 0; padding-left: 1.5rem; }
.pa-installation li { margin-bottom: .3rem; }
.pa-telecharger { display: flex; gap: 1rem; align-items: center; flex-wrap: wrap; }
.pa-bouton { padding: .6rem 1.2rem; background: #198754; color: #fff; border-radius: 6px;
  text-decoration: none; font-weight: 600; }
.pa-bouton:hover { background: #146c43; }
.pa-note { color: #666; font-size: .9rem; }
.pa-introuvable { padding: .8rem 1rem; border: 1px dashed #f0ad4e; background: #fff8e6;
  border-radius: 6px; color: #8a5a00; }
@media (max-width: 600px) {
  .pa { padding: 0; }
  .pa-installation { padding: 1.2rem; }
}
</style>
