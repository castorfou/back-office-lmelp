<template>
  <div class="auteur-detail-page">
    <!-- Navigation -->
    <Navigation pageTitle="Détail de l'auteur" />

    <!-- État de chargement -->
    <div v-if="loading" class="loading-state" data-test="loading">
      <div class="loading-spinner"></div>
      <span>Chargement des informations de l'auteur...</span>
    </div>

    <!-- Message d'erreur -->
    <div v-else-if="error" class="error-state" data-test="error">
      <div class="error-icon">⚠️</div>
      <span>{{ error }}</span>
      <button @click="$router.back()" class="btn-secondary">
        Retour
      </button>
    </div>

    <!-- Contenu de l'auteur -->
    <div v-else-if="auteur" class="auteur-content">
      <!-- En-tête auteur -->
      <div class="auteur-header">
        <div class="auteur-header-container">
          <!-- Icône Babelio à gauche (Issue #124) -->
          <a
            v-if="auteur.url_babelio"
            :href="auteur.url_babelio"
            target="_blank"
            rel="noopener noreferrer"
            class="babelio-logo-link"
            title="Voir sur Babelio"
          >
            <img
              src="@/assets/babelio-symbol-liaison.svg"
              alt="Icône Babelio"
              class="babelio-logo"
            />
          </a>

          <!-- Informations de l'auteur à droite -->
          <div class="auteur-info">
            <h1 class="auteur-name">{{ auteur.nom }}</h1>
            <div class="auteur-stats">
              <span class="stat-badge">
                {{ auteur.nombre_oeuvres }} œuvre{{ auteur.nombre_oeuvres > 1 ? 's' : '' }}
              </span>
            </div>
          </div>
        </div>
      </div>

      <!-- Liste des livres -->
      <section class="livres-section">
        <h2>Œuvres de {{ auteur.nom }}</h2>

        <!-- Message si aucun livre -->
        <div v-if="auteur.livres.length === 0" class="empty-state">
          <p>Aucun livre trouvé pour cet auteur</p>
        </div>

        <!-- Liste des livres -->
        <div v-else class="livres-list">
          <div
            v-for="livre in auteur.livres"
            :key="livre.livre_id"
            class="livre-card"
            data-test="book-item"
          >
            <div class="livre-info">
              <div class="livre-title-row">
                <PassageBouton :passages-livre="passagesDe(livre.livre_id)" />
                <router-link
                  :to="`/livre/${livre.livre_id}`"
                  class="livre-title-link"
                  data-test="book-link"
                >
                  <h3 class="livre-title">{{ livre.titre }}</h3>
                </router-link>
                <span
                  v-if="livre.note_moyenne != null"
                  class="note-badge"
                  :class="noteClass(livre.note_moyenne)"
                  data-test="book-note"
                >
                  {{ livre.note_moyenne.toFixed(1) }}
                </span>
              </div>
              <p class="livre-editor">{{ livre.editeur }}</p>
              <!-- Dates d'émissions (Issue #190) -->
              <div v-if="livre.emissions && livre.emissions.length > 0" class="livre-emissions">
                <router-link
                  v-for="emission in livre.emissions"
                  :key="emission.emission_id"
                  :to="`/emissions/${formatDateForUrl(emission.date)}`"
                  class="emission-date-chip"
                  data-test="emission-date-link"
                >
                  {{ formatDate(emission.date) }}
                </router-link>
              </div>
            </div>
            <div class="livre-arrow">→</div>
          </div>
        </div>
      </section>

      <!-- Bouton retour -->
      <div class="actions">
        <button @click="$router.back()" class="btn-secondary">
          ← Retour
        </button>
      </div>
    </div>
  </div>
</template>

<script>
import axios from 'axios';
import Navigation from '../components/Navigation.vue';
import PassageBouton from '../components/PassageBouton.vue';
import { passagesLivresMixin } from '../utils/passagesLivres.js';

export default {
  name: 'AuteurDetail',
  components: {
    Navigation,
    PassageBouton,
  },
  mixins: [passagesLivresMixin],
  data() {
    return {
      auteur: null,
      loading: false,
      error: null
    };
  },
  async mounted() {
    await this.loadAuteur();
  },
  methods: {
    async loadAuteur() {
      this.loading = true;
      this.error = null;

      try {
        const auteurId = this.$route.params.id;
        // Issue #103: Utiliser une URL relative pour bénéficier du proxy Vite
        const response = await axios.get(`/api/auteur/${auteurId}`);
        this.auteur = response.data;
        this.chargerPassagesLivres((this.auteur.livres || []).map((l) => l.livre_id));
      } catch (err) {
        console.error('Erreur lors du chargement de l\'auteur:', err);
        if (err.response?.status === 404) {
          this.error = 'Auteur non trouvé';
        } else if (err.response?.data?.detail) {
          this.error = err.response.data.detail;
        } else {
          this.error = 'Une erreur est survenue lors du chargement de l\'auteur';
        }
      } finally {
        this.loading = false;
      }
    },
    formatDate(dateString) {
      if (!dateString) return '';
      const date = new Date(dateString);
      const options = { year: 'numeric', month: 'long', day: 'numeric' };
      return date.toLocaleDateString('fr-FR', options);
    },
    formatDateForUrl(dateString) {
      if (!dateString) return '';
      return dateString.replace(/-/g, '');
    },
    noteClass(note) {
      if (note >= 9) return 'note-excellent';
      if (note >= 7) return 'note-good';
      if (note >= 5) return 'note-average';
      return 'note-poor';
    }
  }
};
</script>

<style scoped>
.auteur-detail-page {
  min-height: 100vh;
  background-color: #f5f5f5;
}

/* États loading et error */
.loading-state,
.error-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  min-height: 400px;
  gap: 1rem;
  padding: 2rem;
}

