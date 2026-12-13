<template>
  <div class="calibre-ecarts-page">
    <!-- Navigation -->
    <Navigation pageTitle="Écarts Calibre" />

    <!-- Loading state -->
    <div v-if="loading" class="loading-state" data-test="loading">
      <div class="loading-spinner"></div>
      <span>Chargement des &eacute;carts Calibre...</span>
    </div>

    <!-- Error state -->
    <div v-else-if="error" class="error-state" data-test="error">
      <div class="error-icon">&#9888;</div>
      <span>{{ error }}</span>
      <button @click="$router.back()" class="btn-secondary">Retour</button>
    </div>

    <!-- Content -->
    <div v-else class="ecarts-content" :class="{ 'geste-en-cours': gesteEnCours }" data-test="content">
      <!-- Retour visuel pendant l'enregistrement d'un geste (ignorer, ne plus ignorer) -->
      <div v-if="gesteEnCours" class="geste-banner" role="status" data-test="geste-en-cours">
        <div class="loading-spinner geste-spinner"></div>
        Enregistrement en cours&hellip;
      </div>
      <!-- Page header -->
      <div class="ecarts-header">
        <div class="header-title">
          <img :src="calibreIcon" alt="Calibre" class="header-icon" />
          <h1>&Eacute;carts Calibre</h1>
        </div>
        <span class="total-count" data-test="total-matches">
          {{ ecarts.statistics.total_matches }} livres match&eacute;s
        </span>
      </div>

      <!-- Fraîcheur Calibre -->
      <div v-if="calibreStatus && calibreStatus.available && calibreStatus.metadata_updated_at" class="calibre-freshness" data-test="calibre-freshness">
        <span class="freshness-label">Copie Calibre :</span>
        <span
          :class="{ stale: isCalibreStale }"
          :title="formatDateTime(calibreStatus.metadata_updated_at)"
          data-test="calibre-sync-age"
        >mise &agrave; jour {{ relativeAge(calibreStatus.metadata_updated_at) }}</span>
        <span class="freshness-hint">Une correction faite dans Calibre n'appara&icirc;t qu'apr&egrave;s la synchronisation nocturne.</span>
      </div>

      <!-- Statistics (always visible, clickable cards) -->
      <div class="statistics-grid" data-test="statistics-grid">
        <div class="stat-card">
          <div class="stat-value" data-test="stat-total-matches">
            {{ ecarts.statistics.total_matches }}
          </div>
          <div class="stat-label">Total matches</div>
        </div>
        <div class="stat-card stat-card-clickable" @click="scrollToSection('authors')" data-test="stat-authors-link">
          <div class="stat-value" data-test="stat-auteurs">
            {{ ecarts.statistics.total_auteurs }}
          </div>
          <div class="stat-label">&Eacute;carts d'auteur</div>
        </div>
        <div class="stat-card stat-card-clickable" @click="scrollToSection('titles')" data-test="stat-titles-link">
          <div class="stat-value" data-test="stat-titres">
            {{ ecarts.statistics.total_titres }}
          </div>
          <div class="stat-label">&Eacute;carts de titre</div>
        </div>
        <div class="stat-card stat-card-clickable" @click="scrollToSection('tags')" data-test="stat-tags-link">
          <div class="stat-value" data-test="stat-missing-tags">
            {{ ecarts.statistics.total_tags_manquants }}
          </div>
          <div class="stat-label">Tags manquants</div>
        </div>
        <div class="stat-card stat-card-clickable" @click="scrollToSection('tags')" data-test="stat-extra-tags-link">
          <div class="stat-value" data-test="stat-extra-tags">
            {{ ecarts.statistics.total_tags_en_trop || 0 }}
          </div>
          <div class="stat-label">Tags en trop</div>
        </div>
        <div class="stat-card stat-card-clickable" @click="scrollToSection('incoherences')" data-test="stat-incoherences-link">
          <div class="stat-value" data-test="stat-incoherences">
            {{ ecarts.statistics.total_incoherences || 0 }}
          </div>
          <div class="stat-label" title="Contradictions entre tes propres tags Calibre, sans rapport avec le Masque">Incoh&eacute;rences Calibre</div>
        </div>
      </div>

      <!-- Section 1: Auteurs a corriger -->
      <div class="ecart-section" ref="section-authors" data-test="section-authors">
        <div
          class="section-header"
          @click="toggleSection('authors')"
          data-test="section-authors-header"
        >
          <span class="section-toggle">{{ sections.authors ? '&#9660;' : '&#9654;' }}</span>
          <h2>Auteurs &agrave; corriger</h2>
          <span class="count-badge" data-test="authors-count">
            {{ ecarts.auteurs.length }}
          </span>
        </div>
        <div v-if="sections.authors" class="section-body">
          <div v-if="ecarts.auteurs.length === 0" class="empty-section">
            Aucun &eacute;cart d'auteur.
          </div>
          <table v-else class="ecarts-table">
            <thead>
              <tr>
                <th>Titre Calibre</th>
                <th>Auteur Calibre</th>
                <th>Auteur MongoDB (Babelio)</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="item in ecarts.auteurs"
                :key="item.cle"
                data-test="author-row"
              >
                <td>
                  <router-link
                    :to="{ name: 'LivreDetail', params: { id: item.mongo_livre_id } }"
                    class="livre-link"
                    data-test="author-livre-link"
                  >{{ item.calibre_title }}</router-link>
                </td>
                <td>
                  <span class="calibre-value">{{ formatAuthors(item.calibre_authors) }}</span>
                </td>
                <td>
                  <span class="mongodb-value">{{ item.mongodb_author }}</span>
                </td>
                <td>
                  <button
                    class="btn-copy"
                    @click="copyToClipboard(item.mongodb_author)"
                    title="Copier le nom de l'auteur MongoDB"
                    data-test="copy-author-btn"
                  >
                    Copier l'auteur de la base
                  </button>
                  <button
                    class="btn-refuse"
                    @click="refuserAssociation(item)"
                    title="Refuser l'association : le livre Calibre n'est pas ce livre de la base, lmelp ne les rapprochera plus (réversible)"
                    data-test="refuse-author-btn"
                  >
                    Ce n'est pas le même livre
                  </button>
                  <button
                    class="btn-ignore"
                    @click="ignorer(item.cle)"
                    title="Ignorer cet écart : la différence est voulue, ne plus la signaler (réversible)"
                    data-test="ignore-btn"
                  >
                    C'est voulu : ne plus signaler
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- Section 2: Titres differents -->
      <div class="ecart-section" ref="section-titles" data-test="section-titles">
        <div
          class="section-header"
          @click="toggleSection('titles')"
          data-test="section-titles-header"
        >
          <span class="section-toggle">{{ sections.titles ? '&#9660;' : '&#9654;' }}</span>
          <h2>Titres diff&eacute;rents</h2>
          <span class="count-badge" data-test="titles-count">
            {{ ecarts.titres.length }}
          </span>
        </div>
        <div v-if="sections.titles" class="section-body">
          <div v-if="ecarts.titres.length === 0" class="empty-section">
            Aucune diff&eacute;rence de titre d&eacute;tect&eacute;e.
          </div>
          <table v-else class="ecarts-table">
            <thead>
              <tr>
                <th>Titre Calibre</th>
                <th>Titre MongoDB (Babelio)</th>
                <th>Auteur</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="item in ecarts.titres"
                :key="item.cle"
                data-test="title-row"
              >
                <td>{{ item.calibre_title }}</td>
                <td>
                  <router-link
                    :to="{ name: 'LivreDetail', params: { id: item.mongo_livre_id } }"
                    class="livre-link mongodb-value"
                    data-test="title-livre-link"
                  >{{ item.mongodb_title }}</router-link>
                </td>
                <td>{{ item.author }}</td>
                <td>
                  <button
                    class="btn-copy"
                    @click="copyToClipboard(item.mongodb_title)"
                    title="Copier le titre MongoDB"
                    data-test="copy-title-btn"
                  >
                    Copier le titre de la base
                  </button>
                  <button
                    class="btn-refuse"
                    @click="refuserAssociation(item)"
                    title="Refuser l'association : le livre Calibre n'est pas ce livre de la base, lmelp ne les rapprochera plus (réversible)"
                    data-test="refuse-title-btn"
                  >
                    Ce n'est pas le même livre
                  </button>
                  <button
                    class="btn-ignore"
                    @click="ignorer(item.cle)"
                    title="Ignorer cet écart : la différence est voulue, ne plus la signaler (réversible)"
                    data-test="ignore-btn"
                  >
                    C'est voulu : ne plus signaler
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- Section 3: Tags lmelp_ manquants -->
      <div class="ecart-section" ref="section-tags" data-test="section-tags">
        <div
          class="section-header"
          @click="toggleSection('tags')"
          data-test="section-tags-header"
        >
          <span class="section-toggle">{{ sections.tags ? '&#9660;' : '&#9654;' }}</span>
          <h2>Tags lmelp_ manquants ou en trop</h2>
          <span class="count-badge" data-test="tags-count">
            {{ ecarts.tags.length }}
          </span>
        </div>
        <div v-if="sections.tags" class="section-body">
          <p class="section-help" data-test="tags-help">
            Tag <span class="tag-chip tag-chip-missing legend-chip">jaune</span> :
            à ajouter dans Calibre (le bouton « Copier » les copie).
            Tag <span class="tag-chip tag-chip-extra legend-chip">&minus; rouge</span> :
            à retirer de Calibre. Quand un livre a un tag rouge, « Copier la liste complète »
            copie tous ses tags sauf ceux-là : à coller dans le champ Tags de Calibre, à la
            place de son contenu.
            &laquo; ignorer &raquo; : ne plus signaler ce tag, sans rien modifier dans Calibre.
          </p>
          <div v-if="ecarts.tags.length === 0" class="empty-section">
            Tous les livres ont un tag lmelp_.
          </div>
          <table v-else class="ecarts-table">
            <thead>
              <tr>
                <th>Titre Calibre</th>
                <th>Tags à ajouter / à retirer</th>
                <th>Auteur</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="item in ecarts.tags"
                :key="'tag-' + item.calibre_id + '-' + item.mongo_livre_id"
                data-test="tag-row"
              >
                <td>
                  <router-link
                    :to="{ name: 'LivreDetail', params: { id: item.mongo_livre_id } }"
                    class="livre-link"
                    data-test="tag-livre-link"
                  >{{ item.calibre_title }}</router-link>
                </td>
                <td>
                  <span
                    v-for="ecart in item.ecarts.filter(e => e.type === 'tag_manquant')"
                    :key="ecart.cle"
                    class="tag-chip tag-chip-missing"
                    data-test="missing-tag"
                  >
                    {{ ecart.tag }}
                    <button
                      class="btn-ignore-tag"
                      @click="ignorer(ecart.cle)"
                      :title="'Ne plus signaler le tag ' + ecart.tag + ' (rien n\'est modifié dans Calibre, réversible)'"
                      data-test="ignore-tag-btn"
                    >ignorer</button>
                  </span>
                  <span
                    v-for="ecart in item.ecarts.filter(e => e.type === 'tag_en_trop')"
                    :key="ecart.cle"
                    class="tag-chip tag-chip-extra"
                    title="Tag lmelp_ non attendu : à retirer dans Calibre"
                    data-test="extra-tag"
                  >
                    &minus; {{ ecart.tag }}
                    <button
                      class="btn-ignore-tag"
                      @click="ignorer(ecart.cle)"
                      :title="'Ne plus signaler le tag ' + ecart.tag + ' (rien n\'est modifié dans Calibre, réversible)'"
                      data-test="ignore-tag-btn"
                    >ignorer</button>
                  </span>
                  <span
                    v-if="(!item.tags_manquants || item.tags_manquants.length === 0) && (!item.tags_en_trop || item.tags_en_trop.length === 0)"
                    class="no-tags"
                  >
                    Aucun tag attendu
                  </span>
                </td>
                <td>{{ item.author }}</td>
                <td>
                  <button
                    v-if="item.tags_a_remplacer"
                    class="btn-copy"
                    @click="copyToClipboard(formatTagsForCopy(item.tags_a_remplacer))"
                    title="Copie tous les tags du livre sauf ceux à retirer (plus ceux à ajouter) : à coller dans le champ Tags de Calibre, à la place de son contenu"
                    data-test="copy-tags-btn"
                  >
                    Copier la liste complète des tags
                  </button>
                  <button
                    v-else-if="item.tags_manquants && item.tags_manquants.length > 0"
                    class="btn-copy"
                    @click="copyToClipboard(formatTagsForCopy(item.all_tags_to_copy))"
                    title="Copier les tags à ajouter : à coller à la suite des tags du livre dans Calibre (les doublons sont ignorés)"
                    data-test="copy-tags-btn"
                  >
                    Copier les tags à ajouter
                  </button>
                  <button
                    class="btn-refuse"
                    @click="refuserAssociation(item)"
                    title="Refuser l'association : le livre Calibre n'est pas ce livre de la base, lmelp ne les rapprochera plus (réversible)"
                    data-test="refuse-tags-btn"
                  >
                    Ce n'est pas le même livre
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- Incohérences Calibre : contradictions internes à la bibliothèque -->
      <div class="ecart-section" ref="section-incoherences" data-test="section-incoherences">
        <div
          class="section-header"
          @click="toggleSection('incoherences')"
          data-test="section-incoherences-header"
        >
          <span class="section-toggle">{{ sections.incoherences ? '&#9660;' : '&#9654;' }}</span>
          <h2>Incoh&eacute;rences Calibre</h2>
          <span class="count-badge" data-test="incoherences-count">
            {{ incoherences.length }}
          </span>
        </div>
        <div v-if="sections.incoherences" class="section-body">
          <p class="section-help" data-test="incoherences-help">
            Contradictions entre tes propres tags dans Calibre, sans rapport avec le
            Masque : un livre lu sans tag <code>lu</code>, un livre <code>lu</code>
            sans tag <code>babelio</code>, un livre <code>lu</code> encore tagu&eacute;
            <code>onkindle</code>.
          </p>
          <div v-if="incoherences.length === 0" class="empty-section">
            Aucune incoh&eacute;rence.
          </div>
          <table v-else class="ecarts-table">
            <thead>
              <tr>
                <th>Titre Calibre</th>
                <th>Auteur Calibre</th>
                <th>Incoh&eacute;rence</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in incoherences" :key="item.cle" data-test="incoherence-row">
                <td><span class="calibre-value">{{ item.calibre_title }}</span></td>
                <td>{{ (item.calibre_authors || []).join(' ; ') }}</td>
                <td data-test="incoherence-regle">{{ item.regle_libelle }}</td>
                <td>
                  <button
                    class="btn-ignore"
                    @click="ignorer(item.cle)"
                    title="Ignorer cette incohérence : elle est voulue, ne plus la signaler (réversible)"
                    data-test="ignore-incoherence-btn"
                  >
                    C'est voulu : ne plus signaler
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- Associations refusées (repliée) -->
      <div class="ecart-section" data-test="section-refused">
        <div
          class="section-header"
          @click="toggleSection('refused')"
          data-test="section-refused-header"
        >
          <span class="section-toggle">{{ sections.refused ? '&#9660;' : '&#9654;' }}</span>
          <h2>Associations refus&eacute;es</h2>
          <span class="count-badge" data-test="refused-count">
            {{ associationsRefusees.length }}
          </span>
        </div>
        <div v-if="sections.refused" class="section-body">
          <div v-if="associationsRefusees.length === 0" class="empty-section">
            Aucune association refus&eacute;e.
          </div>
          <table v-else class="ecarts-table">
            <thead>
              <tr>
                <th>Livre Calibre</th>
                <th>Livre de la base</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="refus in associationsRefusees"
                :key="refus.calibre_id + '-' + refus.mongo_livre_id"
                data-test="refused-row"
              >
                <td><span class="calibre-value">{{ refus.calibre_title }}</span></td>
                <td>
                  <router-link
                    :to="{ name: 'LivreDetail', params: { id: refus.mongo_livre_id } }"
                    class="livre-link mongodb-value"
                  >{{ refus.mongo_titre }}</router-link>
                  <span class="refused-author">{{ refus.mongo_auteur }}</span>
                </td>
                <td>
                  <button
                    class="btn-copy"
                    @click="annulerRefus(refus)"
                    data-test="cancel-refusal-btn"
                  >
                    Annuler le refus
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- Écarts ignorés (liste repliée) -->
      <div class="ecart-section" data-test="section-ignored">
        <div
          class="section-header"
          @click="toggleSection('ignored')"
          data-test="section-ignored-header"
        >
          <span class="section-toggle">{{ sections.ignored ? '&#9660;' : '&#9654;' }}</span>
          <h2>&Eacute;carts ignor&eacute;s</h2>
          <span class="count-badge" data-test="ignored-count">
            {{ ignoredEcarts.length }}
          </span>
        </div>
        <div v-if="sections.ignored" class="section-body">
          <div v-if="ignoredEcarts.length === 0" class="empty-section">
            Aucun &eacute;cart ignor&eacute;.
          </div>
          <table v-else class="ecarts-table">
            <thead>
              <tr>
                <th>Livre</th>
                <th>&Eacute;cart</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in ignoredEcarts" :key="item.cle" data-test="ignored-row">
                <td>{{ item.calibre_title }}</td>
                <td data-test="ignored-label">{{ item.libelle }}</td>
                <td>
                  <button
                    class="btn-copy"
                    @click="nePlusIgnorer(item.cle)"
                    data-test="un-ignore-btn"
                  >
                    Ne plus ignorer
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

    </div>
  </div>
