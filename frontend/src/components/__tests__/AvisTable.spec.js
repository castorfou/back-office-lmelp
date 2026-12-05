import { describe, it, expect } from 'vitest';
import { mount } from '@vue/test-utils';
import { createRouter, createMemoryHistory } from 'vue-router';
import AvisTable from '../AvisTable.vue';

describe('AvisTable.vue', () => {
  let router;

  const createWrapper = (props = {}) => {
    router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/', component: { template: '<div>Home</div>' } },
        { path: '/livre/:id', component: { template: '<div>Livre</div>' } },
        { path: '/critique/:id', component: { template: '<div>Critique</div>' } },
        { path: '/auteur/:id', component: { template: '<div>Auteur</div>' } },
      ],
    });

    return mount(AvisTable, {
      global: { plugins: [router] },
      props: {
        avis: [],
        ...props,
      },
    });
  };

  describe('Groupement des livres au programme', () => {
    it('should group avis by livre_oid when available (same book, different extracted titles)', async () => {
      /**
       * TDD RED: Ce test vérifie que les avis avec le même livre_oid sont groupés ensemble,
       * même si les titres extraits sont différents (ex: "4 jours" vs "Quatre jours").
       *
       * Scénario réel: L'épisode du 7 décembre 2025 contient le livre "4 jours sans ma mère"
       * mais le summary markdown utilise parfois "Quatre jours sans ma mère".
       * Les deux variantes ont été matchées en Phase 1 au même livre MongoDB.
       */
      const mockAvis = [
        {
          id: '1',
          section: 'programme',
          livre_oid: 'livre123',
          livre_titre_extrait: '4 jours sans ma mère',
          livre_titre: '4 jours sans ma mère',
          auteur_nom_extrait: 'Ramsès Kefi',
          auteur_oid: 'auteur123',
          editeur_extrait: 'Seuil',
          critique_nom_extrait: 'Bernard Poirette',
          critique_oid: 'critique1',
          commentaire: 'Enthousiasmé, bonheur indicible',
          note: 9,
        },
        {
          id: '2',
          section: 'programme',
          livre_oid: 'livre123', // Même livre_oid!
          livre_titre_extrait: 'Quatre jours sans ma mère', // Titre différent
          livre_titre: '4 jours sans ma mère',
          auteur_nom_extrait: 'Ramsès Kefi',
          auteur_oid: 'auteur123',
          editeur_extrait: 'Seuil',
          critique_nom_extrait: 'Patricia Martin',
          critique_oid: 'critique2',
          commentaire: 'Très beau roman',
          note: 8,
        },
        {
          id: '3',
          section: 'programme',
          livre_oid: 'livre456', // Autre livre
          livre_titre_extrait: 'Autre livre',
          livre_titre: 'Autre livre',
          auteur_nom_extrait: 'Autre Auteur',
          auteur_oid: 'auteur456',
          editeur_extrait: 'Gallimard',
          critique_nom_extrait: 'Bernard Poirette',
          critique_oid: 'critique1',
          commentaire: 'Très bien',
          note: 7,
        },
      ];

      const wrapper = createWrapper({ avis: mockAvis });
      await wrapper.vm.$nextTick();

      // Vérifier qu'on a bien 2 livres (pas 3!)
      const livresRows = wrapper.findAll('tbody tr');
      expect(livresRows.length).toBe(2);

      // Le premier livre devrait avoir 2 avis regroupés
      const firstLivreAvis = wrapper.findAll('tbody tr').at(0).findAll('.avis-item');
      expect(firstLivreAvis.length).toBe(2);
    });

    it('should use titre_extrait as key when livre_oid is null (unresolved)', async () => {
      /**
       * TDD: Les avis non résolus (livre_oid = null) doivent être groupés par titre.
       */
      const mockAvis = [
        {
          id: '1',
          section: 'programme',
          livre_oid: null, // Non résolu
          livre_titre_extrait: 'Livre Inconnu',
          auteur_nom_extrait: 'Auteur Inconnu',
          editeur_extrait: 'Éditeur',
          critique_nom_extrait: 'Critique 1',
          critique_oid: 'critique1',
          commentaire: 'Avis 1',
          note: 7,
        },
        {
          id: '2',
          section: 'programme',
          livre_oid: null, // Non résolu aussi
          livre_titre_extrait: 'Livre Inconnu', // Même titre
          auteur_nom_extrait: 'Auteur Inconnu',
          editeur_extrait: 'Éditeur',
          critique_nom_extrait: 'Critique 2',
          critique_oid: 'critique2',
          commentaire: 'Avis 2',
          note: 8,
        },
      ];

      const wrapper = createWrapper({ avis: mockAvis });
      await wrapper.vm.$nextTick();

      // Devrait y avoir 1 seul livre (groupé par titre)
      const livresRows = wrapper.findAll('tbody tr');
      expect(livresRows.length).toBe(1);

      // Avec 2 avis
      const avisItems = wrapper.findAll('.avis-item');
      expect(avisItems.length).toBe(2);
    });

    it('should display official title when available instead of extracted title', async () => {
      /**
       * TDD: Quand livre_titre est disponible, l'afficher à la place de livre_titre_extrait.
       */
      const mockAvis = [
        {
          id: '1',
          section: 'programme',
          livre_oid: 'livre123',
          livre_titre_extrait: 'Quatre jours sans ma mère', // Titre extrait
          livre_titre: '4 jours sans ma mère', // Titre officiel MongoDB
          auteur_nom_extrait: 'Ramsès Kefi',
          auteur_oid: 'auteur123',
          editeur_extrait: 'Seuil',
          critique_nom_extrait: 'Bernard Poirette',
          critique_oid: 'critique1',
          commentaire: 'Très bien',
          note: 9,
        },
      ];

      const wrapper = createWrapper({ avis: mockAvis });
      await wrapper.vm.$nextTick();

      // Vérifier que le titre officiel est affiché
      const titreCell = wrapper.find('.titre-cell');
      expect(titreCell.text()).toContain('4 jours sans ma mère');
      expect(titreCell.text()).not.toContain('Quatre jours');
    });

    it('should display official critique name when available instead of extracted name', async () => {
      /**
       * Bug réel: épisode 13/08/2017 - Jean-Louis Ezine.
       * Le LLM transcrit "Jean-Louis Ezine" comme "Jean-Louis" (prénom seul).
       * Le backend enrichit avec critique_nom = "Jean-Louis Ezine" (nom officiel),
       * mais le frontend affiche toujours critique_nom_extrait = "Jean-Louis".
       */
      const mockAvis = [
        {
          id: '1',
          section: 'programme',
          livre_oid: 'livre123',
          livre_titre_extrait: 'Entre eux',
          livre_titre: 'Entre eux',
          auteur_nom_extrait: 'Richard Ford',
          auteur_oid: 'auteur123',
          editeur_extrait: 'Editions de l\'Olivier',
          critique_nom_extrait: 'Jean-Louis', // Variante LLM (incomplète)
          critique_nom: 'Jean-Louis Ezine', // Nom officiel enrichi par le backend
          critique_oid: 'critique789',
          commentaire: 'Beau livre',
          note: 9,
        },
      ];

      const wrapper = createWrapper({ avis: mockAvis });
      await wrapper.vm.$nextTick();

      // Vérifier que le nom officiel est affiché (pas la variante)
      const critiqueLink = wrapper.find('.critique-link');
      expect(critiqueLink.text()).toBe('Jean-Louis Ezine');
      expect(critiqueLink.text()).not.toBe('Jean-Louis');
    });

    it('should display extracted critique name when no official name available', async () => {
      /**
       * Quand critique_nom n'est pas fourni (critique non résolu ou pas enrichi),
       * on doit afficher critique_nom_extrait comme fallback.
       */
      const mockAvis = [
        {
          id: '1',
          section: 'programme',
          livre_oid: 'livre123',
          livre_titre_extrait: 'Entre eux',
          livre_titre: 'Entre eux',
          auteur_nom_extrait: 'Richard Ford',
          auteur_oid: 'auteur123',
          editeur_extrait: 'Editions de l\'Olivier',
          critique_nom_extrait: 'Jean-Louisine', // Variante LLM
          // Pas de critique_nom (non résolu)
          critique_oid: null,
          commentaire: 'Beau livre',
          note: 9,
        },
      ];

      const wrapper = createWrapper({ avis: mockAvis });
      await wrapper.vm.$nextTick();

      // Vérifier que le nom extrait est affiché avec le warning
      const unresolvedSpan = wrapper.find('.unresolved');
      expect(unresolvedSpan.text()).toContain('Jean-Louisine');
    });
  });

  describe('Éditeur des coups de cœur (Issue #404)', () => {
    const coupDeCoeur = (overrides = {}) => ({
      id: 'avis-cdc',
      section: 'coup_de_coeur',
      livre_oid: 'livre-1',
      livre_titre: 'Conférence, n°40',
      livre_titre_extrait: 'Conférence, n°40',
      auteur_nom_extrait: 'Revue Conférence',
      editeur_extrait: 'Revue Conférence',
      critique_nom_extrait: 'Michel Crépu',
      commentaire: 'Plus belle revue, discrète',
      note: 8,
      ...overrides,
    });

    it('should display the official publisher of the book, not the extracted one', async () => {
      const wrapper = createWrapper({ avis: [coupDeCoeur({ editeur: 'Conférence' })] });
      await router.isReady();

      expect(wrapper.find('.editeur-cell').text()).toBe('Conférence');
    });

    it('should fall back to the extracted publisher when the book has none', async () => {
      const wrapper = createWrapper({ avis: [coupDeCoeur({ livre_oid: null })] });
      await router.isReady();

      expect(wrapper.find('.editeur-cell').text()).toBe('Revue Conférence');
    });
  });
});

