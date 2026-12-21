# Koti / hem: a theme that changes with the municipality

**2026-12-21: koti is the site's look.** At Savvas's request koti became the main (and only) theme.
Every page links its municipality's `/koti/<id>.css` (else Suomi's), and the header's theme buttons
are now **Vaalea / Ljust / Light**, **Tumma / Mörkt / Dark** and **Pehmeä / Mjukt / Soft**, all
in koti colours. The old light, dark and cadmium-red city colours (`themes.css`) are gone. With no
pick the system decides light or dark; its "less contrast" setting picks soft, and its "more
contrast" setting still gives the black-and-white high-contrast colours of `global.css`, which have
no button any more.

**Soft (low contrast)** is derived from each light palette by `softColours()` in `src/lib/koti.ts`:
a greyer paper (the palette's own band colour toward warm grey), a lighter panel, ink eased toward
the paper until body text is about 7:1, muted text, links and vote colours about 4.7–5:1, rules
3.6:1, and a field mixed toward grey only as far as white text on it stays at AA even at 75 % opacity
(the header's lead and notes are dimmed white), the zip lightened to 3.2:1 against it. It is for readers who find black on white glaring (light sensitivity, migraine, some dyslexic
readers). Every pair is still checked against AA by `npm run check:koti`.

The text below is the original 2026-12-10 design, when koti was a fourth theme button.

Added 2026-12-10 at Savvas's request: a fourth theme beside light, dark and high contrast, called
**Koti** in Finnish, **Hem** in Swedish and **Local** in English. Its colours and drawings follow
the municipality being read, taken from that place's architecture, cityscape and nature. Light or
dark still follows the system setting; both are checked against WCAG 2.2 AA.

Code: `src/lib/koti.ts` (palettes, drawings, generator), `src/lib/koti-landmarks.ts` (43 municipalities' own scenes), `src/lib/koti-draw.ts` (drawing helpers), `src/pages/koti/[id].css.ts` (one small
stylesheet per municipality, `/koti/<id>.css`, fetched only by readers who pick the theme),
`src/styles/koti.css` (the shapes), `Base.astro` (the button and loading), and
`scripts/check-koti-contrast.mjs` (`npm run check:koti`; fails the run if any pair is below AA).

## What changes

1. **Colours.** The header's colour field, the zip, paper, panels, tints, links, text and borders.
   Vote colours stay green and red, always with their numbers and words.
2. **A drawing along the foot of the page header**: the skyline or landscape of the place, in a
   darker shade of the field with small details in the accent colour. Decorative, a CSS
   background, never read out; it sits below the text so text contrast is untouched.
3. **The rule under section and ledger titles** takes a pattern of the place: waves, brick bond,
   spruce tops, a runway line, the aurora, battlements, furrows, a shoreline, river bends, fells.
4. **Corners.** Helsinki 2 px (cut granite), Espoo 10 px (Aalto's soft curves), Vantaa 6 px,
   Turku 3 px, the rest square.
5. The header rests on a 4 px rule in the field colour.

## The six cities

| City | Idea | Field | Accent | Drawing | Rule |
|---|---|---|---|---|---|
| Helsinki | Granite, copper and the sea | `#134a70` Baltic blue | `#8fd1bd` verdigris of the cathedral's copper domes | Cathedral over Senate Square, Jugend blocks, the railway station's granite clock tower, a ferry, granite shore, waves | Waves |
| Espoo | Forest, rock and Aalto's brick | `#1f4a37` Nuuksio spruce | `#e08a5f` Otaniemi red brick | Spruce forest on granite, the fan of Aalto's Otaniemi auditorium, Dipoli's rock-and-copper roof, Tapiola's central tower, the shore | Spruce tops |
| Tampere | Red brick, chimneys and the rapids | `#8f2e1c` factory brick | `#8cc3e6` Näsijärvi blue | Pyynikki ridge with Näsinneula, saw-tooth mills and chimneys along the Tammerkoski, the bridge, the rapids | Brick bond |
| Vantaa | River, fields and the runway | `#0e5a5e` the Vantaanjoki | `#f0b43c` runway lights and rapeseed fields | Sipoonkorpi forest edge, Heureka's sphere, a barn on the fields, the control tower and terminal, a plane climbing, the river | Runway centre line |
| Oulu | Delta, tar and northern lights | `#17324a` Bothnian Bay at dusk | `#63d3a6` aurora | Pikisaari's tarred wooden houses, the cathedral's spire, Aalto's silo at Toppilansalmi, delta islands, the aurora | Aurora ribbon |
| Turku | The Aura, the cathedral and the castle | `#2c2f6e` deep blue of the arms and the river at dusk | `#e0b34a` the arms' gold | The cathedral's tower, riverside blocks, a bridge, the medieval castle at the river mouth, the Föri ferry | Battlements |

National pages ("Suomi"): lake blue `#1d4a80`, birch-white accent, the lake landscape.

Each city also has its own paper and panel tints (Helsinki granite white, Tampere warm brick paper,
Oulu ice, Turku limestone) and a dark version with the same field.

## Municipalities with a drawing of their own

Savvas asked (2026-12-10) for landscapes of their own wherever a place is recognizable. These 43
municipalities have a header scene drawn for them (`src/lib/koti-landmarks.ts`); their colours,
paper and rule still come from the coat of arms and the landscape below. The other 47 keep their
landscape's drawing.

| Municipality | Scene |
|---|---|
| Forssa | Puuvillatehtaan tiilirakennukset ja Loimijoki |
| Hamina | Ympyräkaupungin raatihuone ja bastioni |
| Hollola | Hollolan keskiaikainen kivikirkko harjulla |
| Hyvinkää | Hyvinkään kirkon pyramidi ja höyryveturi |
| Hämeenlinna | Hämeen linna ja Aulangon näkötorni |
| Imatra | Imatrankoski, Valtionhotelli ja Vuoksenniskan kirkko |
| Joensuu | Saarisen raatihuone, kirkko ja Pielisjoki |
| Jyväskylä | Harju ja Vesilinna, Jyväsjärven Kuokkalan silta |
| Jämsä | Himoksen rinteet ja Päijänne |
| Järvenpää | Ainola Tuusulanjärven rannalla |
| Kajaani | Kajaanin linnan rauniot, kirkko ja koski |
| Kalajoki | Kalajoen hiekkasärkät ja meri |
| Kemi | Jäänmurtaja Sampo ja Kemin kirkko |
| Kokkola | Neristanin puutalot ja Kokkolan kirkko |
| Kotka | Satamanosturit, kirkko ja meri |
| Kouvola | Verlan puuhiomo ja Kymijoki |
| Kuopio | Puijon torni ja Kallaveden saaret |
| Kuusamo | Rukatunturi hiihtohisseineen |
| Lahti | Salpausselän hyppyrimäet, radiomastot ja Sibeliustalo |
| Lappeenranta | Linnoitus, ortodoksinen kirkko ja Saimaan höyrylaiva |
| Liminka | Liminganlahden lintutorni, pellot ja muuttolinnut |
| Lohja | Pyhän Laurin kivikirkko ja Lohjanjärvi |
| Loviisa | Loviisan kirkon kaksoistornit ja Svartholman merilinnoitus |
| Maarianhamina | Parkki Pommern Länsisatamassa |
| Mikkeli | Naisvuoren näkötorni ja tuomiokirkko |
| Mustasaari | Raippaluodon silta Merenkurkun saaristossa |
| Muurame | Aallon Muuramen kirkko kampanileineen |
| Naantali | Luostarikirkko, vanha puukaupunki ja Muumitalo |
| Paimio | Paimion parantola metsän keskellä |
| Parainen | Kalkkilouhoksen penkereet, kivikirkko ja saaristo |
| Pietarsaari | Strengbergin tupakkatehdas ja Skatan puutalot |
| Pori | Yyterin dyynit ja Mäntyluodon satama |
| Porvoo | Tuomiokirkko Kirkkomäellä, punaiset ranta-aitat ja vanha silta |
| Raahe | Vanha Raahe, kirkko ja terästehdas |
| Raasepori | Raaseporin linnanrauniot ja Tammisaaren saaristo |
| Rauma | Vanhan Rauman puutalot ja Pyhän Ristin kirkko |
| Rovaniemi | Jätkänkynttilä-silta, Ounasvaara ja Kemijoki |
| Savonlinna | Olavinlinna Saimaan saarella |
| Seinäjoki | Lakeuden Risti ja Aalto-keskus |
| Sotkamo | Vuokatinvaara ja järvet |
| Tornio | Tornion puukirkko ja Tornionjoki |
| Vaasa | Kolminaisuudenkirkko, kaupunki ja Merenkurkun luodot |
| Valkeakoski | Paperitehdas ja Apiankoski |

Not drawn yet, for want of one landmark that reads as a silhouette: most of the Helsinki and Turku
commuter towns and the smaller inland towns. Adding one is one entry in `LANDMARKS`.

## Every other municipality: the generator

Two facts make a palette for each of the other 90:

- **The colour of its coat of arms** (punainen, sininen, vihreä, musta) gives the field, links and
  tints. `scripts/koti-tinctures.mjs` reads it from the arms SVG; it misreads arms whose field is a
  metal (gold or silver), so the table in `KOTI_PLACES` was checked against the arms by eye
  (14 corrected, e.g. Turku, Pori, Pietarsaari, Kuopio, Lahti).
- **Its landscape**, one of six, gives the paper, accent, drawing and rule:

| Landscape | Drawing | Accent | Rule | Examples |
|---|---|---|---|---|
| saaristo, sea and archipelago | Wooded skerries, lighthouse, sail, waves | sea foam `#9fd6e6` | Waves | Porvoo, Kotka, Rauma, Vaasa, Parainen |
| järvi, lakes | Far shore of spruces, a red cottage and sauna by a jetty | lake blue `#8ec3ea` | Shoreline and reflection | Jyväskylä, Kuopio, Savonlinna, Mikkeli |
| joki, river valley | Wooded banks, a mill, a stone bridge, the river | `#8fd6c1` | River bends | Joensuu, Tornio, Imatra, Nokia |
| lakeus, Ostrobothnian plain | Open fields to the horizon with hay barns and a church | straw `#e9c75b` | Furrows | Seinäjoki, Lapua, Kauhava, Loimaa |
| harju, ridge and forest | An esker carrying dense spruce forest | lichen `#b5d48f` | Spruce tops | Lahti, Hyvinkää, Kangasala, Hollola |
| tunturi, fells | Rounded fells, snow, forest at their feet, aurora | snow lilac `#d4ccf5` | Fells | Rovaniemi, Kuusamo, Sotkamo (Vuokatti) |

The landscape of each municipality is a first pass by hand, from what the place is best known for;
corrections are one line each in `KOTI_PLACES`.

## Accessibility

- `npm run check:koti` checks 97 palettes × light, dark and soft × 21 pairs: text, muted text, links and
  vote colours on paper, panels and tints at 4.5:1; white on the field at 4.5:1; the zip against
  the field and rules against paper at 3:1. All pass.
- Drawings and rule patterns are CSS backgrounds and carry no information.
- The high-contrast theme is not overridden by the system's "more contrast" setting while koti is
  picked (the reader chose koti); picking Kontrasti switches back.
- Without JavaScript, or until the stylesheet arrives, the page shows the ordinary colours.

## Sources (research, 2026-12-10)

- Helsinki: [Finnair Blue Wings, seven buildings that define Helsinki](https://www.finnair.com/en/bluewings/destinations/architecture-of-helsinki--seven-designs-that-define-the-city-3018334): granite railway station, white cathedral with green copper domes, Jugend façades, granite bedrock.
- Espoo: [Visit Espoo, architecture gems](https://www.visitespoo.fi/en/visitor/see-do/sights-attractions/architecture-gems-espoo): Aalto's Otaniemi, Dipoli (rock, concrete, copper, wood), Tapiola garden city, Haltia in Nuuksio; [Espoo, natural sites](https://www.espoo.fi/en/sports-and-nature/explore-nature/natural-sites-espoo).
- Tampere: [Visit Tampere, industrial heritage](https://visittampere.fi/en/articles/industrial-heritage/): red-brick mills along the Tammerkoski, the Tampella (104 m) and Frenckell chimneys, Näsijärvi.
- Vantaa: [City of Vantaa, seven major areas](https://www.vantaa.fi/en/node/13916): Vantaanjoki and Keravanjoki, Sipoonkorpi, fields of Kivistö, Heureka, Aviapolis.
- Oulu: [City of Oulu, Oulujoki delta](https://www.ouka.fi/en/oulujoki-river-delta): the delta, Aalto's silo at Toppilansalmi; [Pikisaari wooden town](https://visitfinland.com/es/product/559e94ca-8520-4e85-a5c0-6d6d9c8aeead/wooden-old-town-in-pikisaari-island).
- Turku: [Visit Turku, architectural treasures](https://en.visitturku.fi/architectural-treasures-from-turku-to-the-paimio-sanatorium-unesco); [Turku Castle](https://www.finnisharchitecture.fi/projects/turku-castle).
- Coats of arms: the files already in `public/images/cities/` (Wikimedia Commons, public domain).