</template>

<script>
import axios from 'axios';
import Navigation from '../components/Navigation.vue';
import calibreIcon from '../assets/calibre_logo.png';

const CALIBRE_STALE_SECONDS = 3600;

export default {
  name: 'CalibreEcarts',

  components: {
    Navigation,
  },

  data() {
    return {
      ecarts: {
        auteurs: [],
        titres: [],
        tags: [],
        statistics: {
          total_matches: 0,
          total_auteurs: 0,
          total_titres: 0,
          total_tags_manquants: 0,
          total_tags_en_trop: 0,
          total_ecarts: 0,
        },
      },
      calibreStatus: null,
      loading: true,
      gesteEnCours: false,
      error: null,
      calibreIcon: calibreIcon,
      sections: {
        authors: true,
        titles: true,
        tags: true,
        incoherences: true,
        refused: false,
        ignored: false,
      },
      copyFeedback: null,
      copyTimer: null,
    };
  },

  async mounted() {
    await Promise.all([this.loadEcarts(), this.loadCalibreStatus()]);
  },

  beforeUnmount() {
    if (this.copyTimer) {
      clearTimeout(this.copyTimer);
      this.copyTimer = null;
    }
  },

  computed: {
    incoherences() {
      return this.ecarts.incoherences || [];
    },

    ignoredEcarts() {
      return this.ecarts.ignores || [];
    },

    associationsRefusees() {
      return this.ecarts.associations_refusees || [];
    },

    isCalibreStale() {
      const updatedAt = this.calibreStatus?.metadata_updated_at;
      if (!updatedAt) return false;
      return (Date.now() - new Date(updatedAt).getTime()) / 1000 > CALIBRE_STALE_SECONDS;
    },
  },

  methods: {
    async loadCalibreStatus() {
      try {
        const response = await axios.get('/api/calibre/status');
        this.calibreStatus = response.data;
      } catch (err) {
        // La fraîcheur est informative : son absence ne bloque pas la page
        console.warn('Statut Calibre indisponible:', err);
      }
    },

    relativeAge(isoDate) {
      const seconds = Math.max(0, (Date.now() - new Date(isoDate).getTime()) / 1000);
      if (seconds < 60) return "à l'instant";
      if (seconds < 3600) return `il y a ${Math.floor(seconds / 60)} min`;
      if (seconds < 86400) return `il y a ${Math.floor(seconds / 3600)} h`;
      return `il y a ${Math.floor(seconds / 86400)} j`;
    },

    formatDateTime(isoDate) {
      return new Date(isoDate).toLocaleString('fr-FR', {
        day: '2-digit',
        month: '2-digit',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      });
    },

    async loadEcarts({ silent = false } = {}) {
      // silent : recharge après un geste, sans masquer la page par le chargement
      this.loading = !silent;
      this.error = null;

      try {
        const response = await axios.get('/api/calibre/ecarts');
        this.ecarts = response.data;
      } catch (err) {
        console.error('Erreur lors du chargement des écarts Calibre:', err);
        this.error = 'Une erreur est survenue lors du chargement des écarts Calibre.';
      } finally {
        this.loading = false;
      }
    },

    async ignorer(cle) {
      await this.changerIgnore('/api/calibre/ecarts/ignorer', cle);
    },

    async nePlusIgnorer(cle) {
      await this.changerIgnore('/api/calibre/ecarts/ne-plus-ignorer', cle);
    },

    async changerIgnore(url, cle) {
      this.gesteEnCours = true;
      try {
        try {
          await axios.post(url, { cle });
        } catch (err) {
          console.error("Erreur lors du changement d'ignore:", err);
          this.error = "Le geste n'a pas pu être enregistré.";
          return;
        }
        await this.loadEcarts({ silent: true });
      } finally {
        this.gesteEnCours = false;
      }
    },

    toggleSection(section) {
      this.sections[section] = !this.sections[section];
    },

    scrollToSection(section) {
      // Open the section if collapsed
      this.sections[section] = true;
      // Scroll to the section after DOM update
      this.$nextTick(() => {
        const el = this.$refs[`section-${section}`];
        if (el) {
          el.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
      });
    },

    formatAuthors(authors) {
      if (!authors || authors.length === 0) return '';
      return authors.join(', ');
    },

    formatTagsForCopy(tags) {
      if (!tags || tags.length === 0) return '';
      return tags.join(', ');
    },

    async copyToClipboard(text) {
      try {
        await navigator.clipboard.writeText(text);
        this.copyFeedback = text;
        clearTimeout(this.copyTimer);
        this.copyTimer = setTimeout(() => {
          this.copyFeedback = null;
          this.copyTimer = null;
        }, 2000);
        // Invalidate cache since user will correct this entry in Calibre
        await this.invalidateCache();
      } catch {
        // Fallback for environments without clipboard API
        console.warn('Clipboard API not available');
      }
    },

    async refuserAssociation(item) {
      try {
        await axios.post('/api/calibre/associations-refusees', {
          calibre_id: item.calibre_id,
          mongo_livre_id: item.mongo_livre_id,
        });
        await this.loadEcarts();
      } catch (err) {
        console.error("Erreur lors du refus de l'association:", err);
        this.error = "Impossible de refuser l'association.";
      }
    },

    async annulerRefus(refus) {
      try {
        await axios.delete('/api/calibre/associations-refusees', {
          params: {
            calibre_id: refus.calibre_id,
            mongo_livre_id: refus.mongo_livre_id,
          },
        });
        await this.loadEcarts();
      } catch (err) {
        console.error("Erreur lors de l'annulation du refus:", err);
        this.error = "Impossible d'annuler le refus.";
      }
    },

    async invalidateCache() {
      try {
        await axios.post('/api/calibre/cache/invalidate');
      } catch {
        // Cache invalidation is best-effort, don't show error
        console.warn('Cache invalidation failed');
      }
    },
  },
};
</script>

<style scoped>
.calibre-ecarts-page {
  max-width: 1200px;
  margin: 0 auto;
  padding: 0 2rem 2rem;
}

.ecarts-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 1.5rem;
}

