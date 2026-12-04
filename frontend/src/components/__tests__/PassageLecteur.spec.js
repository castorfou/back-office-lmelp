/**
 * Rond ▶ devant le titre d'un livre et lecteur fixé en bas de page
 * (Issue #427, variante B du prototype #418).
 */
import { describe, it, expect, beforeEach, vi } from 'vitest';
import { mount } from '@vue/test-utils';
import { createRouter, createMemoryHistory } from 'vue-router';
import PassageBouton from '../PassageBouton.vue';
import PassageDock from '../PassageDock.vue';
import {
  lecteur, brancherAudio, arreter, jouer, verifierFin,
} from '../../services/lecteurPassages.js';

const FONDATEUR = {
  id: 'p1', titre: 'Le Fondateur', auteur: 'Giuliano da Empoli', livre_id: 'l1',
  debut_ms: 447000, fin_ms: 813000, episode_id: 'e1', date: '2026-11-15',
};
const PARADISI = {
  id: 'p2', titre: 'Paradisi Gloria', auteur: 'Philippe Vasset', livre_id: null,
  debut_ms: 813000, fin_ms: 1159000, episode_id: 'e1', date: '2026-11-15',
};

function fauxAudio() {
  return {
    src: '', currentTime: 0, readyState: 4,
    play: vi.fn(() => Promise.resolve()), pause: vi.fn(), load: vi.fn(),
    addEventListener: () => {},
  };
}

function monter(composant, props = {}) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { template: '<div />' } },
      { path: '/livre/:id', component: { template: '<div />' } },
      { path: '/emissions/:date', component: { template: '<div />' } },
    ],
  });
  return mount(composant, { props, global: { plugins: [router] } });
}

let audio;
beforeEach(() => {
  vi.resetAllMocks();
  audio = fauxAudio();
  brancherAudio(audio);
  arreter();
});

describe('PassageBouton', () => {
  it("lit le Passage du livre d'un clic", async () => {
    const bouton = monter(PassageBouton, { passage: FONDATEUR, liste: [FONDATEUR, PARADISI] });

    await bouton.find('button').trigger('click');

    expect(lecteur.passage).toEqual(FONDATEUR);
    expect(audio.src).toContain('/api/episodes/e1/audio');
  });

  it('montre la pause pendant la lecture de son Passage', async () => {
    const bouton = monter(PassageBouton, { passage: FONDATEUR, liste: [] });

    await jouer(FONDATEUR, []);
    await bouton.vm.$nextTick();

    expect(bouton.find('button').attributes('aria-label')).toBe('Pause');
  });

  it('se remplit d\'or quand le Passage est vérifié (Issue #446)', () => {
    const verifie = monter(PassageBouton, { passage: { ...FONDATEUR, verifie: true } });
    const normal = monter(PassageBouton, { passage: { ...FONDATEUR, verifie: false } });

    expect(verifie.find('button').classes()).toContain('verifie');
    expect(verifie.find('button').attributes('title')).toMatch(/Passage vérifié/);
    expect(normal.find('button').classes()).not.toContain('verifie');
    expect(normal.find('button').attributes('title')).not.toMatch(/vérifié/);
  });

  describe('livre présenté dans plusieurs émissions (Issue #464)', () => {
    const RECENT = { ...FONDATEUR, id: 'p3', episode_id: 'e2', date: '2026-11-22' };

    it('lance le premier Passage avec tous ceux du livre à la suite', async () => {
      const bouton = monter(PassageBouton, { passagesLivre: [FONDATEUR, RECENT] });

      await bouton.find('button').trigger('click');

      expect(lecteur.passage).toEqual(FONDATEUR);
      expect(lecteur.liste).toEqual([FONDATEUR, RECENT]);
    });

    it('indique le nombre de Passages quand il y en a plusieurs', () => {
      const plusieurs = monter(PassageBouton, { passagesLivre: [FONDATEUR, RECENT] });
      const un = monter(PassageBouton, { passagesLivre: [FONDATEUR] });

      expect(plusieurs.find('button').attributes('title')).toMatch(/2 Passages/);
      expect(un.find('button').attributes('title')).not.toMatch(/Passages/);
    });

    it("n'est doré que si tous les Passages sont vérifiés", () => {
      const tous = monter(PassageBouton, {
        passagesLivre: [{ ...FONDATEUR, verifie: true }, { ...RECENT, verifie: true }],
      });
      const un_seul = monter(PassageBouton, {
        passagesLivre: [{ ...FONDATEUR, verifie: true }, { ...RECENT, verifie: false }],
      });

      expect(tous.find('button').classes()).toContain('verifie');
      expect(un_seul.find('button').classes()).not.toContain('verifie');
    });

    it("n'affiche rien quand le livre n'a aucun Passage", () => {
      const bouton = monter(PassageBouton, { passagesLivre: [] });

      expect(bouton.find('button').exists()).toBe(false);
      expect(bouton.find('.passage-absent').exists()).toBe(false);
    });
  });

  it("dit pourquoi un livre n'a pas de Passage", () => {
    const bouton = monter(PassageBouton, { passage: null, raison: 'pas_de_segments' });

    expect(bouton.find('button').exists()).toBe(false);
    expect(bouton.find('.passage-absent').attributes('title')).toMatch(
      /pas de transcription horodatée/,
    );
  });
});

