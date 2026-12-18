<template>
  <!--
    Frise de l'émission : vue d'ensemble des Passages, sert de menu pour cibler un Passage.
    Trous : hachurés, écoutables ; on y dépose un livre « À placer » (il prend tout le trou).
    Un trou de plus de 2 min est mis en évidence : un livre manque probablement.
    Livre placé à la main : un clic ouvre son menu (tout / première partie / dernière partie /
    remettre à placer). Tout Passage se glisse vers « À placer » pour être redéposé ailleurs.
    Poignées : sur chaque frontière et chaque bord de trou ; on les glisse, puis ← / → passent
    d'une phrase à l'autre, Entrée ou un clic ailleurs enregistre, Échap annule. Un Passage
    figé n'a ni poignée ni glisser.
    Fenêtre : la frise montre toute l'émission, ou 20, 10 ou 5 min qui défilent, pour saisir
    un Passage court.
  -->
  <div class="frise" ref="frise">
    <!-- l'indication d'une poignée prend la place libre à droite des fenêtres : elle ne
      recouvre ni la frise, ni les cartes, ni la transcription -->
    <div class="barre-frise">
      <div class="fenetres" title="Zoomer la frise : une fenêtre plus courte agrandit les Passages courts">
        <button v-for="f in FENETRES" :key="f.label" :class="{ actif: fenetre === f.min }"
          @click="choisirFenetre(f.min)">{{ f.label }}</button>
      </div>
      <div v-if="poigneeActive" class="bulle-poignee">
        <span class="texte"><strong>{{ fmt(poigneeT) }}</strong> · {{ texteBulle }}</span>
        <span class="touches">← →</span>
      </div>
    </div>
    <div class="defilement" ref="defilement">
    <div class="graduations" :style="{ width: largeur }">
      <span v-for="m in minutes" :key="m" :style="{ left: pct(m * 60) }">{{ m }}′</span>
    </div>
    <div class="piste" ref="piste" :style="{ width: largeur }">
      <div class="tete" :style="{ left: pct(lecteur.t) }"></div>
      <div v-for="t in trous" :key="t.id" :data-trou-frise="t.id" :class="['trou', { long: t.long, depot: !!glisse, survol: survol === t.id }]"
        :style="{ left: pct(t.debut), width: pct(t.fin - t.debut) }"
        :title="`Trou ${fmt(t.debut)}–${fmt(t.fin)} : aucun livre${t.long ? ' (plus de 2 min : un livre manque ?)' : ''}. Écouter, puis y glisser un livre « À placer »`"
        @dragover.prevent="survol = t.id" @dragleave="survol = null" @drop.prevent="deposer(t)">
        <button class="ecouter" title="Écouter le trou" @click.stop="$emit('ecouter-trou', t)">▶</button>
        <span>?</span>
      </div>
      <div v-for="(p, i) in liste" :key="p.id" :data-bloc="p.id"
        :class="['bloc', p.origine, { main: p.place_main, fige: p.fige, choisi: choisi === p.id, autre: choisi && choisi !== p.id }]"
        :style="{ left: pct(p.debut), width: pct(p.fin - p.debut), top: (i % 2) * 50 + '%', background: couleur(p) }"
        :title="p.fige
          ? `${titreBloc(p)} · ${fmt(p.debut)}–${fmt(p.fin)} · figé : le défiger (🔒 de sa carte) pour le corriger`
          : p.place_main
            ? `${titreBloc(p)} · ${fmt(p.debut)}–${fmt(p.fin)} · placé à la main : cliquer pour choisir sa place, ou le glisser vers « À placer »`
            : `${titreBloc(p)} · ${fmt(p.debut)}–${fmt(p.fin)} · ${p.origine === 'auto' ? 'repéré auto' : 'corrigé'} · le glisser vers « À placer » pour le déplacer`"
        :draggable="p.fige ? 'false' : 'true'" @dragstart="reprendre(p, $event)" @dragend="finReprendre"
        @click="cliquer(p, $event)">
        <!-- Passage partagé : un livre par ligne -->
        <div :class="['livres-bloc', { partage: lies(p).length }]">
          <span v-for="(l, k) in [...lies(p), p]" :key="l.id" class="livre-bloc">{{ k === 0 ? (p.fige ? '🔒 ' : p.place_main ? '✋ ' : '') : '' }}{{ l.titre }}</span>
        </div>
      </div>
      <div v-for="h in poignees" :key="h.id" :data-poignee="h.id"
        :class="['poignee', h.type, { active: poigneeActive && poigneeActive.id === h.id }]"
        :style="{ left: pct(h.t) }"
        :title="titrePoignee(h)"
        @pointerdown.stop.prevent="saisir(h, $event)" @pointermove="glisserPoignee"
        @pointerup="lacherPoignee" @lostpointercapture="lacherPoignee"></div>
    </div>
    </div>

    <!-- menu d'un livre placé à la main (deuxième clic) -->
    <div v-if="menuPassage" class="menu" :style="{ left: menuX + 'px' }" @click.stop>
      <div class="menu-titre">{{ menuPassage.titre }} <button class="fermer" title="Fermer" @click="menu = null">✕</button></div>
      <button @click="choisir('tout')" title="Le livre occupe tout l'espace libre autour de lui">■ Tout le trou</button>
      <button @click="choisir('tete')" title="Coupé en deux : le livre prend la première partie, un autre livre viendra après">◧ Première partie</button>
      <button @click="choisir('fin')" title="Coupé en deux : le livre prend la dernière partie, un autre livre viendra avant">◨ Dernière partie</button>
      <button class="retour" @click="remettre" title="Retirer ce livre de la frise et le remettre dans « À placer »">↩ Remettre à placer</button>
    </div>
  </div>