.header-title {
  display: flex;
  align-items: center;
  gap: 0.75rem;
}

.header-icon {
  width: 32px;
  height: 32px;
  object-fit: contain;
}

.ecarts-header h1 {
  font-size: 1.5rem;
  color: #333;
  margin: 0;
}

.total-count {
  background: #f0f2ff;
  color: #667eea;
  padding: 0.4rem 1rem;
  border-radius: 20px;
  font-size: 0.9rem;
  font-weight: 500;
}

/* Sections */
.ecart-section {
  background: white;
  border-radius: 12px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.08);
  margin-bottom: 1rem;
  overflow: hidden;
}

.section-header {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  padding: 1rem 1.25rem;
  cursor: pointer;
  user-select: none;
  background: #f8f9fa;
  border-bottom: 1px solid #e0e0e0;
  transition: background 0.2s;
}

.section-header:hover {
  background: #f0f2ff;
}

.section-toggle {
  font-size: 0.8rem;
  color: #888;
  min-width: 16px;
}

.section-header h2 {
  font-size: 1.1rem;
  color: #333;
  margin: 0;
  font-weight: 600;
}

.count-badge {
  background: #667eea;
  color: white;
  padding: 0.15rem 0.6rem;
  border-radius: 12px;
  font-size: 0.8rem;
  font-weight: 600;
  margin-left: auto;
}