describe('AvisTable.vue — écoute des Passages', () => {
  const monter = (passages) => {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/', component: { template: '<div />' } },
        { path: '/livre/:id', component: { template: '<div />' } },
        { path: '/critique/:id', component: { template: '<div />' } },
        { path: '/auteur/:id', component: { template: '<div />' } },
      ],
    });
    return mount(AvisTable, {
      global: { plugins: [router] },
      props: {
        passages,
        avis: [
          {
            id: '1', section: 'programme', livre_oid: 'l1', livre_titre: 'Le Fondateur',
            livre_titre_extrait: 'Le Fondateur', auteur_nom_extrait: 'Giuliano da Empoli',
            critique_nom_extrait: 'Arnaud Viviant', note: 8,
          },
          {
            id: '2', section: 'coup_de_coeur', livre_oid: null,
            livre_titre_extrait: 'Vivre après', auteur_nom_extrait: 'Jérôme Garcin',
            critique_nom_extrait: 'Arnaud Viviant', note: 9,
          },
        ],
      },
    });
  };

  it("met un rond d'écoute devant le titre d'un livre qui a un Passage", () => {
    const table = monter({
      a_des_segments: true,
      passages: [{
        id: 'p1', titre: 'Le Fondateur', auteur: 'Giuliano da Empoli', livre_id: 'l1',
        debut_ms: 447000, fin_ms: 813000, episode_id: 'e1', date: '2026-11-15',
      }],
      sans_passage: [{ titre: 'Vivre après', raison: 'non_repere' }],
    });

    const ligne = table.findAll('tr').find((tr) => tr.text().includes('Le Fondateur'));
    expect(ligne.find('button[aria-label="Écouter le Passage"]').exists()).toBe(true);
  });

  it("dit pourquoi un livre n'a pas de Passage", () => {
    const table = monter({
      a_des_segments: true,
      passages: [],
      sans_passage: [{ titre: 'Vivre après', raison: 'supprime' }],
    });

    const ligne = table.findAll('tr').find((tr) => tr.text().includes('Vivre après'));
    expect(ligne.find('.passage-absent').attributes('title')).toMatch(/retiré/);
  });

  it("donne à chaque critique son Passage quand un livre en a deux (#469)", async () => {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/', component: { template: '<div />' } },
        { path: '/livre/:id', component: { template: '<div />' } }],
    });
    const table = mount(AvisTable, {
      global: { plugins: [router] },
      props: {
        passages: {
          a_des_segments: true,
          passages: [
            { id: 'po', titre: 'Electrochocs', livre_id: 'l5', critique: 'Olivia de Lamberterie',
              debut_ms: 3120320, fin_ms: 3195040, episode_id: 'e1', date: '2012-03-25' },
            { id: 'pm', titre: 'Electrochocs', livre_id: 'l5', critique: 'Michel Crépu',
              debut_ms: 3213000, fin_ms: 3241160, episode_id: 'e1', date: '2012-03-25' },
          ],
          sans_passage: [],
        },
        avis: [
          { id: '1', section: 'coup_de_coeur', livre_oid: 'l5', livre_titre: 'Electrochocs',
            livre_titre_extrait: 'Electrochocs', auteur_nom_extrait: 'Martine de Rabaudy',
            critique_nom_extrait: 'Olivia de Lamberterie', note: 9 },
          { id: '2', section: 'coup_de_coeur', livre_oid: 'l5', livre_titre: 'Electrochocs',
            livre_titre_extrait: 'Electrochoc', auteur_nom_extrait: 'Martine de Rabaudy',
            critique_nom_extrait: 'Michel Crépu', note: 9 },
        ],
      },
    });

    const boutons = table.findAll('button[aria-label="Écouter le Passage"]');
    expect(boutons).toHaveLength(2);
    const durees = boutons.map((b) => b.attributes('title') || '');
    expect(durees[0]).not.toBe(durees[1]);
  });

  it("retrouve la raison par le livre quand son titre a été corrigé à la validation", () => {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/', component: { template: '<div />' } },
        { path: '/livre/:id', component: { template: '<div />' } }],
    });
    const table = mount(AvisTable, {
      global: { plugins: [router] },
      props: {
        passages: {
          a_des_segments: true,
          passages: [],
          // titre du résumé, différent du titre validé affiché
          sans_passage: [{ titre: 'Quiche ta', livre_id: 'l9', raison: 'supprime' }],
        },
        avis: [{
          id: '9', section: 'coup_de_coeur', livre_oid: 'l9', livre_titre: 'Kichta',
          livre_titre_extrait: 'Kichta', auteur_nom_extrait: 'Nicolas Laquerrière',
          critique_nom_extrait: 'Laurent Chalumeau', note: 9,
        }],
      },
    });

    expect(table.find('.passage-absent').attributes('title')).toMatch(/retiré/);
  });

  it("n'affiche aucun rond sans information sur les Passages", () => {
    const table = monter(null);

    expect(table.find('.passage-rond').exists()).toBe(false);
  });
});