.loading-spinner {
  width: 40px;
  height: 40px;
  border: 4px solid #f3f3f3;
  border-top: 4px solid #2c3e50;
  border-radius: 50%;
  animation: spin 1s linear infinite;
}

@keyframes spin {
  0% { transform: rotate(0deg); }
  100% { transform: rotate(360deg); }
}

.error-icon {
  font-size: 3rem;
}

.error-state span {
  color: #d32f2f;
  font-size: 1.1rem;
}

/* Contenu auteur */
.auteur-content {
  max-width: 1200px;
  margin: 0 auto;
  padding: 2rem;
}

.auteur-header {
  background: white;
  border-radius: 8px;
  padding: 2rem;
  margin-bottom: 2rem;
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.1);
}

.auteur-header-container {
  display: flex;
  gap: 1.5rem;
  align-items: center;
}

/* Icône Babelio à gauche (Issue #124) */
.babelio-logo-link {
  flex-shrink: 0;
  display: block;
  transition: transform 0.2s ease, opacity 0.2s ease;
}

.babelio-logo-link:hover {
  transform: scale(1.05);
  opacity: 0.9;
}

.babelio-logo {
  width: 80px;
  height: 80px;
  border-radius: 8px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
  object-fit: contain;
}

.auteur-info {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}

.auteur-name {
  font-size: 2rem;
  color: #2c3e50;
  margin: 0;
}

.auteur-stats {
  display: flex;
  gap: 1rem;
}

.stat-badge {
  background: #e3f2fd;
  color: #1976d2;
  padding: 0.5rem 1rem;
  border-radius: 20px;
  font-weight: 500;
  font-size: 0.9rem;
}

/* Section livres */
.livres-section {
  background: white;
  border-radius: 8px;
  padding: 2rem;
  margin-bottom: 2rem;
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.1);
}

.livres-section h2 {
  font-size: 1.5rem;
  color: #2c3e50;
  margin: 0 0 1.5rem 0;
}

.empty-state {
  text-align: center;
  padding: 3rem;
  color: #757575;
}

.livres-list {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.livre-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 1rem;
  border: 1px solid #e0e0e0;
  border-radius: 6px;
  background: #fafafa;
  transition: all 0.2s ease;
}

.livre-card:hover {
  background: #f5f5f5;
  border-color: #1976d2;
  transform: translateX(4px);
}

.livre-info {
  flex: 1;
}

.livre-title-row {
  display: flex;
  align-items: center;
  gap: 0.75rem;
}

.livre-title-link {
  text-decoration: none;
  color: inherit;
}

.livre-title {
  font-size: 1.1rem;
  color: #2c3e50;
  margin: 0 0 0.5rem 0;
  transition: color 0.2s ease;
}

.livre-title-link:hover .livre-title {
  color: #1976d2;
}

/* Note badges (Issue #190) */
.note-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 36px;
  height: 28px;
  padding: 0 0.4rem;
  border-radius: 14px;
  color: white;
  font-weight: 700;
  font-size: 0.85rem;
  flex-shrink: 0;
}

.note-excellent {
  background: #00C851;
}

.note-good {
  background: #8BC34A;
}

.note-average {
  background: #CDDC39;
  color: #333;
}

.note-poor {
  background: #F44336;
}

.livre-editor {
  color: #757575;
  font-size: 0.9rem;
  margin: 0;
}

/* Emission date chips (Issue #190) */
.livre-emissions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem;
  margin-top: 0.5rem;
}

.emission-date-chip {
  display: inline-block;
  padding: 0.2rem 0.6rem;
  background: #e3f2fd;
  color: #1976d2;
  border-radius: 12px;
  font-size: 0.8rem;
  text-decoration: none;
  transition: background 0.2s ease;
}

.emission-date-chip:hover {
  background: #bbdefb;
}

.livre-arrow {
  color: #1976d2;
  font-size: 1.5rem;
  opacity: 0.5;
  transition: opacity 0.2s ease;
}

.livre-card:hover .livre-arrow {
  opacity: 1;
}

/* Actions */
.actions {
  display: flex;
  gap: 1rem;
  padding: 1rem 0;
}

.btn-secondary {
  padding: 0.75rem 1.5rem;
  background: #e0e0e0;
  border: none;
  border-radius: 6px;
  color: #2c3e50;
  font-size: 1rem;
  cursor: pointer;
  transition: all 0.2s ease;
}

.btn-secondary:hover {
  background: #bdbdbd;
}
</style>