.section-body {
  padding: 1rem 1.25rem;
}

.empty-section {
  color: #888;
  font-style: italic;
  padding: 0.5rem 0;
}

/* Tables */
.ecarts-table {
  width: 100%;
  border-collapse: collapse;
}

.ecarts-table thead {
  background: #f8f9fa;
}

.ecarts-table th {
  padding: 0.7rem 1rem;
  text-align: left;
  font-weight: 600;
  color: #555;
  font-size: 0.85rem;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  border-bottom: 2px solid #e0e0e0;
}

.ecarts-table td {
  padding: 0.6rem 1rem;
  border-bottom: 1px solid #f0f0f0;
  vertical-align: middle;
}

.ecarts-table tbody tr:hover {
  background: #f8f9ff;
}

/* Values */
.calibre-value {
  color: #e67e22;
  font-weight: 500;
}

.mongodb-value {
  color: #27ae60;
  font-weight: 500;
}

.livre-link {
  color: #667eea;
  text-decoration: none;
}

.livre-link:hover {
  text-decoration: underline;
}

a.livre-link.mongodb-value {
  color: #27ae60;
}

/* Match badges */
.match-badge {
  display: inline-block;
  padding: 0.15rem 0.5rem;
  border-radius: 8px;
  font-size: 0.8rem;
  font-weight: 600;
}

