<template>
  <PageAppli
    icone="📲"
    nom="lmelp-mobile"
    role="L'application Android du Masque et la Plume : émissions, livres, avis, et l'écoute des Passages."
    libelleBouton="Télécharger l'APK"
    lienVersions="https://github.com/castorfou/lmelp-mobile/releases"
    :version="version"
    :chargement="chargement"
    :etapes="etapes"
  >
    <ConfigurationMobile />
  </PageAppli>
</template>

<script>
import PageAppli from '../components/PageAppli.vue';
import ConfigurationMobile from '../components/ConfigurationMobile.vue';
import { applisService } from '../services/api';

export default {
  name: 'AppliMobile',
  components: { PageAppli, ConfigurationMobile },
  data() {
    return {
      version: null,
      chargement: true,
      etapes: [
        "Ouvrir cette page depuis le téléphone et télécharger l'APK.",
        "Ouvrir le fichier téléchargé et accepter l'installation, même si Android signale une source inconnue.",
        "Pour écouter les Passages, afficher cette page sur un autre écran et scanner le QR code ci-dessous dans lmelp-mobile.",
      ],
    };
  },
  async mounted() {
    try {
      const { version, publiee_le, apk_url } = await applisService.versionMobile();
      this.version = { numero: version, publieeLe: publiee_le, url: apk_url };
    } catch {
      // version introuvable : la page l'annonce, la configuration reste utilisable
      this.version = null;
    } finally {
      this.chargement = false;
    }
  },
};
</script>
