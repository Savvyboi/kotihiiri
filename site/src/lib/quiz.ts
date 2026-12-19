// Quizzes on local democracy (/visat/), after vahtikissa.fi's games: a civics quiz on how a
// municipality decides, each answer citing the Local Government Act (kuntalaki 410/2015) or the
// glossary. Every question carries its answer, an explanation and a source, so the page works as a
// study list without JavaScript; public/quiz.js turns it into a game (one question at a time, a
// random draw per section, a score).
import { t, localePath, type Key, type Locale } from '../i18n';

type Text = Record<Locale, string>;

export interface QuizOption { id: string; label: string; lang?: string }
export interface QuizSource { href: string; label: string; external?: boolean }
export interface QuizQuestion {
  id: string; section: string; prompt: string;
  /** A line of context above the options. */
  context?: { text: string; lang?: string };
  /** A quoted passage. */
  quote?: { text: string; lang?: string };
  options: QuizOption[]; correct: string; explain: string; sources: QuizSource[];
}
export interface QuizSection { id: string; label: string }
export interface Quiz { sections: QuizSection[]; questions: QuizQuestion[] }

// ---------------------------------------------------------------------------------------------
// Civics: how a municipality decides. Facts checked against kuntalaki 410/2015 on Finlex
// (2026-12-19); section anchors are Finlex's own.

const KUNTALAKI: Record<number, string> = {
  14: 'part_2__chp_4__sec_14', 15: 'part_2__chp_4__sec_15', 16: 'part_2__chp_4__sec_16',
  20: 'part_2__chp_5__sec_20', 23: 'part_2__chp_5__sec_23', 24: 'part_2__chp_5__sec_24',
  25: 'part_2__chp_5__sec_25', 26: 'part_2__chp_5__sec_26', 32: 'part_3__chp_6__sec_32',
  39: 'part_3__chp_7__sec_39', 44: 'part_3__chp_7__sec_44', 101: 'part_5__chp_12__sec_101',
  111: 'part_6__chp_13__sec_111', 138: 'part_7__chp_16__sec_138',
};
type Ref = { law: number } | { glossary: string } | { href: string; label: Text };

function sourceOf(ref: Ref, locale: Locale): QuizSource {
  if ('law' in ref) {
    const sv = locale === 'sv';
    return {
      href: `https://www.finlex.fi/${sv ? 'sv/lagstiftning' : 'fi/lainsaadanto'}/2015/410#${KUNTALAKI[ref.law]}`,
      label: t('quiz.src.law', { n: ref.law }, locale), external: true,
    };
  }
  if ('glossary' in ref) return { href: localePath(`/sanasto/#${ref.glossary}`, locale), label: t('nav.glossary', {}, locale) };
  return { href: ref.href, label: ref.label[locale], external: true };
}

interface CivicsQuestion { id: string; section: 'who' | 'how' | 'you'; prompt: Text; options: [string, Text][]; correct: string; explain: Text; refs: Ref[] }
const o = (id: string, fi: string, sv: string, en: string): [string, Text] => [id, { fi, sv, en }];
const x = (fi: string, sv: string, en: string): Text => ({ fi, sv, en });