.match-exact {
  background: #d4edda;
  color: #155724;
}

.match-containment {
  background: #fff3cd;
  color: #856404;
}

.match-author_validated {
  background: #d1ecf1;
  color: #0c5460;
}

/* Tag chips */
.tag-chip {
  display: inline-block;
  background: #e8e8e8;
  color: #555;
  padding: 0.15rem 0.5rem;
  border-radius: 6px;
  font-size: 0.8rem;
  margin: 0.1rem 0.2rem;
}

.tag-chip-missing {
  background: #fff3cd;
  color: #856404;
  border: 1px solid #ffc107;
}

.tag-chip-extra {
  background: #f8d7da;
  color: #721c24;
  border: 1px solid #f5c6cb;
}

.no-tags {
  color: #aaa;
  font-style: italic;
  font-size: 0.85rem;
}

/* Buttons */
.btn-copy {
  padding: 0.3rem 0.8rem;
  background: #f0f2ff;
  color: #667eea;
  border: 1px solid #667eea;
  border-radius: 6px;
  cursor: pointer;
  font-size: 0.8rem;
  font-weight: 500;
  transition: all 0.2s;
}

.btn-copy:hover {
  background: #667eea;
  color: white;
}

.btn-refuse {
  margin-left: 0.4rem;
  padding: 0.3rem 0.8rem;
  background: #fff;
  color: #c0392b;
  border: 1px solid #c0392b;
  border-radius: 6px;
  cursor: pointer;
  font-size: 0.8rem;
  font-weight: 500;
  transition: all 0.2s;
}

