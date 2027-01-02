<template>
  <PageAppli
    icone="📚"
    nom="Plugin Calibre"
    role="Le bouton « lmelp » dans Calibre 9 ou plus."
    libelleBouton="Télécharger le ZIP"
    :version="version"
    :chargement="chargement"
    :etapes="etapes"
  >
    <section class="card pc-reglages">
      <h2>Adresse de lmelp</h2>
      <p data-test="adresse">
        Le plugin téléchargé ici connaît déjà l'adresse de lmelp : <code>{{ adresse }}</code>.
      </p>
      <p>
        Pour la changer : bouton <strong>lmelp › Réglages…</strong> dans Calibre. Une mise à jour
        du plugin garde l'adresse de vos réglages.
      </p>
    </section>
    <section class="card pc-reglages">
      <h2>Scores</h2>
      <p data-test="scores">
        Le plugin demande les scores de vos livres à chaque démarrage de Calibre. Le menu
        <strong>lmelp</strong> affiche leur date ; <strong>Actualiser</strong> les redemande.
      </p>
      <p class="pc-note">
        <strong>lmelp › Mes recommandations</strong> réduit la liste de Calibre aux 20 meilleurs
        livres à lire. La première fois, Calibre ajoute deux colonnes et demande à redémarrer.
      </p>
    </section>
  </PageAppli>
</template>

<script>
import PageAppli from '../components/PageAppli.vue';
import { applisService } from '../services/api';

export default {
  name: 'PluginCalibre',
  components: { PageAppli },
  data() {
    return {
      version: null,
      chargement: true,
      // le backend ne peut pas la déduire : le nginx du frontend change protocole et port
      adresse: window.location.origin,
      etapes: [
        'Télécharger le ZIP, sans le décompresser.',
        "Dans Calibre, ouvrir Préférences › Avancé › Extensions, cliquer sur « Charger une extension à partir d'un fichier », choisir le ZIP et confirmer.",
        "Calibre demande où ajouter « lmelp » : sélectionner « La barre d'outils principale » et « La barre d'outils principale quand un périphérique est connecté », pour garder le bouton quand la liseuse est branchée.",
        'Redémarrer Calibre. Le bouton « lmelp » est le dernier de la barre ; si la fenêtre est étroite, il est derrière le « ⋮ » à droite.',
      ],
    };
  },
  async mounted() {
    try {
      const { version } = await applisService.versionPluginCalibre();
      this.version = {
        numero: version,
        url: `/api/applis/plugin-calibre/zip?adresse=${encodeURIComponent(this.adresse)}`,
      };
    } catch {
      // version introuvable : la page l'annonce
      this.version = null;
    } finally {
      this.chargement = false;
    }
  },
};
</script>

<style scoped>
.pc-reglages { padding: 1.5rem 2rem; }
.pc-reglages h2 { margin-top: 0; }
.pc-reglages p { margin: .6rem 0 0; }
.pc-reglages code { overflow-wrap: anywhere; }
.pc-note { color: #666; font-size: .9rem; }
@media (max-width: 600px) {
  .pc-reglages { padding: 1.2rem; }
}
</style>