const CIVICS: CivicsQuestion[] = [
  // Kuka päättää kunnassa?
  { id: 'top-body', section: 'who',
    prompt: x('Mikä toimielin käyttää kunnan ylintä päätösvaltaa?', 'Vilket organ utövar kommunens högsta beslutanderätt?', 'Which body holds the highest decision-making power in a municipality?'),
    options: [o('council', 'Valtuusto', 'Fullmäktige', 'The council (valtuusto)'), o('board', 'Kunnanhallitus', 'Kommunstyrelsen', 'The executive board (kunnanhallitus)'),
      o('manager', 'Kunnanjohtaja', 'Kommundirektören', 'The chief executive'), o('committee', 'Lautakunnat', 'Nämnderna', 'The committees (lautakunnat)')],
    correct: 'council',
    explain: x('Valtuusto vastaa kunnan toiminnasta ja taloudesta ja käyttää kunnan päätösvaltaa. Se päättää muun muassa kuntastrategiasta, talousarviosta ja siitä, keitä valitaan muihin toimielimiin.',
      'Fullmäktige ansvarar för kommunens verksamhet och ekonomi och utövar kommunens beslutanderätt. Det beslutar bland annat om kommunstrategin, budgeten och vem som väljs till de andra organen.',
      'The council is responsible for the municipality’s operations and finances and uses its decision-making power. It decides on the strategy, the budget and who sits on the other bodies, among other things.'),
    refs: [{ law: 14 }, { glossary: 'valtuusto' }] },
  { id: 'tax-rate', section: 'who',
    prompt: x('Kuka päättää kunnan tuloveroprosentista?', 'Vem beslutar om kommunens inkomstskattesats?', 'Who sets the municipal income tax rate?'),
    options: [o('council', 'Kunnan valtuusto', 'Kommunfullmäktige', 'The municipal council'), o('parliament', 'Eduskunta', 'Riksdagen', 'Parliament'),
      o('board', 'Kunnanhallitus', 'Kommunstyrelsen', 'The municipal executive board'), o('tax', 'Verohallinto', 'Skatteförvaltningen', 'The Tax Administration')],
    correct: 'council',
    explain: x('Valtuuston on päätettävä tuloveroprosentista ja kiinteistöveroprosenteista viimeistään talousarvion hyväksymisen yhteydessä. Siksi veroprosentti vaihtelee kunnasta toiseen.',
      'Fullmäktige ska besluta om inkomstskattesatsen och fastighetsskattesatserna senast när budgeten godkänns. Därför varierar skattesatsen mellan kommunerna.',
      'The council must set the income tax rate and the property tax rates no later than when it approves the budget. That is why the rate differs from one municipality to the next.'),
    refs: [{ law: 111 }] },
  { id: 'board', section: 'who',
    prompt: x('Mikä on kunnanhallituksen tehtävä?', 'Vad är kommunstyrelsens uppgift?', 'What does the municipal executive board do?'),
    options: [o('prepare', 'Valmistelee valtuuston päätökset ja panee ne täytäntöön', 'Bereder fullmäktiges beslut och verkställer dem', 'Prepares the council’s decisions and puts them into effect'),
      o('elect', 'Valitsee valtuutetut', 'Väljer fullmäktigeledamöterna', 'Elects the councillors'),
      o('appeal', 'Ratkaisee valitukset kunnan päätöksistä', 'Avgör besvär över kommunens beslut', 'Rules on appeals against the municipality’s decisions')],
    correct: 'prepare',
    explain: x('Kunnanhallitus vastaa kunnan hallinnosta ja taloudenhoidosta sekä valtuuston päätösten valmistelusta, täytäntöönpanosta ja laillisuuden valvonnasta. Valituksista päättää hallinto-oikeus.',
      'Kommunstyrelsen ansvarar för förvaltningen och ekonomin samt för beredningen och verkställigheten av fullmäktiges beslut och för laglighetskontrollen. Besvär avgörs av förvaltningsdomstolen.',
      'The board runs the administration and finances, and prepares, carries out and checks the legality of the council’s decisions. Appeals go to the administrative court.'),
    refs: [{ law: 39 }, { glossary: 'hallitus' }] },
  { id: 'mayor', section: 'who',
    prompt: x('Helsingissä, Tampereella ja Turussa on kunnanjohtajan sijasta pormestari. Kuka pormestari on?', 'Helsingfors, Tammerfors och Åbo har en borgmästare i stället för en kommundirektör. Vem är borgmästaren?', 'Helsinki, Tampere and Turku have a mayor instead of a chief executive. Who is the mayor?'),
    options: [o('chair', 'Valtuuston valitsema luottamushenkilö, joka johtaa kunnanhallitusta', 'En förtroendevald som fullmäktige väljer och som leder kommunstyrelsen', 'An elected official chosen by the council who chairs the executive board'),
      o('state', 'Valtion nimittämä virkamies', 'En tjänsteman som staten utnämner', 'A civil servant appointed by the state'),
      o('direct', 'Suoralla kansanvaalilla valittu kaupungin johtaja', 'En stadschef som väljs i direkt folkval', 'A city leader chosen in a direct popular vote')],
    correct: 'chair',
    explain: x('Pormestari on kunnan luottamushenkilö, joka toimii kunnanhallituksen puheenjohtajana. Pormestarin valitsee valtuusto enintään valtuuston toimikaudeksi; suoraa pormestarinvaalia Suomessa ei ole.',
      'Borgmästaren är en förtroendevald som är ordförande för kommunstyrelsen. Fullmäktige väljer borgmästaren för högst sin egen mandatperiod; direkta borgmästarval finns inte i Finland.',
      'The mayor is an elected official who chairs the executive board. The council elects the mayor for at most its own term; Finland has no direct mayoral elections.'),
    refs: [{ law: 44 }] },
  { id: 'council-size', section: 'who',
    prompt: x('Kuka päättää, montako valtuutettua kuntaan valitaan?', 'Vem beslutar hur många fullmäktigeledamöter som väljs?', 'Who decides how many councillors a municipality elects?'),
    options: [o('council', 'Valtuusto itse, lain vähimmäismäärää noudattaen', 'Fullmäktige självt, med lagens minimiantal som golv', 'The council itself, at no less than the legal minimum'),
      o('ministry', 'Oikeusministeriö', 'Justitieministeriet', 'The Ministry of Justice'), o('board', 'Kunnanhallitus', 'Kommunstyrelsen', 'The executive board')],
    correct: 'council',
    explain: x('Valtuusto päättää valtuutettujen määrästä. Laki asettaa vähimmäismäärän asukasluvun mukaan: esimerkiksi yli 500 000 asukkaan kunnassa vähintään 79. Määrä on aina pariton.',
      'Fullmäktige beslutar om antalet ledamöter. Lagen anger ett minimiantal efter invånarantal: till exempel minst 79 i en kommun med över 500 000 invånare. Antalet är alltid udda.',
      'The council decides. The law sets a minimum by population, for example at least 79 in a municipality of over 500,000, and the number is always odd.'),
    refs: [{ law: 16 }] },
  { id: 'welfare', section: 'who',
    prompt: x('Kuka järjestää sosiaali- ja terveyspalvelut sekä pelastustoimen vuoden 2023 alusta (Helsinkiä lukuun ottamatta)?', 'Vem ordnar social- och hälsovården samt räddningsväsendet sedan början av 2023 (utom i Helsingfors)?', 'Who has organised health and social services and rescue services since the start of 2023 (outside Helsinki)?'),
    options: [o('region', 'Hyvinvointialue', 'Välfärdsområdet', 'The wellbeing services county'), o('municipality', 'Kunta', 'Kommunen', 'The municipality'),
      o('kela', 'Kela', 'FPA', 'Kela (social insurance)')],
    correct: 'region',
    explain: x('Sosiaali- ja terveyspalvelut ja pelastustoimi siirtyivät kunnilta 21 hyvinvointialueelle 1.1.2023. Helsinki järjestää ne edelleen itse, ja siksi Helsingin pöytäkirjoissa näkyy sosiaali-, terveys- ja pelastuslautakunta.',
      'Social- och hälsovården och räddningsväsendet flyttades från kommunerna till 21 välfärdsområden den 1 januari 2023. Helsingfors ordnar dem fortfarande själv, och därför finns en social-, hälsovårds- och räddningsnämnd i stadens protokoll.',
      'Health and social services and rescue services moved from the municipalities to 21 wellbeing services counties on 1 January 2023. Helsinki still runs them itself, which is why its minutes include a social services, health care and rescue committee.'),
    refs: [{ href: 'https://www.finlex.fi/fi/lainsaadanto/2021/611', label: x('Laki hyvinvointialueesta 611/2021', 'Lag om välfärdsområden 611/2021', 'Act on Wellbeing Services Counties 611/2021') }] },
  // Miten päätös syntyy?
  { id: 'term', section: 'how',
    prompt: x('Kuinka pitkä on valtuuston toimikausi?', 'Hur lång är fullmäktiges mandatperiod?', 'How long is a council’s term?'),
    options: [o('2', '2 vuotta', '2 år', '2 years'), o('3', '3 vuotta', '3 år', '3 years'), o('4', '4 vuotta', '4 år', '4 years'), o('5', '5 vuotta', '5 år', '5 years')],
    correct: '4',
    explain: x('Toimikausi on neljä vuotta ja alkaa vaalivuoden kesäkuun alusta. Edelliset kuntavaalit pidettiin keväällä 2025.',
      'Mandatperioden är fyra år och börjar i juni valåret. De senaste kommunalvalen hölls våren 2025.',
      'The term is four years and starts at the beginning of June in the election year. The last municipal elections were held in spring 2025.'),
    refs: [{ law: 15 }] },
  { id: 'committees', section: 'how',
    prompt: x('Miten kunnanhallituksen ja lautakuntien jäsenet valitaan?', 'Hur väljs ledamöterna i kommunstyrelsen och nämnderna?', 'How are the members of the executive board and the committees chosen?'),
    options: [o('council', 'Valtuusto valitsee heidät kesäkuun kokouksessaan', 'Fullmäktige väljer dem på sitt möte i juni', 'The council elects them at its June meeting'),
      o('direct', 'Kuntavaaleissa suoralla vaalilla', 'Direkt i kommunalvalet', 'Directly, in the municipal elections'),
      o('manager', 'Kunnanjohtaja nimittää heidät', 'Kommundirektören utnämner dem', 'The chief executive appoints them')],
    correct: 'council',
    explain: x('Kunnanhallituksen, tarkastuslautakunnan, muiden lautakuntien ja valiokuntien jäsenet valitaan kesäkuussa pidettävässä valtuuston kokouksessa, yleensä valtuuston toimikaudeksi.',
      'Ledamöterna i kommunstyrelsen, revisionsnämnden, de andra nämnderna och utskotten väljs på fullmäktiges möte i juni, i regel för fullmäktiges mandatperiod.',
      'The members of the board, the audit committee, the other committees and sub-committees are elected at the council’s June meeting, usually for the council’s term.'),
    refs: [{ law: 32 }, { glossary: 'lautakunta' }] },
  { id: 'public-meetings', section: 'how',
    prompt: x('Saako kuka tahansa seurata valtuuston kokousta?', 'Får vem som helst följa fullmäktiges möte?', 'Can anyone follow a council meeting?'),
    options: [o('yes', 'Kyllä, ellei käsitellä salassa pidettävää asiaa', 'Ja, om inte ett sekretessbelagt ärende behandlas', 'Yes, unless a confidential matter is being discussed'),
      o('members', 'Ei, vain valtuutetut ja viranhaltijat', 'Nej, bara ledamöterna och tjänsteinnehavarna', 'No, only councillors and officials'),
      o('minutes', 'Ei, vain pöytäkirja on julkinen', 'Nej, bara protokollet är offentligt', 'No, only the minutes are public')],
    correct: 'yes',
    explain: x('Valtuuston kokoukset ovat julkisia, ja monet kaupungit lähettävät ne verkossa. Muiden toimielinten, kuten lautakuntien, kokoukset ovat julkisia vain, jos toimielin niin päättää; niiden pöytäkirjat ovat silti nähtävillä.',
      'Fullmäktiges möten är offentliga, och många städer sänder dem på nätet. Andra organs möten, som nämndernas, är offentliga bara om organet beslutar det; deras protokoll är ändå tillgängliga.',
      'Council meetings are public, and many cities stream them. Meetings of other bodies, such as committees, are public only if the body decides so, though their minutes are still published.'),
    refs: [{ law: 101 }] },
  { id: 'return', section: 'how',
    prompt: x('Valtuustossa äänestetään palautusehdotuksesta, ja palautus voittaa. Mitä asialle tapahtuu?', 'Fullmäktige röstar om återremiss, och återremissen vinner. Vad händer med ärendet?', 'The council votes on a motion to send an item back, and the motion wins. What happens to the item?'),
    options: [o('back', 'Se valmistellaan uudelleen ja tuodaan myöhemmin takaisin', 'Det bereds på nytt och tas upp senare', 'It is prepared again and comes back later'),
      o('rejected', 'Se hylätään lopullisesti', 'Det förkastas slutgiltigt', 'It is rejected for good'),
      o('approved', 'Se hyväksytään ilman muutoksia', 'Det godkänns utan ändringar', 'It is approved unchanged')],
    correct: 'back',
    explain: x('Palautus tarkoittaa, että asiasta ei vielä päätetä, vaan se palautetaan valmisteluun. Siksi palautusäänestyksen Ei-ääni ei tarkoita asian vastustamista.',
      'Återremiss betyder att ärendet inte avgörs ännu utan skickas tillbaka till beredningen. En nej-röst i en sådan omröstning betyder alltså inte att man motsätter sig ärendet.',
      'Sending back means no decision is taken yet and the item returns to preparation. So a “no” in such a vote does not mean opposing the item itself.'),
    refs: [{ glossary: 'palautus' }] },
  { id: 'seconding', section: 'how',
    prompt: x('Valtuutettu tekee vastaehdotuksen, mutta kukaan ei kannata sitä. Mitä tapahtuu?', 'En ledamot lägger ett motförslag, men ingen understöder det. Vad händer?', 'A councillor makes a counter-proposal, but nobody seconds it. What happens?'),
    options: [o('lapse', 'Siitä ei äänestetä', 'Det tas inte upp till omröstning', 'It is not put to a vote'),
      o('vote', 'Siitä äänestetään silti', 'Det röstas om ändå', 'It is voted on anyway'),
      o('chair', 'Puheenjohtaja päättää, hyväksytäänkö se', 'Ordföranden avgör om det godkänns', 'The chair decides whether to adopt it')],
    correct: 'lapse',
    explain: x('Ehdotus tarvitsee kannatuksen toiselta jäseneltä, jotta siitä äänestetään. Kannattamaton ehdotus raukeaa, ja se mainitaan pöytäkirjassa.',
      'Ett förslag måste understödas av en annan ledamot för att tas upp till omröstning. Ett förslag som inte understöds förfaller, och det nämns i protokollet.',
      'A proposal needs a second from another member to go to a vote. An unseconded proposal lapses, and the minutes say so.'),
    refs: [{ glossary: 'kannatus' }, { glossary: 'vastaehdotus' }] },
  // Miten voit vaikuttaa?
  { id: 'vote-age', section: 'you',
    prompt: x('Minkä ikäisenä saa äänestää kuntavaaleissa?', 'Hur gammal måste man vara för att rösta i kommunalvalet?', 'How old must you be to vote in municipal elections?'),
    options: [o('16', '16 vuotta', '16 år', '16'), o('18', '18 vuotta viimeistään vaalipäivänä', '18 år senast på valdagen', '18 by election day'), o('20', '20 vuotta', '20 år', '20')],
    correct: '18',
    explain: x('Äänioikeus on henkilöllä, joka täyttää 18 vuotta viimeistään vaalipäivänä ja jonka kotikunta kyseinen kunta on 51. päivänä ennen vaaleja. Nuoret voivat vaikuttaa jo ennen sitä esimerkiksi nuorisovaltuustossa.',
      'Rösträtt har den som fyller 18 år senast på valdagen och vars hemkommun kommunen är 51 dagar före valet. Unga kan påverka redan innan dess, till exempel i ungdomsfullmäktige.',
      'You can vote if you turn 18 by election day and the municipality is your municipality of residence 51 days before the election. Younger people can take part earlier, for example through the youth council.'),
    refs: [{ law: 20 }] },
  { id: 'eu-citizen', section: 'you',
    prompt: x('Saako Suomessa asuva Ruotsin kansalainen äänestää kuntavaaleissa?', 'Får en svensk medborgare som bor i Finland rösta i kommunalvalet?', 'Can a Swedish citizen living in Finland vote in municipal elections?'),
    options: [o('yes', 'Kyllä, jos hänen kotikuntansa on kyseinen kunta', 'Ja, om kommunen är hens hemkommun', 'Yes, if the municipality is their municipality of residence'),
      o('no', 'Ei, vain Suomen kansalaiset saavat äänestää', 'Nej, bara finska medborgare får rösta', 'No, only Finnish citizens can vote'),
      o('ten', 'Vain jos hän on asunut Suomessa kymmenen vuotta', 'Bara om hen har bott i Finland i tio år', 'Only after living in Finland for ten years')],
    correct: 'yes',
    explain: x('Kuntavaaleissa äänioikeus on Suomen, muun EU-maan, Islannin ja Norjan kansalaisilla, joiden kotikunta kunta on. Muiden maiden kansalaisilta laki edellyttää lisäksi, että kotikunta on ollut Suomessa kaksi vuotta.',
      'I kommunalvalet har medborgare i Finland, andra EU-länder, Island och Norge rösträtt i sin hemkommun. För medborgare i andra länder kräver lagen dessutom att de har haft hemkommun i Finland i två år.',
      'Citizens of Finland, other EU countries, Iceland and Norway can vote in their municipality of residence. For citizens of other countries, the law also requires two years of residence in Finland.'),
    refs: [{ law: 20 }] },
  { id: 'initiative', section: 'you',
    prompt: x('Kuka saa tehdä kunnalle aloitteen?', 'Vem får lämna ett initiativ till kommunen?', 'Who can make an initiative to the municipality?'),
    options: [o('anyone', 'Kunnan asukas, kunnassa toimiva yhteisö tai palvelun käyttäjä', 'En kommuninvånare, en sammanslutning i kommunen eller en tjänsteanvändare', 'A resident, an organisation in the municipality or a user of the service'),
      o('councillor', 'Vain valtuutettu', 'Bara en fullmäktigeledamot', 'Only a councillor'),
      o('citizen', 'Vain täysi-ikäinen Suomen kansalainen', 'Bara en myndig finsk medborgare', 'Only an adult Finnish citizen')],
    correct: 'anyone',
    explain: x('Aloitteen saa tehdä kunnan asukas, kunnassa toimiva yhteisö tai säätiö, kiinteistön omistaja ja palvelun käyttäjä. Tekijälle on kerrottava, mitä aloitteen johdosta tehtiin, ja valtuustolle aloitteet raportoidaan kerran vuodessa. Valtuutettujen omat aloitteet ovat valtuustoaloitteita.',
      'Initiativ får lämnas av invånare, sammanslutningar och stiftelser i kommunen, fastighetsägare och tjänsteanvändare. Initiativtagaren ska få veta vilka åtgärder initiativet ledde till, och fullmäktige får en redovisning en gång om året. Ledamöternas egna initiativ är fullmäktigemotioner.',
      'Residents, local organisations and foundations, property owners and service users can all make initiatives. The authors must be told what was done about it, and the council gets a report once a year. Councillors’ own initiatives are council motions.'),
    refs: [{ law: 23 }, { glossary: 'aloite' }] },
  { id: 'referendum', section: 'you',
    prompt: x('Sitooko kunnallisen kansanäänestyksen tulos valtuustoa?', 'Är resultatet av en kommunal folkomröstning bindande för fullmäktige?', 'Is the result of a municipal referendum binding on the council?'),
    options: [o('advisory', 'Ei, kansanäänestys on neuvoa-antava', 'Nej, folkomröstningen är rådgivande', 'No, the referendum is advisory'),
      o('binding', 'Kyllä, aina', 'Ja, alltid', 'Yes, always'),
      o('turnout', 'Vain jos äänestysprosentti on yli 50', 'Bara om valdeltagandet är över 50 procent', 'Only if turnout is over 50 per cent')],
    correct: 'advisory',
    explain: x('Valtuusto voi päättää kansanäänestyksen järjestämisestä, mutta äänestys on neuvoa-antava: lopullisen päätöksen tekee valtuusto.',
      'Fullmäktige kan besluta att ordna en folkomröstning, men den är rådgivande: det slutliga beslutet fattar fullmäktige.',
      'The council can decide to hold a referendum, but it is advisory: the final decision stays with the council.'),
    refs: [{ law: 24 }] },
  { id: 'referendum-initiative', section: 'you',
    prompt: x('Kuinka suuri osa asukkaista tarvitaan kansanäänestysaloitteeseen?', 'Hur stor andel av invånarna behövs för ett folkomröstningsinitiativ?', 'What share of residents is needed for a referendum initiative?'),
    options: [o('1', '1 %', '1 %', '1%'), o('2', '2 %', '2 %', '2%'), o('4', '4 % yli 15-vuotiaista', '4 % av dem som fyllt 15', '4% of residents aged 15 or over'), o('10', '10 %', '10 %', '10%')],
    correct: '4',
    explain: x('Kansanäänestysaloitteen voi tehdä vähintään neljä prosenttia 15 vuotta täyttäneistä asukkaista. Valtuuston on viipymättä päätettävä, järjestetäänkö äänestys.',
      'Ett folkomröstningsinitiativ kan lämnas av minst fyra procent av de invånare som fyllt 15 år. Fullmäktige ska utan dröjsmål besluta om omröstningen ordnas.',
      'At least four per cent of residents aged 15 or over can make a referendum initiative. The council must then decide without delay whether to hold the vote.'),
    refs: [{ law: 25 }] },
  { id: 'youth-council', section: 'you',
    prompt: x('Minkä vaikuttajaryhmän jokaisen kunnan on asetettava nuorille?', 'Vilket påverkansorgan måste varje kommun tillsätta för unga?', 'Which body must every municipality set up for young people?'),
    options: [o('youth', 'Nuorisovaltuuston', 'Ungdomsfullmäktige', 'A youth council'), o('school', 'Koululautakunnan', 'En skolnämnd', 'A school committee'),
      o('none', 'Ei mitään, se on vapaaehtoista', 'Inget, det är frivilligt', 'None, it is optional')],
    correct: 'youth',
    explain: x('Kunnanhallituksen on asetettava nuorisovaltuusto tai vastaava nuorten vaikuttajaryhmä. Samoin jokaisessa kunnassa on oltava vanhusneuvosto ja vammaisneuvosto.',
      'Kommunstyrelsen ska tillsätta ett ungdomsfullmäktige eller en motsvarande påverkansgrupp för unga. På samma sätt ska varje kommun ha ett äldreråd och ett råd för personer med funktionsnedsättning.',
      'The executive board must set up a youth council or a similar group for young people. Every municipality must likewise have a council for older people and a disability council.'),
    refs: [{ law: 26 }] },
  { id: 'appeal', section: 'you',
    prompt: x('Kunnan toimielimen päätös on mielestäsi väärä. Missä ajassa oikaisuvaatimus on tehtävä?', 'Du anser att ett kommunalt organs beslut är fel. Inom vilken tid ska en omprövningsbegäran göras?', 'You think a municipal body’s decision is wrong. How long do you have to request a review (oikaisuvaatimus)?'),
    options: [o('7', '7 päivää', '7 dagar', '7 days'), o('14', '14 päivää', '14 dagar', '14 days'), o('30', '30 päivää', '30 dagar', '30 days'), o('60', '60 päivää', '60 dagar', '60 days')],
    correct: '14',
    explain: x('Oikaisuvaatimus on tehtävä 14 päivän ja kunnallisvalitus 30 päivän kuluessa päätöksen tiedoksisaannista. Ohjeet ovat pöytäkirjan lopussa.',
      'En omprövningsbegäran ska göras inom 14 dagar och kommunalbesvär inom 30 dagar från delfåendet av beslutet. Anvisningarna finns i slutet av protokollet.',
      'A request for review must be made within 14 days, and a municipal appeal within 30 days, of being notified of the decision. The instructions are at the end of the minutes.'),
    refs: [{ law: 138 }] },
];

const CIVICS_SECTIONS: { id: string; key: Key }[] = [
  { id: 'who', key: 'quiz.civics.who' }, { id: 'how', key: 'quiz.civics.how' }, { id: 'you', key: 'quiz.civics.you' },
];

export function civicsQuiz(locale: Locale): Quiz {
  return {
    sections: CIVICS_SECTIONS.map((s) => ({ id: s.id, label: t(s.key, {}, locale) })),
    questions: CIVICS.map((q) => ({
      id: q.id, section: q.section, prompt: q.prompt[locale], correct: q.correct, explain: q.explain[locale],
      options: q.options.map(([id, label]) => ({ id, label: label[locale] })),
      sources: q.refs.map((r) => sourceOf(r, locale)),
    })),
  };
}
