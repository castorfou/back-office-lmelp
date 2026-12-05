/**
 * Barre fixe de la transcription (Issue #472) : la piste est toute la transcription, la
 * poignée la partie visible, les traits les Mots repères du Passage sélectionné.
 */
import { describe, it, expect, afterEach, vi } from 'vitest';
import { mount } from '@vue/test-utils';
import BarreTranscription from '../BarreTranscription.vue';

// jsdom ne fait pas de mise en page : on fixe les mesures à la main
// transcription de 4000 px vue par 1000 px, piste de 500 px
function monter(positions = []) {
  const cible = document.createElement('div');
  Object.defineProperty(cible, 'scrollHeight', { value: 4000, configurable: true });
  Object.defineProperty(cible, 'clientHeight', { value: 1000, configurable: true });
  vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(500);
  const barre = mount(BarreTranscription, {
    props: { cible, positions, couleur: '#1e88e5' },
    attachTo: document.body,
  });
  return { barre, cible };
}

const piste = (barre) => barre.find('[data-test="barre-transcription"]');
const poignee = (barre) => barre.find('[data-test="poignee-barre"]');

describe('BarreTranscription', () => {
  afterEach(() => {
    vi.restoreAllMocks();
    document.body.innerHTML = '';
  });

  it('pose la poignée sur la partie visible de la transcription', async () => {
    const { barre, cible } = monter();
    cible.scrollTop = 2000;
    cible.dispatchEvent(new Event('scroll'));
    await barre.vm.$nextTick();

    expect(poignee(barre).attributes('style')).toContain('top: 250px');
    expect(poignee(barre).attributes('style')).toContain('height: 125px');
  });

  it('dessine un trait de la couleur du Passage par groupe de Mots repères voisins', async () => {
    const { barre } = monter([2000, 2010, 2020, 3000]);
    await barre.vm.$nextTick();

    const traits = barre.findAll('[data-test="trait-repere"]');
    expect(traits.map((t) => t.attributes('style'))).toEqual([
      expect.stringContaining('top: 250px'),
      expect.stringContaining('top: 375px'),
    ]);
    expect(traits[0].attributes('style')).toContain('background: rgb(30, 136, 229)');
  });

  it('saute à l\'endroit cliqué sur la piste', async () => {
    const { barre, cible } = monter();
    vi.spyOn(piste(barre).element, 'getBoundingClientRect').mockReturnValue({ top: 100 });

    await piste(barre).trigger('pointerdown', { clientY: 350 });

    // 250 px de piste = milieu de la transcription, fenêtre centrée
    expect(cible.scrollTop).toBe(1500);
  });

  it('fait défiler le texte quand on glisse la poignée', async () => {
    const { barre, cible } = monter();

    await poignee(barre).trigger('pointerdown', { clientY: 10 });
    window.dispatchEvent(new MouseEvent('pointermove', { clientY: 60 }));
    window.dispatchEvent(new MouseEvent('pointerup'));

    // 50 px de piste = 400 px de transcription
    expect(cible.scrollTop).toBe(400);
  });

  it('ne bouge plus une fois la poignée lâchée', async () => {
    const { barre, cible } = monter();

    await poignee(barre).trigger('pointerdown', { clientY: 10 });
    window.dispatchEvent(new MouseEvent('pointerup'));
    window.dispatchEvent(new MouseEvent('pointermove', { clientY: 200 }));

    expect(cible.scrollTop).toBe(0);
  });
});