</template>

<script>
import * as s from '../../services/correctionPassages.js';

const FENETRES = [
  { label: 'Émission', min: null },
  { label: '20 min', min: 20 },
  { label: '10 min', min: 10 },
  { label: '5 min', min: 5 },
];

export default {
  name: 'FriseApercu',
  emits: ['cibler', 'ecouter-trou'],
  data: () => ({ survol: null, menu: null, menuX: 0, FENETRES, fenetre: null }),
  computed: {
    lecteur: () => s.lecteur,
    choisi: () => s.etat.choisi,
    glisse: () => s.etat.glisse,
    episode: () => s.etat.ep,
    trous: () => s.trous(),
    liste() { return s.visibles(); },
    menuPassage() { return this.menu && s.etat.ep ? s.etat.ep.passages.find((p) => p.id === this.menu) || null : null; },
    duree() {
      const sg = s.etat.ep?.segments || [];
      return Math.max(s.lecteur.duree || 0, sg.length ? sg[sg.length - 1][1] : 1);
    },
    // zoomée, la piste est plus large que la frise et défile ; graduations plus serrées
    largeur() {
      return this.fenetre ? `${Math.max(100, (this.duree / (this.fenetre * 60)) * 100)}%` : '100%';
    },
    pas() { return !this.fenetre ? 5 : this.fenetre <= 10 ? 1 : 2; },
    minutes() {
      return Array.from({ length: Math.ceil(this.duree / (this.pas * 60)) }, (_, i) => i * this.pas);
    },
    poignees() { return s.poignees(this.liste, this.duree); },
    poigneeActive: () => s.poignee.active,
    poigneeT: () => s.poignee.t,
    texteBulle() {
      const i = s.poignee.seg;
      const t = i != null && i >= 0 ? s.etat.ep.segments[i][2] : '';
      return t.length > 60 ? `${t.slice(0, 60)}…` : t;
    },
  },
  mounted() {
    window.addEventListener('keydown', this.clavier);
    window.addEventListener('pointerdown', this.clicAilleurs);
  },
  beforeUnmount() {
    window.removeEventListener('keydown', this.clavier);
    window.removeEventListener('pointerdown', this.clicAilleurs);
    s.annulerPoignee();
  },
  watch: {
    episode() { this.menu = null; }, // menu fermé quand on change d'émission
    // zoomée, la frise amène le Passage choisi au milieu
    choisi(id) {
      const p = id && s.etat.ep?.passages.find((x) => x.id === id);
      if (p) this.centrer((p.debut + p.fin) / 2);
    },
    // zoomée, la tête de lecture qui sort de la fenêtre la fait défiler
    'lecteur.t'(t) {
      const d = this.$refs.defilement;
      if (!this.fenetre || !d || !this.$refs.piste) return;
      const x = (t / this.duree) * this.$refs.piste.offsetWidth;
      if (x < d.scrollLeft || x > d.scrollLeft + d.clientWidth) d.scrollLeft = x - d.clientWidth * 0.1;
    },
  },
  methods: {
    fmt: s.fmt,
    titreBloc: s.titreBloc,
    lies: s.lies,
    couleur: s.couleur,
    pct(sec) { return `${(sec / this.duree) * 100}%`; },
    choisirFenetre(min) {
      this.fenetre = min;
      this.$nextTick(() => {
        const p = this.choisi && s.etat.ep?.passages.find((x) => x.id === this.choisi);
        this.centrer(p ? (p.debut + p.fin) / 2 : s.lecteur.t);
      });
    },
    centrer(t) {
      const d = this.$refs.defilement;
      const piste = this.$refs.piste;
      if (!this.fenetre || !d || !piste) return;
      d.scrollLeft = Math.max(0, (t / this.duree) * piste.offsetWidth - d.clientWidth / 2);
    },
    titrePoignee(h) {
      const quoi = h.type === 'frontiere' ? `Frontière ${h.gauche.titre} | ${h.droite.titre}`
        : h.type === 'fin' ? `Fin de ${h.gauche.titre}` : `Début de ${h.droite.titre}`;
      return `${quoi} : glisser, puis ← / → d'une phrase à l'autre, Entrée pour enregistrer, Échap pour annuler`;
    },
    saisir(h, ev) {
      this.menu = null;
      ev.currentTarget.setPointerCapture?.(ev.pointerId);
      s.saisirPoignee(h);
    },
    glisserPoignee(ev) {
      if (!s.poignee.glisse) return;
      const r = this.$refs.piste.getBoundingClientRect();
      const fraction = Math.min(1, Math.max(0, (ev.clientX - r.left) / r.width));
      s.suivrePoignee(fraction * this.duree);
    },
    lacherPoignee() { s.lacherPoignee(); },
    // poignée sélectionnée : ← → d'une phrase, Entrée enregistre, Échap annule
    clavier(ev) {
      if (!s.poignee.active) return;
      const actions = {
        ArrowLeft: () => s.pasPoignee(-1),
        ArrowRight: () => s.pasPoignee(1),
        Enter: () => s.validerPoignee(),
        Escape: () => s.annulerPoignee(),
      };
      if (!actions[ev.key]) return;
      ev.preventDefault();
      actions[ev.key]();
    },
    clicAilleurs(ev) {
      if (s.poignee.active && !ev.target.closest?.('.poignee')) s.validerPoignee();
    },
    // dépôt sur un trou : le livre prend tout le trou ; son menu s'ouvre pour préciser sa place
    async deposer(trou) {
      this.survol = null;
      const livre = s.etat.glisse;
      s.etat.glisse = null;
      if (!livre) return;
      const p = await s.deposer(livre, trou);
      if (p) this.$nextTick(() => this.ouvrirMenu(p));
    },
    cliquer(p, ev) {
      this.$emit('cibler', p);
      if (p.place_main) this.ouvrirMenu(p, ev.currentTarget);
      else this.menu = null;
    },
    ouvrirMenu(p, el = null) {
      const bloc = el || this.$refs.piste?.querySelector(`[data-bloc="${p.id}"]`);
      if (!this.$refs.frise) return;
      const f = this.$refs.frise.getBoundingClientRect();
      const r = bloc ? bloc.getBoundingClientRect() : f;
      this.menuX = Math.min(Math.max(r.left - f.left, 0), f.width - 220);
      this.menu = p.id;
    },
    choisir(mode) {
      const p = this.menuPassage;
      if (p) s.occuper(p, mode);
      this.menu = null;
    },
    remettre() {
      const p = this.menuPassage;
      if (p) s.remettre(p);
      this.menu = null;
    },
    // n'importe quel Passage se glisse vers « À placer » pour être redéposé ailleurs
    reprendre(p, ev) {
      if (p.fige) { ev.preventDefault?.(); return; }
      s.etat.retour = p;
      this.menu = null;
      ev.dataTransfer.effectAllowed = 'move';
      ev.dataTransfer.setData('text/plain', p.titre);
    },
    finReprendre() { s.etat.retour = null; },
  },
};
</script>

