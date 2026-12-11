/**
 * Le bouton « Valider les Passages » rebondit au moment où il devient actif (Issue #492).
 */
import { describe, it, expect, afterEach } from 'vitest';
import { mount, flushPromises } from '@vue/test-utils';
import BoutonValidation from '../BoutonValidation.vue';
import { charger, actualiser, fermer } from '@/services/correctionPassages';
import {
  EPISODE_ID, PASSAGE_A, PASSAGE_B, PASSAGE_C, etatEmission, sansSegments,
} from '@/views/__tests__/fixtures/correctionPassages';

// chaque livre traité (relié à sa fiche) et chaque Passage figé : l'émission est validable
const TOUS_FIGES = [PASSAGE_A, PASSAGE_B, { ...PASSAGE_C, livre_id: 'l-pc' }].map((p) => ({ ...p, fige: true }));
const UN_A_FIGER = [TOUS_FIGES[0], TOUS_FIGES[1], { ...TOUS_FIGES[2], fige: false }];

const emission = (passages, extra = {}) => etatEmission({ passages, sans_passage: [], ...extra });

let bouton;

async function monter(passages, extra) {
  charger(EPISODE_ID, emission(passages, extra));
  bouton = mount(BoutonValidation);
  await flushPromises();
}

/** Ce que renvoie le serveur après une correction. */
async function corriger(passages, extra) {
  actualiser(EPISODE_ID, sansSegments(emission(passages, extra)));
  await flushPromises();
}

const valider = () => bouton.find('[data-test="valider"]');
const rebondit = () => valider().classes().includes('rebond');

describe('BoutonValidation : rebond quand il devient actif', () => {
  afterEach(() => {
    bouton.unmount();
    fermer();
  });

  it('rebondit quand le dernier Passage est figé', async () => {
    await monter(UN_A_FIGER);
    expect(rebondit()).toBe(false);

    await corriger(TOUS_FIGES);

    expect(valider().element.disabled).toBe(false);
    expect(rebondit()).toBe(true);
  });

  it('rebondit à nouveau quand on défige puis refige', async () => {
    await monter(UN_A_FIGER);
    await corriger(TOUS_FIGES);
    await valider().trigger('animationend');
    expect(rebondit()).toBe(false);

    await corriger(UN_A_FIGER);
    await corriger(TOUS_FIGES);

    expect(rebondit()).toBe(true);
  });

  it('rebondit quand le dernier livre sans fiche est traité alors que tout est figé', async () => {
    await monter([TOUS_FIGES[0], TOUS_FIGES[1], { ...TOUS_FIGES[2], livre_id: null }]);

    await corriger(TOUS_FIGES);

    expect(rebondit()).toBe(true);
  });

  it("ne rebondit pas à l'ouverture d'une émission déjà prête", async () => {
    await monter(TOUS_FIGES);

    expect(rebondit()).toBe(false);
  });

  it('ne rebondit pas en passant à une autre émission déjà prête', async () => {
    await monter(UN_A_FIGER);

    charger('autre-episode', emission(TOUS_FIGES));
    await flushPromises();

    expect(rebondit()).toBe(false);
  });

  it("ne rebondit pas quand on annule une validation", async () => {
    await monter(TOUS_FIGES, { valide: true });

    await corriger(TOUS_FIGES, { valide: false });

    expect(rebondit()).toBe(false);
  });
});
