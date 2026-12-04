/**
 * Fiche émission : les Passages de l'émission sont chargés et donnés au
 * tableau des avis, qui met un rond d'écoute devant chaque titre (Issue #427).
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import { createRouter, createMemoryHistory } from 'vue-router';
import Emissions from '../Emissions.vue';
import AvisTable from '../../components/AvisTable.vue';
import { emissionsService, avisService, passagesService } from '@/services/api';

vi.mock('@/services/api', () => ({
  emissionsService: { getAllEmissions: vi.fn(), getEmissionByDate: vi.fn() },
  avisService: { getAvisByEmission: vi.fn(), extractAvis: vi.fn() },
  episodeService: { fetchEpisodePageUrl: vi.fn() },
  passagesService: { getPassagesEpisode: vi.fn() },
}));

const PASSAGES = {
  a_des_segments: true,
  passages: [{
    id: 'p1', titre: 'Le Fondateur', auteur: 'Giuliano da Empoli', livre_id: 'l1',
    episode_id: 'e1', date: '2026-11-15', debut_ms: 447000, fin_ms: 813000, origine: 'auto',
  }],
  sans_passage: [],
};

async function monterLaFiche() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/emissions/:date?', name: 'emissions', component: Emissions }],
  });
  router.push('/emissions/20261115');
  await router.isReady();
  const fiche = mount(Emissions, {
    global: { plugins: [router], stubs: { Navigation: { template: '<div />' } } },
  });
  await flushPromises();
  return fiche;
}

describe('Emissions.vue - écoute des Passages', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    emissionsService.getAllEmissions.mockResolvedValue([
      { id: 'm1', date: '2026-11-15T09:12:40', badge_status: 'perfect', episode: { titre: 'Le Masque' } },
    ]);
    emissionsService.getEmissionByDate.mockResolvedValue({
      emission: { id: 'm1', date: '2026-11-15T09:12:40', episode_id: 'e1' },
      episode: { titre: 'Le Masque', date: '2026-11-15T09:12:40', episode_page_url: 'https://x' },
      summary: '## 1. LIVRES DISCUTÉS AU PROGRAMME',
    });
    avisService.getAvisByEmission.mockResolvedValue({
      avis: [{
        id: 'a1', section: 'programme', livre_oid: 'l1', livre_titre: 'Le Fondateur',
        livre_titre_extrait: 'Le Fondateur', auteur_nom_extrait: 'Giuliano da Empoli',
        critique_nom_extrait: 'Arnaud Viviant', note: 8,
      }],
      matching_stats: null,
    });
  });

  it("charge les Passages de l'épisode et les donne au tableau des avis", async () => {
    passagesService.getPassagesEpisode.mockResolvedValue(PASSAGES);

    const fiche = await monterLaFiche();

    expect(passagesService.getPassagesEpisode).toHaveBeenCalledWith('e1');
    expect(fiche.findComponent(AvisTable).props('passages')).toEqual(PASSAGES);
    expect(fiche.find('button[aria-label="Écouter le Passage"]').exists()).toBe(true);
  });

  it('garde le tableau des avis, sans rond, quand les Passages ne se chargent pas', async () => {
    passagesService.getPassagesEpisode.mockRejectedValue(new Error('réseau'));

    const fiche = await monterLaFiche();

    expect(fiche.findComponent(AvisTable).exists()).toBe(true);
    expect(fiche.find('.passage-rond').exists()).toBe(false);
  });

  it("dit « validés » quand tous les Passages le sont, sans lien", async () => {
    passagesService.getPassagesEpisode.mockResolvedValue({ ...PASSAGES, valide: true });
    const fiche = await monterLaFiche();
    expect(fiche.find('[data-test="passages-valides"]').exists()).toBe(true);
    expect(fiche.find('[data-test="passages-non-valides"]').exists()).toBe(false);
  });

  it("propose de corriger l'émission quand ses Passages ne sont pas validés", async () => {
    passagesService.getPassagesEpisode.mockResolvedValue({ ...PASSAGES, valide: false });
    const fiche = await monterLaFiche();
    const lien = fiche.find('[data-test="passages-non-valides"]');
    expect(lien.exists()).toBe(true);
    expect(lien.attributes('href')).toBe('/correction-passages?episode=e1');
  });

  it("envoie vers la transcription PGX quand l'émission n'a pas de Segments (🔴)", async () => {
    passagesService.getPassagesEpisode.mockResolvedValue({
      a_des_segments: false, valide: false, passages: [], sans_passage: [],
    });
    const fiche = await monterLaFiche();
    const lien = fiche.find('[data-test="passages-sans-segments"]');
    expect(lien.exists()).toBe(true);
    expect(lien.attributes('href')).toBe('/transcription-pgx');
    expect(lien.text()).toMatch(/transcri/i);
    expect(fiche.find('[data-test="passages-non-valides"]').exists()).toBe(false);
    expect(fiche.find('[data-test="passages-valides"]').exists()).toBe(false);
  });
});