.btn-refuse:hover {
  background: #c0392b;
  color: white;
}

.refused-author {
  margin-left: 0.5rem;
  color: #888;
  font-size: 0.85rem;
}

.btn-ignore {
  margin-left: 0.4rem;
  padding: 0.3rem 0.8rem;
  background: white;
  color: #888;
  border: 1px solid #ccc;
  border-radius: 6px;
  cursor: pointer;
  font-size: 0.8rem;
  font-weight: 500;
}

.btn-ignore:hover {
  background: #f0f0f0;
  color: #555;
}

.btn-ignore-tag {
  margin-left: 0.4rem;
  padding: 0 0.25rem;
  background: none;
  border: none;
  border-left: 1px solid currentColor;
  color: #856404;
  cursor: pointer;
  font-size: 0.75rem;
  text-decoration: underline;
  line-height: 1;
}

.legend-chip {
  display: inline-block;
  vertical-align: baseline;
}

.btn-ignore-tag:hover {
  color: #c0392b;
}

/* Statistics */
.statistics-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 1rem;
  margin-bottom: 1.5rem;
}

.stat-card {
  background: #f8f9fa;
  border-radius: 8px;
  padding: 1rem;
  text-align: center;
  border: 1px solid #e0e0e0;
}

.stat-card-clickable {
  cursor: pointer;
  transition: all 0.2s;
}

