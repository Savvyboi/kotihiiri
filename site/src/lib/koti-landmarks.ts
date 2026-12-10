// Header scenes of their own for municipalities with a recognizable landmark or landscape (koti
// theme, src/lib/koti.ts). The rest keep their landscape's drawing. Colours still come from the
// coat of arms and the landscape; only the drawing changes. Each scene is one 600 × 60 picture
// (y down) on a repeating strip of ground and water. Sources and choices: site/KOTI.md.
import { R, dome, tri, forest, wave, ground, house, hill, type Skyline } from './koti-draw.ts';

export interface Landmark extends Skyline { idea: string }

type Water = 'meri' | 'jarvi' | 'joki' | 'kuiva';
const groundLight = (y: number, w: Water) =>
  w === 'meri' ? wave(y + 2.5, 2.5, 20, 600, 1.6) + wave(y + 6.5, 1.5, 30, 600, 1.2)
  : w === 'jarvi' ? R(0, y + 3, 600, 1.6) + R(0, y + 7, 600, 1.2)
  : w === 'joki' ? wave(y + 4, 3, 150, 600, 2.2)
  : R(0, y + 3, 600, 1.2) + R(0, y + 6.5, 600, 1.2);
function scene(idea: string, y: number, water: Water, deep: string[], light: string[] = []): Landmark {
  const g = { deep: ground(y), light: groundLight(y, water) };
  return { idea, ground: g, deep: [g.deep, ...deep].join(''), light: [g.light, ...light].join('') };
}

/** A church: nave with a gable, a west tower with a spire. */
const church = (x: number, base: number, w: number, h: number) => {
  const tw = Math.max(4, w * 0.14), nave = h * 0.38;
  return R(x, base - nave, w, nave) + tri(x, base - nave, w, h * 0.16) + R(x - tw * 0.4, base - h * 0.68, tw, h * 0.68) + tri(x - tw * 0.4 - 1, base - h * 0.68, tw + 2, h * 0.32);
};
/** A round tower with a cone roof (castles, the Moomin house). */
const rtower = (cx: number, base: number, r: number, h: number) => R(cx - r, base - h, 2 * r, h) + tri(cx - r - 1.5, base - h, 2 * r + 3, r * 1.5);
/** A harbour crane: mast, jib, hook line. */
const crane = (x: number, base: number, h: number) => R(x, base - h, 3, h) + R(x - 14, base - h, 46, 2.5) + R(x + 24, base - h + 2, 1, h * 0.4) + 'M' + (x - 2) + ' ' + base + 'l3 -8l3 8z';
/** A ski jump's inrun. */
const jump = (x: number, base: number, h: number) => `M${x} ${base}L${x + h * 0.6} ${base - h}h5L${x + 8} ${base}z`;
const mast = (x: number, base: number, h: number) => R(x - 1, base - h, 2.5, h) + `M${x - 6} ${base}l6 -${h * 0.6}l6 ${h * 0.6}h-2l-4 -${h * 0.5}l-4 ${h * 0.5}z`;
const windowsRow = (x: number, y: number, n: number, gap: number, w = 2.5, h = 3) => Array.from({ length: n }, (_, i) => R(x + i * gap, y, w, h)).join('');