describe('PassageDock', () => {
  it("n'apparaît pas sans Passage en cours", () => {
    expect(monter(PassageDock).find('.passage-dock').exists()).toBe(false);
  });

  it('ne propose pas de signaler un Passage vérifié (Issue #446)', async () => {
    const dock = monter(PassageDock);

    await jouer({ ...FONDATEUR, verifie: true }, []);
    await dock.vm.$nextTick();

    expect(dock.find('.sig-btn').exists()).toBe(false);
    expect(dock.find('.dock-verifie').text()).toContain('Passage vérifié');
  });

  it('propose de signaler un Passage non vérifié', async () => {
    const dock = monter(PassageDock);

    await jouer({ ...FONDATEUR, verifie: false }, []);
    await dock.vm.$nextTick();

    expect(dock.find('.sig-btn').exists()).toBe(true);
    expect(dock.find('.dock-verifie').exists()).toBe(false);
  });

  it("montre le livre, son auteur et l'émission du Passage en cours", async () => {
    const dock = monter(PassageDock);

    await jouer(FONDATEUR, []);
    await dock.vm.$nextTick();

    expect(dock.text()).toContain('Le Fondateur');
    expect(dock.text()).toContain('Giuliano da Empoli');
    expect(dock.find('a[href="/livre/l1"]').exists()).toBe(true);
    expect(dock.find('a[href="/emissions/20261115"]').exists()).toBe(true);
  });

  it('propose le Passage suivant à la fin, et le lit', async () => {
    const dock = monter(PassageDock);
    await jouer(FONDATEUR, [FONDATEUR, PARADISI]);
    audio.currentTime = 814;
    verifierFin();
    await dock.vm.$nextTick();

    expect(dock.text()).toContain('Fin du passage');
    const suivant = dock.findAll('button').find((b) => b.text().includes('Paradisi Gloria'));
    await suivant.trigger('click');

    expect(lecteur.passage).toEqual(PARADISI);
  });

  it("dit qu'il n'y a plus de Passage après le dernier de l'émission", async () => {
    const dock = monter(PassageDock);
    await jouer(PARADISI, [FONDATEUR, PARADISI]);
    audio.currentTime = 1160;
    verifierFin();
    await dock.vm.$nextTick();

    expect(dock.text()).toContain("dernier passage de l'émission");
  });

  it("dit qu'il n'y a plus de Passage après le dernier de ce livre", async () => {
    const dock = monter(PassageDock);
    const autreEmission = { ...PARADISI, id: 'p3', episode_id: 'e2', date: '2026-10-04' };
    await jouer(autreEmission, [FONDATEUR, autreEmission]);
    audio.currentTime = 1160;
    verifierFin();
    await dock.vm.$nextTick();

    expect(dock.text()).toContain('dernier passage de ce livre');
  });

  it('se ferme et arrête la lecture', async () => {
    const dock = monter(PassageDock);
    await jouer(FONDATEUR, []);
    await dock.vm.$nextTick();

    await dock.find('[aria-label="Fermer le lecteur"]').trigger('click');

    expect(lecteur.passage).toBeNull();
    expect(dock.find('.passage-dock').exists()).toBe(false);
  });
});