<style scoped>
.frise { display: flex; flex-direction: column; position: relative; }
.poignee { position: absolute; top: 0; bottom: 0; width: 12px; margin-left: -6px; z-index: 4;
  cursor: ew-resize; touch-action: none; }
.poignee::after { content: ''; position: absolute; left: 4px; top: 10%; bottom: 10%; width: 4px;
  border-radius: 2px; background: #212121; opacity: .35; }
.poignee.fin::after, .poignee.debut::after { background: #e65100; }
.poignee:hover::after, .poignee.active::after { opacity: 1; top: 0; bottom: 0; }
.bulle-poignee { display: flex; min-width: 0; background: #212121; color: #fff; font-size: .7rem; line-height: 1.6; padding: 0 .35rem 0 .5rem;
  border-radius: 4px; white-space: nowrap; }
.bulle-poignee .texte { min-width: 0; overflow: hidden; text-overflow: ellipsis; }
.touches { flex: none; align-self: center; margin-left: .5rem; padding: 0 .3rem; border-radius: 3px; font-size: .65rem; font-weight: 700;
  line-height: 1.2; background: #bdbdbd; color: #000; }
.barre-frise { display: flex; align-items: center; min-height: 1.15rem; gap: .6rem; margin-bottom: .1rem; flex: none; }
.fenetres { display: flex; gap: .2rem; flex: none; line-height: 1.3; }
.fenetres button { background: #fff; border: 1px solid #ced4da; border-radius: 4px; padding: 0 .4rem; font-size: .7rem;
  color: #555; cursor: pointer; }
.fenetres button:hover { background: #e9ecef; }
.fenetres button.actif { background: #0d6efd; border-color: #0d6efd; color: #fff; }
.defilement { flex: 1; min-height: 0; display: flex; flex-direction: column; overflow-x: auto; overflow-y: hidden; }
.graduations { position: relative; height: 1rem; font-size: .68rem; color: #888; flex: none; }
.graduations span { position: absolute; transform: translateX(-50%); }
.piste { position: relative; flex: 1 0 auto; min-height: 50px; box-sizing: border-box; background: #fafafa; border: 1px solid #e0e0e0; border-radius: 4px; overflow: hidden; }
.tete { position: absolute; top: 0; bottom: 0; width: 2px; background: #d32f2f; z-index: 3; pointer-events: none; }
.bloc { position: absolute; height: 48%; margin-top: 1px; border-radius: 3px; overflow: hidden; display: flex; align-items: center;
  color: #fff; font-size: .7rem; cursor: pointer; opacity: .85; box-sizing: border-box; }
.bloc.corrige { border: 2px solid #212121; opacity: 1; }
.bloc.main { border: 2px dashed #212121; cursor: grab; }
.bloc.fige { border: 2px solid #2e7d32; cursor: pointer; }
.livres-bloc { display: flex; flex-direction: column; min-width: 0; }
.livres-bloc.partage { line-height: 1.1; font-size: .65rem; }
.bloc span { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; padding: 0 4px; }
.bloc:hover { opacity: 1; }
.bloc.autre { opacity: .45; }
.bloc.choisi { opacity: 1; outline: 3px solid #212121; outline-offset: -1px; z-index: 2; font-weight: 600; }
.trou { position: absolute; top: 0; bottom: 0; border: 1px dashed #999; border-radius: 3px; box-sizing: border-box;
  background: repeating-linear-gradient(45deg, #e6e6e6 0 6px, #f7f7f7 6px 12px); display: flex; align-items: center;
  justify-content: center; gap: .3rem; color: #777; font-weight: 700; z-index: 1; }
.trou.long { border: 2px dashed #e65100; color: #e65100; }
.trou.depot { border: 2px dashed #f0ad4e; background: repeating-linear-gradient(45deg, #ffe8bf 0 6px, #fff6e3 6px 12px); }
.trou.survol { background: #ffd48a; }
.trou .ecouter { background: #fff; border: 1px solid #aaa; border-radius: 4px; font-size: .7rem; padding: 0 .3rem; cursor: pointer; }
.menu { position: absolute; top: 100%; margin-top: 4px; z-index: 20; width: 220px; background: #fff; border: 1px solid #ced4da;
  border-radius: 6px; box-shadow: 0 4px 14px rgba(0,0,0,.18); padding: .3rem; display: flex; flex-direction: column; gap: .2rem; }
.menu-titre { font-size: .75rem; font-weight: 600; display: flex; justify-content: space-between; align-items: center; padding: 0 .2rem; }
.menu button { text-align: left; background: #fff; border: 1px solid #e0e0e0; border-radius: 4px; padding: .25rem .5rem;
  font-size: .8rem; cursor: pointer; }
.menu button:hover { background: #e9ecef; }
.menu .retour { color: #8a5a00; border-color: #f0ad4e; }
.menu .fermer { border: none; padding: 0 .2rem; color: #777; }
</style>