export const LANDMARKS: Record<string, Landmark> = {
  porvoo: scene('Tuomiokirkko Kirkkomäellä, punaiset ranta-aitat ja vanha silta', 50, 'joki', [
    ...[10, 36, 62, 88, 114, 140, 166, 192].map((x, i) => house(x, 50, 24, 10 + (i % 3) * 2)),
    // the cathedral on its hill: grey stone, a very steep high roof, its separate bell tower
    hill(228, 50, 210, 12), R(264, 28, 100, 13), 'M258 28l56 -28l56 28z', R(388, 14, 13, 26), tri(385, 14, 19, 13),
    'M450 50v-6h90v6h-6a39 6 0 0 0 -78 0z', forest(548, 600, 50, 12, 24, 8, 11),
  ], [...[10, 36, 62, 88, 114, 140, 166, 192].map((x) => R(x + 10, 44, 4, 6)),
    'M296 41v-8a4 4 0 0 1 8 0v8z', 'M324 41v-8a4 4 0 0 1 8 0v8z', R(306, 14, 3, 6), R(312, 10, 4, 10), R(319, 14, 3, 6), R(393, 20, 3, 5)]),
  savonlinna: scene('Olavinlinna Saimaan saarella', 48, 'jarvi', [
    forest(0, 140, 48, 12, 28, 8, 12), hill(150, 48, 230, 4), R(185, 28, 150, 20), rtower(190, 48, 9, 32), rtower(262, 48, 12, 40), rtower(330, 48, 9, 30),
    ...[200, 212, 224, 278, 290, 302, 314].map((x) => R(x, 24, 6, 4)), forest(400, 600, 48, 12, 26, 8, 13),
  ], [R(261, 18, 2, 5), R(189, 24, 2, 4), R(329, 26, 2, 4), R(230, 36, 2, 4), R(300, 36, 2, 4)]),
  rauma: scene('Vanhan Rauman puutalot ja Pyhän Ristin kirkko', 50, 'meri', [
    ...[10, 38, 62, 90, 116, 142, 170, 196, 222, 248].map((x, i) => house(x, 50, 24 + (i % 2) * 4, 9 + (i % 3) * 2)),
    church(300, 50, 64, 44), forest(420, 600, 50, 10, 22, 9, 19), 'M380 46l4 -3h26l3 3z', R(394, 24, 2, 20), 'M396 26l12 16h-12z',
  ], [...[10, 38, 62, 90, 116, 142, 170, 196, 222, 248].map((x) => R(x + 5, 43, 3, 3) + R(x + 15, 43, 3, 3))]),
  lahti: scene('Salpausselän hyppyrimäet, radiomastot ja Sibeliustalo', 50, 'jarvi', [
    hill(0, 50, 230, 8), jump(50, 50, 48), jump(90, 50, 40), jump(124, 50, 30), forest(150, 240, 46, 10, 20, 7, 20),
    mast(270, 50, 48), mast(310, 50, 48), R(380, 34, 120, 16), 'M374 34h132l-8 -7h-116z', forest(520, 600, 50, 12, 24, 8, 21),
  ], [R(268, 1, 5, 3), R(308, 1, 5, 3), ...[386, 398, 410, 422, 434, 446, 458, 470, 482].map((x) => R(x, 38, 6, 8))]),
  jyvaskyla: scene('Harju ja Vesilinna, Jyväsjärven Kuokkalan silta', 46, 'jarvi', [
    hill(0, 46, 230, 16), forest(8, 82, 42, 10, 20, 7, 14), R(92, 10, 22, 26), R(88, 7, 30, 4), forest(124, 214, 41, 10, 20, 7, 15),
    R(240, 32, 64, 14), R(308, 36, 36, 10), R(380, 40, 220, 2.5), R(470, 12, 3, 28), R(540, 12, 3, 28),
  ], [windowsRow(96, 16, 4, 5), 'M471 13L410 40h2.5L471.5 15z', 'M472 13L530 40h-2.5L471.5 15z', 'M541 13L490 40h2.5L541.5 15z', 'M542 13L598 40h-2.5L541.5 15z']),
  kuopio: scene('Puijon torni ja Kallaveden saaret', 46, 'jarvi', [
    hill(30, 46, 280, 22), forest(50, 156, 40, 10, 20, 7, 16), R(165, 2, 10, 24), R(158, 0, 24, 6), forest(186, 290, 40, 10, 20, 7, 17),
    hill(360, 46, 90, 4), forest(372, 440, 44, 8, 16, 7, 18), hill(480, 46, 100, 5), forest(492, 570, 43, 8, 18, 7, 22),
  ], [R(160, 2.5, 20, 1.5)]),
  pori: scene('Yyterin dyynit ja Mäntyluodon satama', 50, 'meri', [
    hill(0, 50, 170, 9), hill(120, 50, 150, 7), crane(360, 50, 38), crane(420, 50, 42), crane(480, 50, 36), R(350, 42, 170, 8),
  ], ['M30 40l2 -6l1 6zM60 37l2 -7l1 7zM150 41l2 -6l1 6zM190 42l2 -5l1 5z', R(356, 44, 40, 2), R(410, 44, 40, 2), R(464, 44, 40, 2)]),
  kotka: scene('Satamanosturit, kirkko ja meri', 50, 'meri', [
    church(70, 50, 52, 48), R(140, 38, 40, 12), R(186, 34, 30, 16), crane(320, 50, 38), crane(380, 50, 44), crane(440, 50, 38), R(300, 40, 180, 10), 'M510 50l6 -6h70l6 6z', R(530, 36, 40, 8),
  ], [R(306, 42, 50, 2), R(370, 42, 50, 2), R(430, 42, 44, 2), windowsRow(534, 38, 6, 6)]),
  hameenlinna: scene('Hämeen linna ja Aulangon näkötorni', 48, 'jarvi', [
    R(110, 22, 100, 26), 'M110 22l10 -10h80l10 10z', R(206, 10, 16, 38), tri(204, 10, 20, 12), forest(0, 100, 48, 10, 22, 8, 23),
    hill(360, 48, 200, 14), forest(370, 450, 42, 10, 18, 7, 24), R(460, 10, 12, 26), ...[458, 464, 470].map((x) => R(x, 6, 4, 4)), forest(480, 556, 42, 10, 18, 7, 25),
  ], [windowsRow(122, 28, 6, 14, 3, 5), R(212, 18, 3, 5)]),
  naantali: scene('Luostarikirkko, vanha puukaupunki ja Muumitalo', 50, 'meri', [
    church(60, 50, 70, 46), ...[150, 174, 196, 220, 244].map((x, i) => house(x, 50, 22, 8 + (i % 2) * 2)),
    hill(360, 50, 110, 6), rtower(415, 46, 10, 26), forest(470, 600, 50, 10, 22, 8, 26),
  ], [R(409, 30, 3, 4), R(417, 30, 3, 4), R(413, 38, 4, 8), ...[150, 174, 196, 220, 244].map((x) => R(x + 9, 44, 4, 6))]),
  kokkola: scene('Neristanin puutalot ja Kokkolan kirkko', 50, 'meri', [
    ...[10, 34, 56, 80, 104, 128, 152, 176].map((x, i) => house(x, 50, 22, 8 + (i % 3) * 2)), church(230, 50, 60, 44), R(320, 40, 60, 10), forest(400, 600, 50, 10, 20, 8, 27),
  ], [...[10, 34, 56, 80, 104, 128, 152, 176].map((x) => R(x + 5, 44, 3, 3) + R(x + 14, 44, 3, 3))]),
  vaasa: scene('Kolminaisuudenkirkko, kaupunki ja Merenkurkun luodot', 50, 'meri', [
    church(70, 50, 56, 50), R(140, 32, 50, 18), R(196, 36, 40, 14), R(242, 30, 30, 20), hill(320, 50, 60, 4), hill(400, 50, 80, 5), hill(500, 50, 70, 4), forest(410, 470, 46, 8, 14, 7, 28),
  ], [windowsRow(146, 36, 6, 7), windowsRow(246, 34, 3, 8)]),
  mustasaari: scene('Raippaluodon silta Merenkurkun saaristossa', 50, 'meri', [
    hill(0, 50, 80, 6), forest(6, 70, 46, 10, 18, 7, 29), R(80, 40, 440, 3), R(252, 6, 5, 44), R(362, 6, 5, 44), R(248, 4, 13, 3), R(358, 4, 13, 3),
    hill(520, 50, 80, 6), forest(528, 594, 46, 10, 18, 7, 30),
  ], ['M254 8L110 40h2.5L254 10.5z', 'M255 8L200 40h2.5L255 10.5z', 'M256 8L310 40h-2.5L255.5 10.5z', 'M364 8L310 40h2.5L364 10.5z', 'M365 8L420 40h-2.5L364.5 10.5z', 'M366 8L510 40h-2.5L365.5 10.5z']),
  rovaniemi: scene('Jätkänkynttilä-silta, Ounasvaara ja Kemijoki', 52, 'joki', [
    R(20, 40, 240, 3), R(140, 12, 7, 28), R(60, 43, 4, 9), R(220, 43, 4, 9), hill(300, 52, 290, 30), forest(320, 580, 48, 8, 16, 7, 31),
  ], ['M143.5 12c-5 -4 0 -9 0 -12c0 3 5 8 0 12z']),
  kemi: scene('Jäänmurtaja Sampo ja Kemin kirkko', 50, 'meri', [
    'M60 50l10 -12h130l24 12z', R(110, 28, 60, 10), R(150, 16, 10, 12), R(124, 10, 2, 18), church(330, 50, 52, 42), forest(420, 600, 50, 10, 20, 8, 32),
  ], [R(76, 42, 130, 2.5), windowsRow(116, 31, 6, 8, 4, 3)]),
  tornio: scene('Tornion puukirkko ja Tornionjoki', 50, 'joki', [
    forest(0, 80, 50, 12, 26, 8, 33), church(110, 50, 54, 46), R(190, 22, 10, 28), tri(188, 22, 14, 14), R(260, 40, 60, 10), house(340, 50, 22, 9), forest(380, 600, 50, 12, 24, 8, 34),
  ], [R(194, 28, 2, 5)]),
  imatra: scene('Imatrankoski, Valtionhotelli ja Vuoksenniskan kirkko', 50, 'joki', [
    R(50, 28, 80, 22), 'M50 28l6 -8h20l4 8zM88 28l6 -8h20l4 8z', R(120, 6, 16, 44), tri(118, 6, 20, 14), forest(150, 300, 50, 10, 22, 8, 35),
    'M340 50c0 -14 30 -18 60 -18c20 0 30 6 30 18z', R(436, 6, 7, 44), forest(470, 600, 50, 10, 22, 8, 36),
  ], [windowsRow(58, 34, 6, 10, 3, 5), 'M200 52c6 -4 12 -4 18 0v1.5c-6 -4 -12 -4 -18 0zM240 53c6 -4 12 -4 18 0v1.5c-6 -4 -12 -4 -18 0zM280 52c6 -4 12 -4 18 0v1.5c-6 -4 -12 -4 -18 0z']),
  lappeenranta: scene('Linnoitus, ortodoksinen kirkko ja Saimaan höyrylaiva', 48, 'jarvi', [
    'M30 48v-12l20 -6h130l20 6v12z', R(100, 18, 16, 12), dome(108, 18, 7), R(107, 6, 2, 6), house(140, 30, 24, 4),
    'M330 48l6 -6h90l6 6z', R(352, 32, 56, 10), R(384, 18, 6, 14), forest(460, 600, 48, 12, 26, 8, 37),
  ], [dome(108, 18, 4), dome(366, 44, 6), windowsRow(356, 35, 6, 8, 4, 3)]),
  mikkeli: scene('Naisvuoren näkötorni ja tuomiokirkko', 48, 'jarvi', [
    hill(30, 48, 170, 16), forest(40, 100, 40, 10, 18, 7, 38), R(112, 8, 8, 25), R(108, 5, 16, 4), forest(130, 194, 40, 10, 18, 7, 39),
    church(290, 48, 64, 46), R(380, 34, 60, 14), forest(470, 600, 48, 12, 24, 8, 40),
  ], [R(109, 6, 14, 1.5), R(287, 16, 2, 5)]),
  hamina: scene('Ympyräkaupungin raatihuone ja bastioni', 50, 'meri', [
    'M20 50l20 -10h180l20 10z', R(250, 30, 70, 20), R(276, 10, 18, 20), dome(285, 10, 8), R(284, 0, 2, 3), R(330, 36, 40, 14), church(400, 50, 50, 40), forest(480, 600, 50, 10, 20, 8, 41),
  ], [windowsRow(256, 36, 7, 9, 4, 5), R(282, 16, 6, 6)]),
  loviisa: scene('Loviisan kirkon kaksoistornit ja Svartholman merilinnoitus', 50, 'meri', [
    R(60, 30, 70, 20), tri(60, 30, 70, 12), R(54, 6, 12, 44), tri(52, 6, 16, 14), R(124, 6, 12, 44), tri(122, 6, 16, 14),
    ...[160, 184, 206].map((x) => house(x, 50, 22, 9)), hill(360, 50, 170, 6), 'M390 46v-10l10 -4h90l10 4v10z',
  ], [R(58, 14, 4, 6), R(128, 14, 4, 6), windowsRow(400, 38, 8, 12, 4, 3)]),
  raasepori: scene('Raaseporin linnanrauniot ja Tammisaaren saaristo', 50, 'meri', [
    hill(90, 50, 200, 6), 'M120 47v-24l8 -4v-8h10v8l20 -4v-10h14v12l20 4v-8h10v10l14 6v18z', forest(250, 330, 46, 10, 22, 8, 42), hill(400, 50, 90, 5), forest(410, 480, 46, 10, 18, 7, 43),
  ], [R(132, 28, 3, 5), R(162, 24, 3, 6), R(192, 30, 3, 5)]),
  parainen: scene('Kalkkilouhoksen penkereet, kivikirkko ja saaristo', 50, 'meri', [
    'M30 50v-8h40v-8h40v-8h60v8h40v8h40v8z', church(320, 50, 64, 34), hill(430, 50, 80, 6), forest(440, 500, 46, 10, 18, 7, 44),
  ], [R(30, 42, 40, 1.5), R(70, 34, 40, 1.5), R(110, 26, 60, 1.5), R(170, 34, 40, 1.5), R(210, 42, 40, 1.5)]),
  kajaani: scene('Kajaanin linnan rauniot, kirkko ja koski', 50, 'joki', [
    hill(130, 50, 150, 5), 'M150 47v-18l6 -2v-6h8v6h30v-10h10v10h20v20z', church(340, 50, 56, 48), forest(0, 110, 50, 10, 24, 8, 45), forest(420, 600, 50, 10, 24, 8, 46),
  ], [R(170, 34, 3, 5), R(206, 30, 3, 5)]),
  kuusamo: scene('Rukatunturi hiihtohisseineen', 52, 'kuiva', [
    hill(120, 52, 320, 38), forest(0, 140, 52, 8, 18, 7, 47), forest(420, 600, 52, 8, 18, 7, 48),   ], ['M250 22l50 30h-5l-48 -28z', 'M300 20l36 32h-5l-34 -30z']),
  sotkamo: scene('Vuokatinvaara ja järvet', 52, 'jarvi', [
    hill(100, 52, 320, 30), forest(110, 410, 46, 8, 16, 6, 49), forest(440, 600, 52, 10, 20, 8, 50),
  ], ['M230 26l60 26h-5l-58 -24z']),
  hyvinkaa: scene('Hyvinkään kirkon pyramidi ja höyryveturi', 50, 'kuiva', [
    'M120 50l32 -46l32 46z', R(151, 0, 2, 6), forest(200, 280, 50, 10, 22, 8, 51), R(300, 36, 50, 10), R(340, 28, 16, 22), R(306, 28, 6, 8), R(290, 48, 80, 2), forest(400, 600, 50, 10, 22, 8, 52),
  ], [dome(312, 50, 5), dome(330, 50, 5), dome(348, 50, 5), R(343, 32, 8, 5), R(150, 20, 4, 12), R(146, 24, 12, 3)]),
  seinajoki: scene('Lakeuden Risti ja Aalto-keskus', 48, 'kuiva', [
    R(196, 0, 10, 48), R(260, 30, 70, 18), 'M260 30l70 -8v8z', R(340, 34, 50, 14), ...[40, 100, 450, 510, 560].map((x, i) => house(x, 48, 16 + (i % 2) * 4, 6)), forest(0, 600, 48, 3, 7, 6, 53),
  ], [R(198, 8, 6, 2), R(200, 4, 2, 12), windowsRow(266, 34, 7, 9, 3, 6)]),
  raahe: scene('Vanha Raahe, kirkko ja terästehdas', 50, 'meri', [
    ...[10, 34, 58, 82, 106].map((x, i) => house(x, 50, 22, 8 + (i % 2) * 2)), church(160, 50, 56, 42), R(380, 14, 6, 36), R(398, 20, 6, 30), R(420, 22, 26, 28), tri(420, 22, 26, 6), R(450, 30, 80, 20),
  ], [...[10, 34, 58, 82, 106].map((x) => R(x + 9, 44, 4, 6)), R(380, 14, 6, 2), R(398, 20, 6, 2)]),
  kalajoki: scene('Kalajoen hiekkasärkät ja meri', 50, 'meri', [
    hill(0, 50, 220, 10), hill(170, 50, 200, 7), forest(380, 600, 50, 10, 20, 8, 54), R(530, 16, 7, 34), 'M528 16l5.5 -7l5.5 7z',
  ], ['M40 38l2 -7l1 7zM70 34l2 -8l1 8zM120 36l2 -7l1 7zM230 42l2 -6l1 6zM280 40l2 -6l1 6z', R(531, 12, 5, 3)]),
  jarvenpaa: scene('Ainola Tuusulanjärven rannalla', 48, 'jarvi', [
    forest(0, 110, 48, 12, 28, 8, 55), house(130, 48, 64, 16), R(176, 12, 5, 12), forest(210, 330, 48, 12, 28, 8, 56), forest(420, 600, 48, 12, 26, 8, 57),
  ], [windowsRow(140, 36, 5, 10, 4, 5)]),
  kouvola: scene('Verlan puuhiomo ja Kymijoki', 50, 'joki', [
    forest(0, 130, 50, 12, 26, 8, 58), R(150, 26, 100, 24), 'M150 26l10 -8h80l10 8z', R(260, 4, 8, 46), R(280, 34, 40, 16), forest(340, 600, 50, 12, 26, 8, 59),
  ], [windowsRow(158, 32, 9, 10, 4, 7), R(260, 4, 8, 2)]),
  joensuu: scene('Saarisen raatihuone, kirkko ja Pielisjoki', 50, 'joki', [
    R(90, 30, 100, 20), R(126, 8, 18, 22), tri(124, 8, 22, 12), church(270, 50, 60, 44), R(330, 6, 10, 44), tri(328, 6, 14, 12), forest(380, 600, 50, 10, 24, 8, 60),
  ], [windowsRow(96, 36, 9, 10, 4, 5), R(133, 14, 4, 4)]),
  maarianhamina: scene('Parkki Pommern Länsisatamassa', 50, 'meri', [
    'M90 50l6 -8h190l12 -4l-8 12z', R(130, 4, 2.5, 38), R(176, 2, 2.5, 40), R(222, 2, 2.5, 40), R(266, 8, 2.5, 34), 'M296 38l40 -10v2l-38 10z', R(400, 38, 60, 12), R(470, 30, 40, 20),
  ], [...[131, 177, 223].map((m) => R(m - 13, 8, 28, 6) + R(m - 15, 16, 32, 7) + R(m - 16, 25, 34, 7)), R(253, 14, 28, 6), R(251, 22, 32, 7), R(100, 44, 190, 2)]),
  paimio: scene('Paimion parantola metsän keskellä', 50, 'kuiva', [
    forest(0, 130, 50, 12, 28, 8, 61), R(140, 10, 34, 40), R(174, 32, 150, 18), R(330, 38, 40, 12), forest(380, 600, 50, 12, 28, 8, 62),
  ], [...[14, 20, 26, 32, 38, 44].map((y) => R(140, y, 34, 1.6)), windowsRow(180, 38, 12, 12, 6, 3)]),
  muurame: scene('Aallon Muuramen kirkko kampanileineen', 46, 'jarvi', [
    forest(0, 100, 46, 12, 26, 8, 63), R(120, 24, 72, 22), tri(120, 24, 72, 12), R(200, 4, 10, 42), tri(198, 4, 14, 6), forest(240, 600, 46, 12, 26, 8, 64),
  ], ['M150 46v-10a6 6 0 0 1 12 0v10z', R(203, 10, 4, 6)]),
  liminka: scene('Liminganlahden lintutorni, pellot ja muuttolinnut', 48, 'kuiva', [
    forest(0, 600, 48, 3, 8, 6, 65), ...[40, 120, 470, 540].map((x, i) => house(x, 48, 16 + (i % 2) * 4, 6)), R(300, 22, 14, 26), tri(296, 22, 22, 10), R(292, 30, 30, 2),
  ], ['M200 12l5 3l5 -3l-5 5zM222 8l4 2.5l4 -2.5l-4 4zM240 16l4 2.5l4 -2.5l-4 4zM370 10l5 3l5 -3l-5 5zM392 14l4 2.5l4 -2.5l-4 4z']),
  jamsa: scene('Himoksen rinteet ja Päijänne', 46, 'jarvi', [
    hill(140, 46, 300, 30), forest(150, 280, 40, 8, 16, 6, 66), forest(330, 430, 40, 8, 16, 6, 67), forest(0, 120, 46, 12, 26, 8, 68), forest(470, 600, 46, 12, 26, 8, 69),
  ], ['M280 16l50 28h-6l-48 -26z', 'M300 14l60 30h-6l-58 -28z']),
  lohja: scene('Pyhän Laurin kivikirkko ja Lohjanjärvi', 46, 'jarvi', [
    forest(0, 100, 46, 12, 26, 8, 70), R(120, 26, 80, 20), tri(120, 26, 80, 22), R(220, 22, 12, 24), tri(218, 22, 16, 12), forest(260, 600, 46, 12, 26, 8, 71),
  ], ['M156 46v-8a4 4 0 0 1 8 0v8z']),
  hollola: scene('Hollolan keskiaikainen kivikirkko harjulla', 50, 'jarvi', [
    'M0 52c80 -16 180 -18 300 -10s200 10 300 -2v18H0z', R(200, 26, 70, 18), 'M200 26l35 -20l35 20z', R(286, 20, 12, 24), tri(284, 20, 16, 12), forest(0, 180, 46, 12, 26, 7, 72), forest(320, 600, 48, 12, 26, 7, 73),
  ], ['M230 44v-8a5 5 0 0 1 10 0v8z']),
  forssa: scene('Puuvillatehtaan tiilirakennukset ja Loimijoki', 50, 'joki', [
    forest(0, 120, 50, 12, 26, 8, 74), R(140, 22, 120, 28), ...[140, 164, 188, 212, 236].map((x) => `M${x} 22l24 -8v8z`), R(270, 2, 8, 48), R(290, 34, 50, 16), forest(360, 600, 50, 12, 26, 8, 75),
  ], [windowsRow(146, 30, 10, 11, 4, 6), R(270, 2, 8, 2)]),
  pietarsaari: scene('Strengbergin tupakkatehdas ja Skatan puutalot', 50, 'meri', [
    R(60, 18, 110, 32), 'M60 18l55 -8l55 8z', R(176, 6, 8, 44), ...[220, 244, 266, 290, 314].map((x, i) => house(x, 50, 22, 8 + (i % 2) * 2)), forest(380, 600, 50, 10, 22, 8, 76),
  ], [windowsRow(66, 24, 10, 10, 4, 5), windowsRow(66, 36, 10, 10, 4, 5)]),
  valkeakoski: scene('Paperitehdas ja Apiankoski', 50, 'joki', [
    forest(0, 110, 50, 12, 26, 8, 77), R(130, 24, 130, 26), R(270, 4, 8, 46), R(290, 14, 7, 36), R(310, 30, 50, 20), forest(380, 600, 50, 12, 26, 8, 78),
  ], [windowsRow(136, 30, 12, 10, 4, 4), 'M200 52c6 -4 12 -4 18 0v1.5c-6 -4 -12 -4 -18 0zM240 53c6 -4 12 -4 18 0v1.5c-6 -4 -12 -4 -18 0z']),
};