.stat-card-clickable:hover {
  background: #f0f2ff;
  border-color: #667eea;
  transform: translateY(-2px);
  box-shadow: 0 4px 12px rgba(102, 126, 234, 0.15);
}

.stat-value {
  font-size: 1.8rem;
  font-weight: 700;
  color: #667eea;
}

.stat-label {
  font-size: 0.85rem;
  color: #888;
  margin-top: 0.25rem;
}

/* Loading state */
.loading-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 1rem;
  padding: 3rem;
  color: #888;
}

.loading-spinner {
  width: 40px;
  height: 40px;
  border: 3px solid #e0e0e0;
  border-top-color: #667eea;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

/* Error state */
.error-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 1rem;
  padding: 3rem;
  color: #e74c3c;
}

.error-icon {
  font-size: 2rem;
}

.btn-secondary {
  padding: 0.5rem 1.5rem;
  background: #f0f0f0;
  border: 1px solid #ddd;
  border-radius: 8px;
  cursor: pointer;
  font-size: 0.9rem;
  color: #555;
}

.btn-secondary:hover {
  background: #e0e0e0;
}

/* Responsive */
@media (max-width: 768px) {
  .calibre-ecarts-page {
    padding: 0 1rem 1rem;
  }

  .ecarts-header {
    flex-direction: column;
    gap: 0.5rem;
    align-items: flex-start;
  }

  .ecarts-table th,
  .ecarts-table td {
    padding: 0.4rem 0.5rem;
    font-size: 0.85rem;
  }

  .statistics-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}

