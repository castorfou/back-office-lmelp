<template>
  <!--
    Barre fixe de la transcription (Issue #472) : la piste représente toute la transcription,
    la poignée la partie visible (on la glisse, ou on clique la piste pour y sauter), et les
    traits colorés les Mots repères du Passage sélectionné.
  -->
  <div class="barre" ref="piste" data-test="barre-transcription" @pointerdown="sauter">
    <span v-for="y in traits" :key="y" class="trait" data-test="trait-repere"
      :style="{ top: y + 'px', background: couleur }"></span>
    <div class="poignee" data-test="poignee-barre" :style="{ top: poignee.top + 'px', height: poignee.hauteur + 'px' }"
      @pointerdown.stop.prevent="saisir"></div>
  </div>
</template>

<script>
import { poignee, scrollDepuis, reperesSurPiste } from '../../utils/barreTranscription.js';

export default {
  name: 'BarreTranscription',
  props: {
    // l'élément qui défile (la transcription)
    cible: { type: Object, default: null },
    // position (px, dans la transcription) de chaque Mot repère surligné
    positions: { type: Array, default: () => [] },
    couleur: { type: String, default: null },
  },
  data: () => ({ scrollTop: 0, scrollHeight: 0, clientHeight: 0, hauteurPiste: 0 }),
  computed: {
    mesures() {
      return { scrollTop: this.scrollTop, scrollHeight: this.scrollHeight,
        clientHeight: this.clientHeight, hauteurPiste: this.hauteurPiste };
    },
    poignee() { return poignee(this.mesures); },
    traits() { return reperesSurPiste(this.positions, this.scrollHeight, this.hauteurPiste); },
  },
  watch: {
    cible: { immediate: true, handler(el, ancien) { this.suivre(el, ancien); } },
    // le texte change (autre sélection, autre émission) : sa hauteur aussi
    positions() { this.mesurer(); },
  },
  mounted() {
    this.mesurer();
    if (typeof ResizeObserver !== 'undefined') {
      this.observateur = new ResizeObserver(() => this.mesurer());
      this.observateur.observe(this.$refs.piste);
      if (this.cible) this.observateur.observe(this.cible);
    }
  },
  beforeUnmount() {
    this.suivre(null, this.cible);
    this.observateur?.disconnect();
    this.lacher();
  },
  methods: {
    suivre(el, ancien) {
      ancien?.removeEventListener('scroll', this.mesurer);
      if (el) {
        el.addEventListener('scroll', this.mesurer, { passive: true });
        this.observateur?.observe(el);
        this.mesurer();
      }
    },
    mesurer() {
      const el = this.cible;
      this.hauteurPiste = this.$refs.piste?.clientHeight || 0;
      if (!el) return;
      this.scrollTop = el.scrollTop;
      this.scrollHeight = el.scrollHeight;
      this.clientHeight = el.clientHeight;
    },
    // clic sur la piste : la partie visible se centre à cet endroit
    sauter(e) {
      if (!this.cible) return;
      const y = e.clientY - this.$refs.piste.getBoundingClientRect().top;
      this.cible.scrollTop = scrollDepuis(y, this.mesures);
    },
    // glisser la poignée : le texte suit, à l'échelle de la piste
    saisir(e) {
      const depart = { y: e.clientY, scrollTop: this.cible?.scrollTop || 0 };
      this.deplacer = (m) => {
        if (!this.cible || !this.hauteurPiste) return;
        this.cible.scrollTop = depart.scrollTop
          + ((m.clientY - depart.y) * this.scrollHeight) / this.hauteurPiste;
      };
      window.addEventListener('pointermove', this.deplacer);
      window.addEventListener('pointerup', this.lacher);
    },
    lacher() {
      if (this.deplacer) window.removeEventListener('pointermove', this.deplacer);
      window.removeEventListener('pointerup', this.lacher);
      this.deplacer = null;
    },
  },
};
</script>

<style scoped>
.barre { position: relative; width: 14px; flex: none; background: #f1f3f5; border: 1px solid #e0e0e0;
  border-radius: 4px; cursor: pointer; touch-action: none; user-select: none; }
/* partie visible de la transcription */
.poignee { position: absolute; left: 0; right: 0; background: rgba(0, 0, 0, .14); border-radius: 3px; cursor: grab; }
.poignee:hover { background: rgba(0, 0, 0, .22); }
/* Mots repères : sous la poignée du point de vue du pointeur, mais bien visibles par-dessus */
.trait { position: absolute; left: 1px; right: 1px; height: 3px; margin-top: -1px; border-radius: 1px;
  pointer-events: none; z-index: 1; }
</style>