/* Fraîcheur Calibre */
.calibre-freshness {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 0.5rem;
  margin-bottom: 1rem;
  color: #555;
  font-size: 0.9rem;
}

.freshness-label {
  font-weight: 600;
}

.calibre-freshness .stale {
  color: #e67e22;
  font-weight: 600;
}

.freshness-hint {
  color: #888;
  font-style: italic;
}

/* Gestes d'une ligne : une pile de boutons de même largeur, libellés en toutes lettres */
.btn-copy,
.btn-refuse,
.btn-ignore {
  display: block;
  width: 100%;
  margin: 0 0 0.35rem 0;
  text-align: left;
}

.section-help {
  margin: 0 0 0.75rem 0;
  color: #666;
  font-size: 0.85rem;
}

/* Pendant l'enregistrement d'un geste : la page est figée et grisée, une bannière l'indique */
.geste-en-cours .ecart-section,
.geste-en-cours .statistics-grid {
  pointer-events: none;
  opacity: 0.55;
}

.geste-banner {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  margin-bottom: 1rem;
  padding: 0.6rem 1rem;
  background: #f0f2ff;
  color: #667eea;
  border: 1px solid #667eea;
  border-radius: 6px;
  font-weight: 500;
}

.geste-spinner {
  width: 1rem;
  height: 1rem;
  border-width: 2px;
}
</style>
