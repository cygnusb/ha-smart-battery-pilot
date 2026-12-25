/* Smart Battery Pilot Lovelace card.
 *
 * Five views over the same plan, each giving every unit its own panel and
 * its own scale:
 *
 *   tracks  (default) price / PV + consumption / SOC, stacked
 *   balance           price / PV minus consumption / SOC - what the optimizer
 *                     actually plans against
 *   bars              price as bars in the colour of the planned action /
 *                     PV + consumption / SOC
 *   flow              price as a colour band over the action ribbon / PV up
 *                     and consumption down / SOC across 0-100 %
 *   compact           status, three tiles (four with a car session), SOC and
 *                     a price sparkline
 *
 * With EV charging on the plan, bars and flow add a lane for the car's
 * energy under the price.
 *
 * type: custom:smart-battery-pilot-card
 * entity: sensor.<...>_charge_plan   (auto-discovered if omitted/wrong)
 * view: tracks | balance | bars | flow | compact   (optional, default tracks)
 */

// Action keys as they arrive in the charge_plan slots; ACTIONS drives the legend
// order, "auto" is the implicit default and therefore not listed in the legend.
const ACTIONS = ["charge", "idle", "export"];

const TRANSLATIONS = {
  en: {
    action_charge: "Charge",
    action_idle: "Blocked",
    action_export: "Export",
    action_auto: "Auto",
    price: "Price",
    soc: "SOC",
    soc_forecast: "SOC forecast",
    consumption: "Consumption",
    pv: "PV",
    pv_now: "PV now",
    net_demand: "Net demand",
    energy: "Energy",
    balance: "Balance",
    surplus: "Surplus",
    deficit: "Deficit",
    next_change: "Next change",
    from_battery: "From battery",
    charge_power: "Charge power",
    entity_missing: "Entity {entity} not found, and no charge plan entity was detected.",
    no_plan: "No valid charge plan (error: {error})",
    unknown: "unknown",
    next_at: "{action} at {time}",
    ev: "EV",
    ev_charging: "EV charging",
    ev_limit: "evcc limit",
    ev_held: "held",
    ev_battery_held: "Battery held for EV",
    ev_src_plan: "plan",
    ev_src_smart_cost: "cheap price",
    ev_src_now: "now",
    ev_src_charging: "charging",
    ev_unplugged: "not plugged in",
    ev_idle: "no charging planned",
    ev_offline: "evcc not reachable",
    ev_below_limit: "below evcc limit",
    soc_reserve: "Reserve",
    soc_ceiling: "Max",
  },
  de: {
    action_charge: "Laden",
    action_idle: "Gesperrt",
    action_export: "Einspeisen",
    action_auto: "Auto",
    price: "Preis",
    soc: "SOC",
    soc_forecast: "SOC-Prognose",
    consumption: "Verbrauch",
    pv: "PV",
    pv_now: "PV aktuell",
    net_demand: "Netto-Bedarf",
    energy: "Energie",
    balance: "Bilanz",
    surplus: "Überschuss",
    deficit: "Defizit",
    next_change: "Nächster Wechsel",
    from_battery: "Aus dem Speicher",
    charge_power: "Ladeleistung",
    entity_missing: "Entity {entity} nicht gefunden und keine Ladeplan-Entity erkannt.",
    no_plan: "Kein gültiger Ladeplan (Fehler: {error})",
    unknown: "unbekannt",
    next_at: "{action} um {time}",
    ev: "E-Auto",
    ev_charging: "E-Auto lädt",
    ev_limit: "evcc-Grenze",
    ev_held: "gehalten",
    ev_battery_held: "Hausakku für das E-Auto gehalten",
    ev_src_plan: "Plan",
    ev_src_smart_cost: "günstiger Preis",
    ev_src_now: "sofort",
    ev_src_charging: "lädt",
    ev_unplugged: "nicht eingesteckt",
    ev_idle: "keine Ladung geplant",
    ev_offline: "evcc nicht erreichbar",
    ev_below_limit: "unter evcc-Grenze",
    soc_reserve: "Reserve",
    soc_ceiling: "Max",
  },
  da: {
    action_charge: "Lad",
    action_idle: "Blokeret",
    action_export: "Salg",
    action_auto: "Auto",
    price: "Pris",
    soc: "SOC",
    soc_forecast: "SOC-prognose",
    consumption: "Forbrug",
    pv: "PV",
    pv_now: "PV nu",
    net_demand: "Nettobehov",
    energy: "Energi",
    balance: "Balance",
    surplus: "Overskud",
    deficit: "Underskud",
    next_change: "Næste skift",
    from_battery: "Fra batteriet",
    charge_power: "Ladeeffekt",
    entity_missing: "Entiteten {entity} blev ikke fundet, og ingen ladeplan-entitet blev registreret.",
    no_plan: "Ingen gyldig ladeplan (fejl: {error})",
    unknown: "ukendt",
    next_at: "{action} kl. {time}",
    ev: "Elbil",
    ev_charging: "Elbil lader",
    ev_limit: "evcc-grænse",
    ev_held: "holdt",
    ev_battery_held: "Husbatteri holdt til elbilen",
    ev_src_plan: "plan",
    ev_src_smart_cost: "billig pris",
    ev_src_now: "nu",
    ev_src_charging: "lader",
    ev_unplugged: "ikke tilsluttet",
    ev_idle: "ingen opladning planlagt",
    ev_offline: "evcc kan ikke nås",
    ev_below_limit: "under evcc-grænse",
    soc_reserve: "Reserve",
    soc_ceiling: "Maks",
  },
  et: {
    action_charge: "Laadimine",
    action_idle: "Blokeeritud",
    action_export: "Müük",
    action_auto: "Auto",
    price: "Hind",
    soc: "SOC",
    soc_forecast: "SOC-i prognoos",
    consumption: "Tarbimine",
    pv: "PV",
    pv_now: "PV praegu",
    net_demand: "Netovajadus",
    energy: "Energia",
    balance: "Bilanss",
    surplus: "Ülejääk",
    deficit: "Puudujääk",
    next_change: "Järgmine muutus",
    from_battery: "Akust",
    charge_power: "Laadimisvõimsus",
    entity_missing: "Olemit {entity} ei leitud ja laadimisplaani olemit ei tuvastatud.",
    no_plan: "Kehtiv laadimisplaan puudub (viga: {error})",
    unknown: "teadmata",
    next_at: "{action} kell {time}",
    ev: "Elektriauto",
    ev_charging: "Elektriauto laeb",
    ev_limit: "evcc piir",
    ev_held: "hoitud",
    ev_battery_held: "Koduaku hoitud elektriauto jaoks",
    ev_src_plan: "plaan",
    ev_src_smart_cost: "odav hind",
    ev_src_now: "kohe",
    ev_src_charging: "laeb",
    ev_unplugged: "pole ühendatud",
    ev_idle: "laadimist pole planeeritud",
    ev_offline: "evcc pole kättesaadav",
    ev_below_limit: "alla evcc piiri",
    soc_reserve: "Reserv",
    soc_ceiling: "Maks",
  },
  fi: {
    action_charge: "Lataa",
    action_idle: "Estetty",
    action_export: "Myynti",
    action_auto: "Auto",
    price: "Hinta",
    soc: "SOC",
    soc_forecast: "SOC-ennuste",
    consumption: "Kulutus",
    pv: "PV",
    pv_now: "PV nyt",
    net_demand: "Nettotarve",
    energy: "Energia",
    balance: "Tase",
    surplus: "Ylijäämä",
    deficit: "Vajaus",
    next_change: "Seuraava muutos",
    from_battery: "Akusta",
    charge_power: "Latausteho",
    entity_missing: "Entiteettiä {entity} ei löytynyt, eikä lataussuunnitelman entiteettiä havaittu.",
    no_plan: "Ei kelvollista lataussuunnitelmaa (virhe: {error})",
    unknown: "tuntematon",
    next_at: "{action} klo {time}",
    ev: "Sähköauto",
    ev_charging: "Sähköauto latautuu",
    ev_limit: "evcc-raja",
    ev_held: "pidetty",
    ev_battery_held: "Kotiakku pidetty sähköautolle",
    ev_src_plan: "suunnitelma",
    ev_src_smart_cost: "halpa hinta",
    ev_src_now: "heti",
    ev_src_charging: "latautuu",
    ev_unplugged: "ei kytketty",
    ev_idle: "ei suunniteltua latausta",
    ev_offline: "evcc ei vastaa",
    ev_below_limit: "alle evcc-rajan",
    soc_reserve: "Varaus",
    soc_ceiling: "Maks",
  },
  lt: {
    action_charge: "Įkrauti",
    action_idle: "Blokuota",
    action_export: "Pardavimas",
    action_auto: "Auto",
    price: "Kaina",
    soc: "SOC",
    soc_forecast: "SOC prognozė",
    consumption: "Suvartojimas",
    pv: "PV",
    pv_now: "PV dabar",
    net_demand: "Grynasis poreikis",
    energy: "Energija",
    balance: "Balansas",
    surplus: "Perteklius",
    deficit: "Trūkumas",
    next_change: "Kitas pokytis",
    from_battery: "Iš baterijos",
    charge_power: "Įkrovimo galia",
    entity_missing: "Objektas {entity} nerastas, ir įkrovimo plano objektas neaptiktas.",
    no_plan: "Nėra galiojančio įkrovimo plano (klaida: {error})",
    unknown: "nežinoma",
    next_at: "{action} {time}",
    ev: "Elektromobilis",
    ev_charging: "Elektromobilis kraunasi",
    ev_limit: "evcc riba",
    ev_held: "laikoma",
    ev_battery_held: "Namų baterija laikoma elektromobiliui",
    ev_src_plan: "planas",
    ev_src_smart_cost: "pigi kaina",
    ev_src_now: "dabar",
    ev_src_charging: "kraunasi",
    ev_unplugged: "neprijungtas",
    ev_idle: "įkrovimas nesuplanuotas",
    ev_offline: "evcc nepasiekiamas",
    ev_below_limit: "žemiau evcc ribos",
    soc_reserve: "Rezervas",
    soc_ceiling: "Maks.",
  },
  lv: {
    action_charge: "Uzlāde",
    action_idle: "Bloķēts",
    action_export: "Pārdošana",
    action_auto: "Auto",
    price: "Cena",
    soc: "SOC",
    soc_forecast: "SOC prognoze",
    consumption: "Patēriņš",
    pv: "PV",
    pv_now: "PV tagad",
    net_demand: "Neto pieprasījums",
    energy: "Enerģija",
    balance: "Bilance",
    surplus: "Pārpalikums",
    deficit: "Iztrūkums",
    next_change: "Nākamā maiņa",
    from_battery: "No baterijas",
    charge_power: "Uzlādes jauda",
    entity_missing: "Entītija {entity} nav atrasta, un uzlādes plāna entītija netika atklāta.",
    no_plan: "Nav derīga uzlādes plāna (kļūda: {error})",
    unknown: "nezināms",
    next_at: "{action} plkst. {time}",
    ev: "Elektroauto",
    ev_charging: "Elektroauto lādējas",
    ev_limit: "evcc robeža",
    ev_held: "noturēts",
    ev_battery_held: "Mājas akumulators noturēts elektroauto",
    ev_src_plan: "plāns",
    ev_src_smart_cost: "lēta cena",
    ev_src_now: "tūlīt",
    ev_src_charging: "lādējas",
    ev_unplugged: "nav pievienots",
    ev_idle: "uzlāde nav plānota",
    ev_offline: "evcc nav sasniedzams",
    ev_below_limit: "zem evcc robežas",
    soc_reserve: "Rezerve",
    soc_ceiling: "Maks.",
  },
  nb: {
    action_charge: "Lad",
    action_idle: "Blokkert",
    action_export: "Innmating",
    action_auto: "Auto",
    price: "Pris",
    soc: "SOC",
    soc_forecast: "SOC-prognose",
    consumption: "Forbruk",
    pv: "PV",
    pv_now: "PV nå",
    net_demand: "Nettobehov",
    energy: "Energi",
    balance: "Balanse",
    surplus: "Overskudd",
    deficit: "Underskudd",
    next_change: "Neste endring",
    from_battery: "Fra batteriet",
    charge_power: "Ladeeffekt",
    entity_missing: "Entiteten {entity} ble ikke funnet, og ingen ladeplan-entitet ble oppdaget.",
    no_plan: "Ingen gyldig ladeplan (feil: {error})",
    unknown: "ukjent",
    next_at: "{action} kl. {time}",
    ev: "Elbil",
    ev_charging: "Elbil lader",
    ev_limit: "evcc-grense",
    ev_held: "holdt",
    ev_battery_held: "Husbatteri holdt for elbilen",
    ev_src_plan: "plan",
    ev_src_smart_cost: "billig pris",
    ev_src_now: "nå",
    ev_src_charging: "lader",
    ev_unplugged: "ikke tilkoblet",
    ev_idle: "ingen lading planlagt",
    ev_offline: "evcc svarer ikke",
    ev_below_limit: "under evcc-grense",
    soc_reserve: "Reserve",
    soc_ceiling: "Maks",
  },
  nl: {
    action_charge: "Laden",
    action_idle: "Geblokkeerd",
    action_export: "Terugleveren",
    action_auto: "Auto",
    price: "Prijs",
    soc: "SOC",
    soc_forecast: "SOC-prognose",
    consumption: "Verbruik",
    pv: "PV",
    pv_now: "PV nu",
    net_demand: "Nettovraag",
    energy: "Energie",
    balance: "Balans",
    surplus: "Overschot",
    deficit: "Tekort",
    next_change: "Volgende wissel",
    from_battery: "Uit de accu",
    charge_power: "Laadvermogen",
    entity_missing: "Entiteit {entity} niet gevonden en geen laadplan-entiteit gedetecteerd.",
    no_plan: "Geen geldig laadplan (fout: {error})",
    unknown: "onbekend",
    next_at: "{action} om {time}",
    ev: "EV",
    ev_charging: "EV laadt",
    ev_limit: "evcc-limiet",
    ev_held: "vastgehouden",
    ev_battery_held: "Thuisaccu vastgehouden voor de EV",
    ev_src_plan: "plan",
    ev_src_smart_cost: "lage prijs",
    ev_src_now: "nu",
    ev_src_charging: "laadt",
    ev_unplugged: "niet aangesloten",
    ev_idle: "geen laden gepland",
    ev_offline: "evcc niet bereikbaar",
    ev_below_limit: "onder evcc-limiet",
    soc_reserve: "Reserve",
    soc_ceiling: "Max",
  },
  sv: {
    action_charge: "Ladda",
    action_idle: "Blockerad",
    action_export: "Sälj",
    action_auto: "Auto",
    price: "Pris",
    soc: "SOC",
    soc_forecast: "SOC-prognos",
    consumption: "Förbrukning",
    pv: "PV",
    pv_now: "PV nu",
    net_demand: "Nettobehov",
    energy: "Energi",
    balance: "Balans",
    surplus: "Överskott",
    deficit: "Underskott",
    next_change: "Nästa byte",
    from_battery: "Från batteriet",
    charge_power: "Laddeffekt",
    entity_missing: "Entiteten {entity} hittades inte, och ingen laddplansentitet upptäcktes.",
    no_plan: "Ingen giltig laddplan (fel: {error})",
    unknown: "okänd",
    next_at: "{action} kl. {time}",
    ev: "Elbil",
    ev_charging: "Elbil laddar",
    ev_limit: "evcc-gräns",
    ev_held: "hålls",
    ev_battery_held: "Husbatteri hålls för elbilen",
    ev_src_plan: "plan",
    ev_src_smart_cost: "lågt pris",
    ev_src_now: "nu",
    ev_src_charging: "laddar",
    ev_unplugged: "inte ansluten",
    ev_idle: "ingen laddning planerad",
    ev_offline: "evcc kan inte nås",
    ev_below_limit: "under evcc-gräns",
    soc_reserve: "Reserv",
    soc_ceiling: "Max",
  },
};

const DEFAULT_LANGUAGE = "en";

// Home Assistant labels Norwegian "nb", but a browser may report "no"/"nn".
// Without this they would fall back to English on a card whose Norwegian
// strings are right there.
const LANGUAGE_ALIASES = { no: "nb", nn: "nb" };

// Rescan interval when no plan entity has been found yet. `set hass` runs on
// every state change in the whole system, so scanning every call is wasteful.
const ENTITY_RESCAN_MS = 5000;

// Prices are never converted: they come in the currency the plan reports
// (Home Assistant's own, as a fallback). The euro keeps its sign, any other
// currency shows its ISO code - "SEK/kWh". Plans from before the attribute
// existed were always in euros.
function priceUnit(attrs, hass) {
  const code = (attrs && attrs.currency) || (hass && hass.config && hass.config.currency);
  if (typeof code !== "string" || !/^[A-Z]{3}$/.test(code) || code === "EUR") return "€/kWh";
  return `${code}/kWh`;
}

// Home Assistant's timezone, not the browser's: a phone roaming abroad would
// otherwise label the day separators and slot times an hour or more off.
function resolveTimeZone(hass) {
  const tz = hass && hass.config && hass.config.time_zone;
  if (!tz) return undefined;
  try {
    new Intl.DateTimeFormat("en", { timeZone: tz });
    return tz;
  } catch (err) {
    return undefined;
  }
}

// HA's own language wins; fall back to the browser and finally to English.
// "de-CH" and friends resolve via their base tag. `lang` picks the translation,
// `locale` keeps the region for dates and times: "en-GB" reads the "en" strings,
// but formatting with a bare "en" would print American dates and AM/PM.
function resolveLanguage(hass) {
  const candidates = [
    hass && hass.locale && hass.locale.language,
    hass && hass.language,
    typeof navigator !== "undefined" ? navigator.language : null,
  ];
  for (const candidate of candidates) {
    if (!candidate) continue;
    const base = String(candidate).split("-")[0];
    const lang = [candidate, base, LANGUAGE_ALIASES[base]].find((l) => l && TRANSLATIONS[l]);
    if (lang) return { lang, locale: isLocale(candidate) ? candidate : lang };
  }
  return { lang: DEFAULT_LANGUAGE, locale: DEFAULT_LANGUAGE };
}

function isLocale(tag) {
  try {
    return Intl.getCanonicalLocales(tag).length > 0;
  } catch (err) {
    return false;
  }
}

// 12 or 24 hours, by the same rules as Home Assistant's own frontend: the
// profile's explicit choice, else the habit of its language or, for "system",
// of the browser. Read from the profile's language even when the card has no
// translation for it.
function resolveHourCycle(hass, fallback) {
  const profile = (hass && hass.locale) || {};
  if (profile.time_format === "12") return "h12";
  if (profile.time_format === "24") return "h23";
  let locale = isLocale(profile.language) ? profile.language : fallback;
  if (profile.time_format === "system") locale = undefined;
  const { hour12 } = new Intl.DateTimeFormat(locale, { hour: "numeric" }).resolvedOptions();
  return hour12 ? "h12" : "h23";
}

// Entity ids and coordinator error codes end up in innerHTML.
function esc(value) {
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// One scale per drawing surface. The card used to stack a price axis, an SOC
// axis and an unlabeled kWh band on a single plot, which meant PV and
// consumption were normalized against the PV maximum - on a strong PV day that
// pressed a perfectly correct consumption curve onto the baseline. Every view
// below gives each unit its own panel and its own y scale.
//
// Everything here is measured in CSS pixels of the card as the dashboard
// actually lays it out. The chart used to be drawn into a fixed 480-unit
// viewBox stretched to 100 % width, which made it an image rather than a
// layout: a card twice as wide got twice the font size, twice the stroke
// width and twice the height whether or not any of that was wanted, and the
// height could not be chosen at all. Measuring first and rendering at a scale
// of exactly 1 keeps the type at the size it was designed at, and lets extra
// width and extra height buy resolution instead of magnification.
const PAD_R = 16;
const AXIS_H = 24; // hour labels, plus the date under a day separator
const PANEL_LABEL_H = 14; // the unit caption sitting above each panel
const PANEL_GAP = 9; // clear air between one panel and the next caption
const RIBBON_GAP = 4; // and between the action ribbon and the first caption
const MIN_PANEL_H = 30; // below this a panel has no room left for its curve
const MIN_CHART_H = 120; // an explicit `height:` under this is not a chart
const FALLBACK_W = 480; // nothing to measure yet: first paint, or a test shim
const MIN_W = 220; // and a card narrower than this is drawn as if it were
const NARROW_W = 360; // below this the y-axis gutter gives back some width
const TILES_NARROW_W = 420; // and below this the compact view's figures shrink
const TILE_ROW_H = 54; // one row of the narrow tile strip, for getCardSize
const MIN_TICK_PX = 30; // horizontal room one hour label needs to stand alone
const DATE_LABEL_PX = 48; // and what the date under a day separator needs
const TICK_STEPS_H = [1, 2, 3, 6, 12];

// clipPath ids have to be unique across every card on the dashboard.
let clipSeq = 0;

// Area fills, strongest along the curve and fading out towards the baseline,
// so the line carries the value and the fill only says which side of it is
// "inside". A flat wash at the strength the line needs turned the orange and
// amber areas into a muddy brown block on a dark theme. Each entry is
// [colour, opacity at the curve, opacity at the far edge]; the negative
// balance runs the other way, its curve being the bottom of its area.
const AREA_GRADIENTS = {
  price: ["#eb6834", 0.26, 0.02],
  pv: ["#eda100", 0.36, 0.04],
  soc: ["#2a78d6", 0.3, 0.03],
  balpos: ["#2a78d6", 0.34, 0.04],
  balneg: ["#d03b3b", 0.04, 0.34],
  cons: ["#1baf7a", 0.05, 0.4],
};

function gradientDefs(gid) {
  let out = "<defs>";
  for (const [key, [color, from, to]] of Object.entries(AREA_GRADIENTS)) {
    out +=
      `<linearGradient id="${gid}-${key}" x1="0" y1="0" x2="0" y2="1">` +
      `<stop offset="0" stop-color="${color}" stop-opacity="${from}"/>` +
      `<stop offset="1" stop-color="${color}" stop-opacity="${to}"/>` +
      `</linearGradient>`;
  }
  return out + "</defs>";
}

const VIEWS = ["tracks", "balance", "bars", "flow", "compact"];

// Fixed-height lanes. The price band in the flow view keeps a row above it
// for the peak and trough figures and carries the action ribbon below it;
// the EV lane is tall enough for its bars and a kWh figure over each.
const STRIP_LABEL_H = 12;
const STRIP_H = 22;
const STRIP_RIBBON_H = 7;
const EV_LANE_H = 30;
const DEFAULT_VIEW = "tracks";

// Panels top to bottom per view, with the share of the free vertical space
// each one claims. The action ribbon sits above the first panel; the x-axis
// labels go under the last one. `height` is the automatic sizing curve: a
// gentle growth with width between two hard stops, so a full-width panel card
// becomes a wide chart rather than a wall of one.
const LAYOUTS = {
  tracks: {
    ribbon: 15,
    panels: [
      { key: "price", weight: 60 },
      { key: "energy", weight: 58 },
      { key: "soc", weight: 58 },
    ],
    height: { base: 184, perPx: 0.2, min: 236, max: 440 },
  },
  balance: {
    ribbon: 15,
    panels: [
      { key: "price", weight: 60 },
      { key: "balance", weight: 58 },
      { key: "soc", weight: 58 },
    ],
    height: { base: 184, perPx: 0.2, min: 236, max: 440 },
  },
  // Each price bar takes the colour of the action planned for its slot, which
  // is what the ribbon says, so these two views go without one.
  bars: {
    ribbon: 0,
    panels: [
      { key: "pricebars", weight: 72 },
      { key: "evlane", fixed: EV_LANE_H, ev: true },
      { key: "energy", weight: 50 },
      { key: "soc", weight: 50 },
    ],
    height: { base: 196, perPx: 0.2, min: 250, max: 460 },
  },
  flow: {
    ribbon: 0,
    panels: [
      { key: "pricestrip", fixed: STRIP_LABEL_H + STRIP_H + 3 + STRIP_RIBBON_H },
      { key: "evlane", fixed: EV_LANE_H, ev: true },
      { key: "flow", weight: 60 },
      { key: "soc100", weight: 60 },
    ],
    height: { base: 184, perPx: 0.2, min: 236, max: 440 },
  },
  compact: {
    ribbon: 18,
    panels: [
      { key: "soc", weight: 76 },
      { key: "price", weight: 30 },
    ],
    height: { base: 120, perPx: 0.15, min: 158, max: 300 },
  },
};

// Turn a view spec into concrete pixel geometry at one size. The ribbon, the
// caption above each panel and the hour-label strip cost a fixed number of
// pixels whatever the card size; the remainder is shared out by weight, so a
// taller card draws taller curves rather than more white space.
//
// A panel with `fixed` keeps that height and stays out of the share-out; one
// marked `ev` only exists while the plan has EV charging on it.
function buildLayout(spec, width, height, withEv = false) {
  const padL = width < NARROW_W ? 34 : 42;
  const plotW = Math.max(60, width - padL - PAD_R);
  const specs = spec.panels.filter((panel) => !panel.ev || withEv);
  const n = specs.length;
  const top = 6 + spec.ribbon + (spec.ribbon ? RIBBON_GAP : 0);
  const fixed = specs.reduce((sum, panel) => sum + (panel.fixed || 0), 0);
  const flexible = specs.filter((panel) => !panel.fixed).length;
  const chrome = top + n * PANEL_LABEL_H + (n - 1) * PANEL_GAP + AXIS_H + fixed;
  const budget = Math.max(flexible * MIN_PANEL_H, height - chrome);
  const weights = specs.reduce((sum, panel) => sum + (panel.fixed ? 0 : panel.weight), 0);
  const heights = specs.map((panel) =>
    panel.fixed || Math.max(MIN_PANEL_H, Math.round((budget * panel.weight) / weights))
  );
  // Rounding each panel independently loses up to a pixel per panel, which is
  // enough to make `height: 300` render 302. The last flexible panel absorbs
  // the drift.
  const drift = budget - heights.reduce((sum, h, i) => sum + (specs[i].fixed ? 0 : h), 0);
  let absorb = heights.length - 1;
  while (absorb > 0 && specs[absorb].fixed) absorb -= 1;
  heights[absorb] = Math.max(MIN_PANEL_H, heights[absorb] + drift);
  const panels = [];
  let y = top + PANEL_LABEL_H;
  specs.forEach((panel, i) => {
    panels.push({ key: panel.key, y, h: heights[i] });
    y += heights[i] + PANEL_GAP + PANEL_LABEL_H;
  });
  const last = panels[panels.length - 1];
  return {
    width,
    padL,
    plotW,
    ribbon: { y: 6, h: spec.ribbon },
    panels,
    // Rounding and the per-panel minimum can both push the stack past the
    // height that was asked for. The viewBox follows the panels rather than
    // the other way round, so nothing is ever clipped.
    height: last.y + last.h + AXIS_H,
  };
}

// `height:` accepts a number of pixels, a "320px" string, or a percentage of
// the box the dashboard gives the card - Home Assistant's sections view hands
// out a fixed row height that the chart should grow into. Anything else, and
// anything that would leave no room to draw, falls back to automatic sizing.
function parseHeight(value, available) {
  if (value === undefined || value === null || value === "") return null;
  const num = parseFloat(value);
  if (!Number.isFinite(num) || num <= 0) return null;
  if (typeof value === "string" && value.trim().endsWith("%")) {
    const px = Math.round((available * num) / 100);
    return px >= MIN_CHART_H ? px : null;
  }
  return Math.max(MIN_CHART_H, Math.round(num));
}

// One tick roughly every 29px, so a panel that was made taller gains
// resolution. At the sizes the card drew before this returns the counts it
// always had: three on a 58px panel, two on a 30px one.
function tickCount(h) {
  return Math.max(2, Math.min(7, 1 + Math.round(h / 29)));
}

function niceTickStep(range, maxTicks) {
  const raw = range / maxTicks;
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  for (const m of [1, 2, 2.5, 5, 10]) {
    if (raw <= m * mag) return m * mag;
  }
  return 10 * mag;
}

// Household consumption for a slot: the optimizer reports demand net of PV,
// which goes negative whenever the sun covers the house.
function slotConsumption(slot) {
  return Math.max(0, (slot.net_demand_kwh || 0) + (slot.pv_kwh || 0));
}

// PV minus consumption: what the balance view draws, and exactly the quantity
// the optimizer plans against.
function slotBalance(slot) {
  return (slot.pv_kwh || 0) - slotConsumption(slot);
}

// EV energy planned into a slot. The ev_* keys only exist when an EV source
// is configured; anything below this is rounding noise, not a charging
// window, and a plan without one renders exactly as it did before EV support.
const EV_MIN_KWH = 0.05;

function slotEv(slot) {
  const kwh = Number(slot.ev_kwh);
  return Number.isFinite(kwh) ? kwh : 0;
}

// A number, or null for anything that is not one. Number(null) is 0, which
// would turn a missing price limit into a limit of zero.
function finiteOrNull(value) {
  if (value === null || value === undefined || value === "") return null;
  const num = Number(value);
  return Number.isFinite(num) ? num : null;
}

// Consecutive slots for which `test` holds, as runs of slots.
function slotRuns(slots, test) {
  const runs = [];
  let run = null;
  for (const slot of slots) {
    if (test(slot)) {
      if (!run) runs.push((run = []));
      run.push(slot);
    } else {
      run = null;
    }
  }
  return runs;
}

// Shipped only with a plan that has EV charging on it. Teal sits between the
// consumption green and the SOC blue; leaning towards the blue keeps the
// charging band apart from the green consumption curve running through it,
// and as a 12 % wash with dashed edges it does not read as the SOC either.
// The fourth tile only exists with a car session, so its grid lives here too.
const EV_STYLES = `
          .evwin { fill: #0f9fb5; fill-opacity: 0.12; stroke: none; }
          .evedge { stroke: #0f9fb5; stroke-width: 1; stroke-dasharray: 3 2; opacity: 0.75; }
          .evlimit { stroke: #0f9fb5; stroke-width: 1.2; stroke-dasharray: 5 3; }
          .evheld { fill: none; stroke: #2a78d6; stroke-width: 3.5; stroke-linecap: round;
                    stroke-linejoin: round; }
          .dirlbl.ev { fill: #0f9fb5; }
          .next.ev { color: #0f9fb5; }
          .ev-i { background: rgba(15, 159, 181, 0.12); border: 1px solid #0f9fb5; }
          .lg .evlim-i { width: 14px; height: 0; border-top: 2px dashed #0f9fb5; border-radius: 0; }
          .tiles.four { grid-template-columns: repeat(4, 1fr); }
          .tiles.four.narrow { grid-template-columns: repeat(2, 1fr); }
          .tile.ev .tl { color: #0f9fb5; }
          .ax.pl.ev { fill: #0f9fb5; opacity: 1; }
          .evbar { fill: #0f9fb5; }
          .dirlbl.ev.small { font-size: 9px; }
          .dot.ev { fill: #0f9fb5; }
          .evbelow { fill: #0f9fb5; stroke: var(--card-background-color, #fff); stroke-width: 1.2; }
          .lg .evbelow-i { width: 8px; height: 8px; border-radius: 50%; background: #0f9fb5; }`;

class SmartBatteryPilotCard extends HTMLElement {
  setConfig(config) {
    if (!config || typeof config !== "object") {
      throw new Error("smart-battery-pilot-card: invalid config");
    }
    this._config = config;
    this._renderedState = null;
    // A view chosen in the card editor resets whatever the in-card toggle had
    // switched to; the config is the authority whenever it is re-applied.
    this._viewOverride = null;
  }

  // "tracks" (default), "balance" or "compact". An unknown value in the YAML
  // draws the default rather than an empty card - a typo in a dashboard should
  // not cost the user their plan.
  _view() {
    if (this._viewOverride && VIEWS.includes(this._viewOverride)) return this._viewOverride;
    const wanted = this._config && this._config.view;
    return VIEWS.includes(wanted) ? wanted : DEFAULT_VIEW;
  }

  // --- sizing -------------------------------------------------------------

  connectedCallback() {
    // Home Assistant never tells a card how wide it ended up, and the same
    // card is asked to fill a 300px phone column and a 1600px panel view, so
    // the only way to draw at a scale of 1 is to watch the box we are given.
    // Rendering rewrites the very element being observed, hence the frame of
    // debounce and the "did the box actually move" test in _onResize.
    if (this._resizeObserver || typeof ResizeObserver === "undefined") return;
    this._resizeObserver = new ResizeObserver(() => {
      if (this._resizeFrame) return;
      this._resizeFrame = requestAnimationFrame(() => {
        this._resizeFrame = 0;
        this._onResize();
      });
    });
    this._resizeObserver.observe(this);
    // The card's own height is its content height, so it only ever confirms
    // what we just drew. The box the dashboard actually offers is the
    // parent's, and that is what a percentage height has to follow.
    if (this.parentElement) this._resizeObserver.observe(this.parentElement);
  }

  disconnectedCallback() {
    if (this._resizeObserver) {
      this._resizeObserver.disconnect();
      this._resizeObserver = null;
    }
    if (this._resizeFrame) {
      cancelAnimationFrame(this._resizeFrame);
      this._resizeFrame = 0;
    }
  }

  _onResize() {
    if (!this._renderedState) return;
    const moved = Math.abs(this._measure() - (this._renderedWidth || 0)) >= 3;
    // A height in per cent is the one setting that reads the card's own box,
    // so it is also the only one that has to redraw when that box changes.
    const grew =
      this._fillsHeight() && Math.abs(this._offeredHeight() - (this._renderedHostH || 0)) >= 3;
    if (!moved && !grew) return;
    this._render(this._renderedState);
  }

  // The plot area, or the card itself before the first paint has produced
  // one. clientWidth is 0 while the card is off-DOM and undefined in the Node
  // test harness; either way the fallback draws at the size the card was
  // designed at, and the observer corrects it on the next frame.
  _measure() {
    const wrap = this.querySelector(".chartwrap");
    const w = (wrap && wrap.clientWidth) || this.clientWidth || 0;
    return w > 0 ? Math.max(MIN_W, Math.round(w)) : FALLBACK_W;
  }

  // The height the dashboard has set aside for the card, or 0 when it has set
  // none - in a masonry column or a plain div the card is as tall as it draws
  // itself, and "100 %" of that is whatever it already is.
  _offeredHeight() {
    const parent = this.parentElement;
    return (parent && parent.clientHeight) || 0;
  }

  _fillsHeight() {
    const h = this._config && this._config.height;
    return typeof h === "string" && h.trim().endsWith("%");
  }

  // Automatic height grows with width, but far more slowly than the fixed
  // aspect ratio did, and stops at the view's cap.
  _chartHeight(spec, width) {
    const available = this._offeredHeight() - (this._nonChartH || 0);
    const configured = parseHeight(this._config && this._config.height, available);
    if (configured) return configured;
    const auto = spec.height.base + spec.height.perPx * width;
    return Math.round(Math.min(spec.height.max, Math.max(spec.height.min, auto)));
  }

  set hass(hass) {
    this._hass = hass;
    const { lang, locale } = resolveLanguage(hass);
    const hourCycle = resolveHourCycle(hass, locale);
    const tz = resolveTimeZone(hass);
    const state = this._resolveState();
    const pvState = this._livePvState(state);
    // plan, live PV, language, time format and timezone unchanged - keep DOM (and tooltip)
    if (
      state === this._renderedState &&
      pvState === this._renderedPv &&
      lang === this._lang &&
      locale === this._locale &&
      hourCycle === this._hourCycle &&
      tz === this._tz &&
      !this._renderedSlotIsOver()
    )
      return;
    this._lang = lang;
    this._locale = locale;
    this._hourCycle = hourCycle;
    this._tz = tz;
    this._renderedState = state;
    this._renderedPv = pvState;
    this._render(state);
  }

  // True once the slot the DOM was drawn for has ended.
  //
  // The plan sensor's state and attributes are the same on both sides of a
  // slot boundary - the plan itself did not change - so Home Assistant fires
  // no state_changed event for it and the comparison above would hold the
  // stale action chip and "now" marker until the next coordinator refresh,
  // up to 30 minutes into a 15-minute slot. Comparing one cached timestamp
  // keeps `set hass`, which runs on every state change in the system, O(1).
  _renderedSlotIsOver() {
    return this._renderedSlotEnd != null && Date.now() >= this._renderedSlotEnd;
  }

  // Calendar fields of `ms` as Home Assistant sees them.
  _zoned(ms) {
    if (!this._zonedFmt || this._zonedFmtTz !== this._tz) {
      this._zonedFmtTz = this._tz;
      this._zonedFmt = new Intl.DateTimeFormat("en-GB", {
        timeZone: this._tz,
        hour12: false,
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
      });
    }
    const out = {};
    for (const part of this._zonedFmt.formatToParts(new Date(ms))) {
      if (part.type !== "literal") out[part.type] = Number(part.value);
    }
    // "24:00" is how en-GB spells midnight in this configuration.
    if (out.hour === 24) out.hour = 0;
    return out;
  }

  _tr(key, vars) {
    const table = TRANSLATIONS[this._lang] || TRANSLATIONS[DEFAULT_LANGUAGE];
    let text = table[key];
    if (text === undefined) text = TRANSLATIONS[DEFAULT_LANGUAGE][key];
    if (text === undefined) return key;
    if (!vars) return text;
    return text.replace(/\{(\w+)\}/g, (match, name) =>
      vars[name] === undefined ? match : vars[name]
    );
  }

  _actionLabel(action) {
    const table = TRANSLATIONS[this._lang] || TRANSLATIONS[DEFAULT_LANGUAGE];
    return table[`action_${action}`] || action;
  }

  _fmtTime(ms) {
    return new Date(ms).toLocaleTimeString(this._locale, {
      timeZone: this._tz,
      hourCycle: this._hourCycle,
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  // The weekday is the first thing to go when the grid tightens up: on a
  // narrow card "Thu 15/1" is wider than the space between two day separators
  // and would print over its neighbours.
  _fmtDate(ms, short = false) {
    return new Date(ms).toLocaleDateString(this._locale, {
      timeZone: this._tz,
      ...(short ? {} : { weekday: "short" }),
      day: "numeric",
      month: "numeric",
    });
  }

  // Sections view. A card that declares nothing lands on the generic
  // 12-sub-column default, and a section is 12 sub-columns per macro column
  // it spans - so in a `column_span: 3` section the default fills a third of
  // it. The card is happy at any width now, so let it be dragged down to half
  // a column, and let its own height decide the row count. Users who want it
  // edge to edge set `grid_options: { columns: full }`.
  getGridOptions() {
    return { rows: "auto", min_columns: 6, min_rows: 3 };
  }

  getCardSize() {
    const view = this._view();
    const spec = LAYOUTS[view];
    const chart = this._chartHeight(spec, this._renderedWidth || FALLBACK_W);
    // Status line and legend either side of the chart, plus the tile strip
    // the compact view leads with. Home Assistant counts in 50px rows. Four
    // tiles on a narrow card wrap into two rows, which costs one more.
    let around = view === "compact" ? 96 : 48;
    if (view === "compact" && this._tilesWrap) around += TILE_ROW_H;
    return Math.max(3, Math.round((chart + around) / 50));
  }

  static _findPlanEntity(hass) {
    return Object.keys(hass.states).find(
      (id) =>
        id.startsWith("sensor.") &&
        hass.states[id].attributes &&
        hass.states[id].attributes.price_adapter !== undefined &&
        Array.isArray(hass.states[id].attributes.slots)
    );
  }

  static getStubConfig(hass) {
    const entity =
      (hass && SmartBatteryPilotCard._findPlanEntity(hass)) ||
      "sensor.smart_battery_pilot_charge_plan";
    return { entity };
  }

  _resolveState() {
    if (!this._hass || !this._config) return null;
    const configured = this._config.entity || this._foundEntity;
    let state = configured ? this._hass.states[configured] : null;
    if (!state) {
      const now = Date.now();
      if (!this._lastScan || now - this._lastScan >= ENTITY_RESCAN_MS) {
        this._lastScan = now;
        this._foundEntity = SmartBatteryPilotCard._findPlanEntity(this._hass) || null;
      }
      if (this._foundEntity) state = this._hass.states[this._foundEntity];
    }
    return state || null;
  }

  _livePvState(planState) {
    const entity =
      planState && planState.attributes && planState.attributes.pv_power_entity;
    if (!entity || !this._hass) return null;
    return this._hass.states[entity] || null;
  }

  _render(state) {
    const title = this._config.title || "Smart Battery Pilot";

    this._renderedSlotEnd = null;
    // Cleared first: the empty states below must not inherit the EV styles of
    // an earlier pass.
    this._ev = null;
    this._tilesWrap = false;
    if (!state) {
      this._html(
        title,
        `<div class="empty">${this._tr("entity_missing", {
          entity: `<code>${esc(this._config.entity || "?")}</code>`,
        })}</div>`
      );
      return;
    }
    if (!state.attributes.slots || state.attributes.slots.length === 0) {
      this._html(
        title,
        `<div class="empty">${this._tr("no_plan", {
          error: esc(state.attributes.error || this._tr("unknown")),
        })}</div>`
      );
      return;
    }

    const slots = state.attributes.slots.map((s) => ({
      ...s,
      startMs: Date.parse(s.start),
      endMs: Date.parse(s.end),
    }));
    this._slots = slots;
    this._priceUnit = priceUnit(state.attributes, this._hass);

    const view = this._view();
    const spec = LAYOUTS[view];
    const width = this._measure();
    // What the status line, tiles and legend were assumed to cost; measured
    // for real at the end of the pass, which is why a percentage height can
    // need one correcting redraw.
    this._assumedNonChartH = this._nonChartH || 0;
    const ev = this._evPlan(slots, state.attributes);
    const layout = buildLayout(spec, width, this._chartHeight(spec, width), Boolean(ev));
    this._geo = layout;
    this._renderedWidth = width;
    this._renderedHostH = this._offeredHeight();
    const first = layout.panels[0];
    const last = layout.panels[layout.panels.length - 1];
    const plotBottom = last.y + last.h;
    const H = layout.height;

    const t0 = slots[0].startMs;
    const t1 = slots[slots.length - 1].endMs;
    this._t0 = t0;
    this._t1 = t1;
    const x = (ms) => layout.padL + ((ms - t0) / (t1 - t0)) * layout.plotW;
    this._x = x;
    // Gradient ids, like clip ids, are document-wide: the card lives in the
    // light DOM next to every other card on the dashboard.
    this._gid = `sbp-g-${(clipSeq += 1)}`;

    const scales = this._buildScales(slots, state.attributes, layout, ev ? ev.limit : null, ev);
    if (ev) {
      const priceScale = scales.price || scales.pricebars;
      ev.limitShown = Boolean(priceScale && priceScale.limit !== null);
      ev.belowShown = Boolean(scales.pricestrip && ev.limit !== null);
    }
    this._ev = ev;
    // One hover dot on every curve the cursor crosses, so the price, the
    // energy and the SOC of a slot read off in one look rather than one dot
    // on the first panel and a vertical line to follow down the rest.
    this._hoverDots = this._hoverSeries(layout, scales, slots);

    let chrome = "";
    for (const panel of layout.panels) chrome += this._panelChrome(panel, scales[panel.key]);
    chrome += this._timeGrid(layout, plotBottom + 11);

    const pvMax = Math.max(...slots.map((s) => s.pv_kwh || 0));
    let marks = "";
    for (const panel of layout.panels) {
      marks += this._panelMarks(panel, scales[panel.key], slots, pvMax);
      if (ev) marks += this._evMarks(panel, scales[panel.key], ev);
    }

    const nowMs = Date.now();
    // A playhead: a pointer above the action ribbon, which is where "what
    // happens now" is answered, and a hairline down through the panels.
    let nowLine = "";
    if (nowMs >= t0 && nowMs <= t1) {
      const n = x(nowMs);
      const nx = n.toFixed(1);
      const tip = layout.ribbon.y - 1;
      nowLine =
        `<line x1="${nx}" y1="${layout.ribbon.y}" x2="${nx}" y2="${plotBottom}" class="now"/>` +
        `<path d="M${(n - 4.5).toFixed(1)},0 L${(n + 4.5).toFixed(1)},0 L${nx},${tip} Z" class="nowcap"/>`;
    }

    const current = slots.find((s) => nowMs >= s.startMs && nowMs < s.endMs);
    this._renderedSlotEnd = current ? current.endMs : null;
    const next = slots.find((s) => s.startMs > nowMs && current && s.action !== current.action);

    const statusBits = [];
    if (current) {
      statusBits.push(
        `<span class="chip ${esc(current.action)}">${esc(this._actionLabel(current.action))}</span>`
      );
    }
    if (next && view !== "compact") {
      statusBits.push(
        `<span class="next">→ ${this._tr("next_at", {
          action: esc(this._actionLabel(next.action)),
          time: this._fmtTime(next.startMs),
        })}</span>`
      );
    }
    // The compact view gives the session a tile of its own, so the status
    // line leaves it out there rather than saying it twice.
    const evSession = ev ? this._evSession(ev, state.attributes, nowMs) : null;
    if (evSession && view !== "compact") {
      statusBits.push(`<span class="next ev">${this._evStatus(evSession)}</span>`);
    }
    // With an EV source but nothing to plan, say why - so a quiet card still
    // shows that the charger is being read.
    if (!evSession) {
      const idle = this._evIdleStatus(state.attributes);
      if (idle) statusBits.push(`<span class="next">${idle}</span>`);
    }
    const pvState = this._livePvState(state);
    if (pvState && pvState.state !== "unavailable" && pvState.state !== "unknown") {
      const pvNum = Number(pvState.state);
      if (!Number.isNaN(pvNum)) {
        const unit = (pvState.attributes && pvState.attributes.unit_of_measurement) || "W";
        statusBits.push(
          `<span class="next">${this._tr("pv_now")}: ${pvNum.toFixed(0)} ${esc(unit)}</span>`
        );
      }
    }

    this._html(
      title,
      `
      <div class="status">${statusBits.join(" ")}</div>
      ${
        view === "compact"
          ? this._tiles(slots, state.attributes, current || slots[0], width, evSession)
          : ""
      }
      <div class="chartwrap">
        <svg viewBox="0 0 ${layout.width} ${H}" width="${layout.width}" height="${H}" preserveAspectRatio="xMidYMid meet">
          ${gradientDefs(this._gid)}${chrome}${ev ? this._evWindows(ev, layout) : ""}
          ${layout.ribbon.h ? this._ribbon(slots, layout.ribbon) : ""}
          ${marks}
          ${nowLine}
          <line id="sbp-cursor" x1="0" y1="${first.y}" x2="0" y2="${plotBottom}" class="cursor" style="display:none"/>
          ${this._hoverDots
            .map(
              (d, i) =>
                `<circle id="sbp-dot-${i}" r="3.5" class="dot ${d.cls}" style="display:none"/>`
            )
            .join("")}
          <rect id="sbp-hit" x="${layout.padL}" y="${first.y}" width="${layout.plotW}" height="${plotBottom - first.y}" fill="transparent"/>
        </svg>
        <div id="sbp-tip" class="tip" style="display:none"></div>
      </div>
      <div class="legend">${this._legend(view, slots, pvMax, ev)}</div>`
    );
    this._attachEvents();
  }

  // The curves a hover dot rides, panel by panel: { cls, y(slot) }.
  _hoverSeries(layout, scales, slots) {
    const pv = slots.some((s) => (s.pv_kwh || 0) > 0);
    const out = [];
    for (const panel of layout.panels) {
      const scale = scales[panel.key];
      if (panel.key === "price" || panel.key === "pricebars") {
        out.push({ cls: "price", y: (s) => scale.y(s.price) });
      } else if (panel.key === "evlane") {
        out.push({ cls: "ev", y: (s) => (slotEv(s) > EV_MIN_KWH ? scale.y(slotEv(s)) : NaN) });
      } else if (panel.key === "flow") {
        if (pv) out.push({ cls: "pv", y: (s) => scale.y(s.pv_kwh || 0) });
        out.push({ cls: "cons", y: (s) => scale.y(-slotConsumption(s)) });
      } else if (panel.key === "energy") {
        if (pv) out.push({ cls: "pv", y: (s) => scale.y(s.pv_kwh || 0) });
        out.push({ cls: "cons", y: (s) => scale.y(slotConsumption(s)) });
      } else if (panel.key === "balance") {
        out.push({
          cls: "bal",
          y: (s) => scale.y(slotBalance(s)),
          neg: (s) => slotBalance(s) < 0,
        });
      } else if (panel.key === "soc" || panel.key === "soc100") {
        out.push({ cls: "soc", y: (s) => scale.y(s.soc_forecast) });
      }
    }
    return out;
  }

  // --- scales -------------------------------------------------------------

  // `evLimit` is the EV charger's cheap-price limit, or null when the plan
  // has no EV charging on it; `ev` is the whole EV plan, for the EV lane.
  _buildScales(slots, attrs, layout, evLimit = null, ev = null) {
    const out = {};
    for (const panel of layout.panels) {
      if (panel.key === "price" || panel.key === "pricebars") {
        const prices = slots.map((s) => s.price);
        let lo = Math.min(0, ...prices);
        let hi = Math.max(...prices);
        // The charger only takes grid energy below its limit, so the limit
        // belongs on the price scale like the peak does. One further than half
        // a price span away would squash the curve to fit it, and a line
        // clamped to the panel edge would mark a price that is not the limit,
        // so that one is left off instead.
        let limit = null;
        if (evLimit !== null) {
          const reach = (hi - lo || 0.1) / 2;
          if (evLimit >= lo - reach && evLimit <= hi + reach) {
            limit = evLimit;
            lo = Math.min(lo, evLimit);
            hi = Math.max(hi, evLimit);
          }
        }
        const step = niceTickStep(hi - lo || 0.1, tickCount(panel.h));
        const bot = Math.floor(lo / step) * step;
        const top = Math.ceil((hi + step * 0.12) / step) * step;
        const ticks = [];
        for (let v = bot; v <= top + 1e-9; v += step) ticks.push(v);
        out[panel.key] = {
          y: (v) => panel.y + (1 - (v - bot) / (top - bot)) * panel.h,
          ticks,
          fmt: (v) => v.toFixed(2),
          label: `${this._tr("price")} ${this._priceUnit}`,
          limit,
        };
      } else if (panel.key === "pricestrip") {
        // No y axis: the price is the depth of the colour, cheapest slot
        // palest, so the scale is the plan's own price range.
        const prices = slots.map((s) => s.price);
        const lo = Math.min(...prices);
        const hi = Math.max(...prices);
        const stripY = panel.y + STRIP_LABEL_H;
        out.pricestrip = {
          y: () => stripY + STRIP_H / 2,
          shade: (v) => (hi > lo ? 0.1 + (0.9 * (v - lo)) / (hi - lo) : 0.55),
          lo,
          hi,
          strip: { y: stripY, h: STRIP_H },
          ribbon: { y: stripY + STRIP_H + 3, h: STRIP_RIBBON_H },
          ticks: [],
          fmt: (v) => v.toFixed(2),
          label: `${this._tr("price")} ${this._priceUnit}`,
          limit: evLimit,
        };
      } else if (panel.key === "evlane") {
        // The car's own scale: an hour of charging is several times the
        // household's, so sharing the energy panel would flatten the house.
        const max = Math.max(...slots.map(slotEv), EV_MIN_KWH);
        const span = panel.h - 10;
        out.evlane = {
          y: (v) => panel.y + panel.h - (v / max) * span,
          ticks: [0, max],
          fmt: (v) => v.toFixed(max >= 10 || v === 0 ? 0 : 1),
          label: `${this._tr("ev")} kWh`,
        };
      } else if (panel.key === "flow") {
        // PV up, consumption down, on one kWh scale symmetric about zero.
        const hi = Math.max(...slots.map((s) => Math.max(s.pv_kwh || 0, slotConsumption(s))));
        const step = niceTickStep(hi || 0.2, 2);
        const top = Math.max(step, Math.ceil((hi * 1.08) / step) * step);
        const arms = Math.max(1, Math.floor((tickCount(panel.h) - 1) / 2));
        const ticks = [];
        for (let i = arms; i >= -arms; i--) ticks.push((top * i) / arms);
        out.flow = {
          y: (v) => panel.y + panel.h / 2 - (v / top) * (panel.h / 2),
          ticks,
          fmt: (v) => (v > 0 ? "+" : "") + v.toFixed(top < 1 ? 2 : 1),
          label: `${this._tr("pv")} ↑  ${this._tr("consumption")} ↓  kWh`,
        };
      } else if (panel.key === "soc100") {
        // The whole battery, so the operating window can show as two lines
        // instead of being the axis itself.
        const lo = finiteOrNull(attrs.min_soc);
        const hi = finiteOrNull(attrs.max_soc);
        const ticks = panel.h >= 70 ? [0, 25, 50, 75, 100] : [0, 50, 100];
        out.soc100 = {
          y: (v) => panel.y + (1 - v / 100) * panel.h,
          ticks,
          fmt: (v) => `${Math.round(v)}%`,
          label: this._tr("soc"),
          window: lo !== null && hi !== null && hi > lo ? { lo, hi } : null,
        };
      } else if (panel.key === "energy") {
        const hi = Math.max(...slots.map((s) => Math.max(s.pv_kwh || 0, slotConsumption(s))));
        const step = niceTickStep(hi || 0.2, tickCount(panel.h) - 1);
        const top = Math.max(step, Math.ceil((hi * 1.06) / step) * step);
        const ticks = [];
        for (let v = 0; v <= top + 1e-9; v += step) ticks.push(v);
        out.energy = {
          y: (v) => panel.y + (1 - v / top) * panel.h,
          ticks,
          fmt: (v) => v.toFixed(top < 1 ? 2 : 1),
          label: `${this._tr("energy")} kWh`,
        };
      } else if (panel.key === "balance") {
        const hi = Math.max(...slots.map((s) => Math.abs(slotBalance(s))));
        const step = niceTickStep(hi || 0.2, 2);
        const top = Math.max(step, Math.ceil((hi * 1.08) / step) * step);
        // Symmetric about zero, so the tick count is odd by construction.
        const arms = Math.max(1, Math.floor((tickCount(panel.h) - 1) / 2));
        const ticks = [];
        for (let i = arms; i >= -arms; i--) ticks.push((top * i) / arms);
        out.balance = {
          y: (v) => panel.y + panel.h / 2 - (v / top) * (panel.h / 2),
          ticks,
          fmt: (v) => (v > 0 ? "+" : "") + v.toFixed(top < 1 ? 2 : 1),
          label: `${this._tr("balance")} kWh`,
        };
      } else if (panel.key === "soc") {
        const socs = slots.map((s) => Number(s.soc_forecast)).filter((v) => Number.isFinite(v));
        // The configured operating window when the plan sensor reports it -
        // drawing 0-100 % spends most of the panel on a range the battery is
        // never allowed to enter, which is what flattened the discharge depth
        // into a line along the top edge.
        let lo = Number(attrs.min_soc);
        let hi = Number(attrs.max_soc);
        if (!Number.isFinite(lo) || !Number.isFinite(hi) || hi <= lo) {
          lo = socs.length ? Math.min(...socs) : 0;
          hi = socs.length ? Math.max(...socs) : 100;
        }
        if (socs.length) {
          lo = Math.min(lo, ...socs);
          hi = Math.max(hi, ...socs);
        }
        // A plan that never moves the battery would otherwise magnify rounding
        // noise into a mountain range.
        if (hi - lo < 20) {
          hi = Math.min(100, (hi + lo) / 2 + 10);
          lo = Math.max(0, hi - 20);
          hi = Math.min(100, lo + 20);
        }
        // A mid tick of 52.5 renders as "53%", which reads like a measured
        // value; snap the inner ones to round numbers inside the window and
        // drop any that collide after rounding.
        const n = tickCount(panel.h);
        const seen = new Set();
        const ticks = [];
        for (let i = 0; i < n; i++) {
          const raw = lo + ((hi - lo) * i) / (n - 1);
          const v = i === 0 || i === n - 1 ? raw : Math.round(raw / 5) * 5;
          const key = Math.round(v);
          if (seen.has(key)) continue;
          seen.add(key);
          ticks.push(v);
        }
        out.soc = {
          y: (v) => panel.y + (1 - (v - lo) / (hi - lo)) * panel.h,
          ticks,
          fmt: (v) => `${Math.round(v)}%`,
          label: this._tr("soc"),
        };
      }
    }
    return out;
  }

  // --- chrome -------------------------------------------------------------

  _panelChrome(panel, scale) {
    const { padL, plotW } = this._geo;
    const caption = panel.key === "evlane" ? "ax pl ev" : "ax pl";
    // The price band is all marks: no plot box, no y grid.
    if (panel.key === "pricestrip") {
      return `<text x="${padL}" y="${panel.y - 6}" class="${caption}">${esc(scale.label)}</text>`;
    }
    let out = `<rect x="${padL}" y="${panel.y}" width="${plotW}" height="${panel.h}" class="panel"/>`;
    for (const v of scale.ticks) {
      const y = scale.y(v).toFixed(1);
      const zero = (panel.key === "balance" || panel.key === "flow") && Math.abs(v) < 1e-9;
      out += `<line x1="${padL}" y1="${y}" x2="${padL + plotW}" y2="${y}" class="grid${
        zero ? " zero" : ""
      }"/>`;
      out += `<text x="${padL - 5}" y="${(+y + 3).toFixed(1)}" class="ax pr">${esc(
        scale.fmt(v)
      )}</text>`;
    }
    return out + `<text x="${padL}" y="${panel.y - 6}" class="${caption}">${esc(scale.label)}</text>`;
  }

  // How many hours apart the vertical grid lines stand: the closest spacing
  // that still leaves every hour label room to itself. A fixed three hours
  // collided at phone widths and left a 1400px panel card looking empty.
  _tickStepHours() {
    const hours = (this._t1 - this._t0) / 3600000;
    if (!(hours > 0)) return TICK_STEPS_H[0];
    for (const step of TICK_STEPS_H) {
      if (this._geo.plotW / (hours / step) >= MIN_TICK_PX) return step;
    }
    return TICK_STEPS_H[TICK_STEPS_H.length - 1];
  }

  // A label centred on the first or last tick hangs over the edge of the
  // card - "Thu, 1/15" under the closing midnight lost half its characters.
  // Pin those to the boundary instead of centring them.
  _edge(px, halfWidth) {
    const x = Number(px);
    if (x - halfWidth < 1) return " s";
    if (x + halfWidth > this._geo.width - 1) return " e";
    return "";
  }

  // Vertical grid anchored to midnight in Home Assistant's timezone. Each
  // tick is re-snapped to the full hour so a DST change does not shear the
  // grid.
  _timeGrid(layout, labelY) {
    const HOUR = 3600000;
    const step = this._tickStepHours();
    const span = this._t1 - this._t0;
    const shortDate = this._geo.plotW / (span / (24 * HOUR)) < DATE_LABEL_PX;
    let out = "";
    const startParts = this._zoned(this._t0);
    let tick = this._t0 - ((startParts.hour % step) * 60 + startParts.minute) * 60000;
    while (tick < this._t0) tick += step * HOUR;
    for (let k = 0; tick <= this._t1 && k < 256; k++) {
      const parts = this._zoned(tick);
      if (parts.minute !== 0) tick -= parts.minute * 60000;
      const p = this._zoned(tick);
      const midnight = p.hour === 0;
      const px = this._x(tick).toFixed(1);
      for (const panel of layout.panels) {
        if (panel.key === "pricestrip") continue;
        out += `<line x1="${px}" y1="${panel.y}" x2="${px}" y2="${panel.y + panel.h}" class="grid${
          midnight ? " day" : " hr"
        }"/>`;
      }
      out += `<text x="${px}" y="${labelY}" class="ax tx${this._edge(px, 7)}">${String(
        p.hour
      ).padStart(2, "0")}</text>`;
      if (midnight) {
        const date = this._fmtDate(tick, shortDate);
        out += `<text x="${px}" y="${labelY + 10}" class="ax tx day${this._edge(
          px,
          date.length * 2.7
        )}">${esc(date)}</text>`;
      }
      tick += step * HOUR;
    }
    return out;
  }

  // Planned actions as one labeled band above the panels, instead of the pale
  // washes behind the curves that "auto" and "blocked" were told apart by.
  _ribbon(slots, ribbon, labels = true) {
    let out = "";
    let runStart = 0;
    for (let i = 0; i <= slots.length; i++) {
      if (i < slots.length && slots[i].action === slots[runStart].action) continue;
      const action = slots[runStart].action;
      const x0 = this._x(slots[runStart].startMs);
      const width = this._x(slots[i - 1].endMs) - x0;
      // A 2px gap in the card's own colour between neighbouring runs, so
      // two short runs read as two decisions rather than one smear.
      out += `<rect x="${x0.toFixed(1)}" y="${ribbon.y}" width="${Math.max(
        0,
        width - 2
      ).toFixed(1)}" height="${ribbon.h}" rx="3.5" class="band ${esc(action)}"/>`;
      if (labels && width > 46) {
        out += `<text x="${(x0 + width / 2).toFixed(1)}" y="${(
          ribbon.y +
          ribbon.h / 2 +
          3.5
        ).toFixed(1)}" class="bandtx ${esc(action)}">${esc(this._actionLabel(action))}</text>`;
      }
      runStart = i;
    }
    return out;
  }

  // --- marks --------------------------------------------------------------

  // `first` is the command the very first point gets: "M" for a standalone
  // line, "L" when the caller has already moved the pen to the baseline for a
  // filled area. Starting an area's steps with "M" opens a second subpath, and
  // the closing "Z" then draws a diagonal across the whole panel.
  _stepPath(slots, value, y, first = "M") {
    let d = "";
    slots.forEach((s, i) => {
      const yy = y(value(s)).toFixed(1);
      d += `${i ? "L" : first}${this._x(s.startMs).toFixed(1)},${yy} L${this._x(s.endMs).toFixed(
        1
      )},${yy} `;
    });
    return d;
  }

  _stepArea(slots, value, y, floor) {
    return (
      `M${this._x(slots[0].startMs).toFixed(1)},${floor.toFixed(1)} ` +
      this._stepPath(slots, value, y, "L") +
      `L${this._x(slots[slots.length - 1].endMs).toFixed(1)},${floor.toFixed(1)} Z`
    );
  }

  // A bar from the baseline to `top`, rounded at the data end only.
  _bar(x0, width, base, top, cls) {
    const w = Math.max(1, width);
    const r = Math.min(2.5, w / 2, Math.abs(base - top));
    const up = top <= base;
    const edge = up ? top + r : top - r;
    const d =
      `M${x0.toFixed(1)},${base.toFixed(1)} L${x0.toFixed(1)},${edge.toFixed(1)} ` +
      `Q${x0.toFixed(1)},${top.toFixed(1)} ${(x0 + r).toFixed(1)},${top.toFixed(1)} ` +
      `L${(x0 + w - r).toFixed(1)},${top.toFixed(1)} ` +
      `Q${(x0 + w).toFixed(1)},${top.toFixed(1)} ${(x0 + w).toFixed(1)},${edge.toFixed(1)} ` +
      `L${(x0 + w).toFixed(1)},${base.toFixed(1)} Z`;
    return `<path d="${d}" class="${cls}"/>`;
  }

  _panelMarks(panel, scale, slots, pvMax) {
    const floor = panel.y + panel.h;
    if (panel.key === "pricebars") {
      // A 2px gap between neighbours keeps 15-minute slots apart; below
      // 3px a slot is drawn edge to edge instead of as a sliver.
      const zero = scale.y(0);
      let out = "";
      for (const s of slots) {
        const x0 = this._x(s.startMs);
        const w = this._x(s.endMs) - x0;
        const gap = w >= 5 ? 2 : 0;
        out += this._bar(x0 + gap / 2, w - gap, zero, scale.y(s.price), `pbar ${esc(s.action)}`);
      }
      if (panel.h >= 50) out += this._peakLabel(slots, scale, Boolean(this._ev), true);
      return out;
    }
    if (panel.key === "pricestrip") {
      const { strip } = scale;
      let out = "";
      for (const s of slots) {
        const x0 = this._x(s.startMs);
        // A hair of overlap, or anti-aliasing leaves a seam between cells.
        const w = this._x(s.endMs) - x0 + 0.4;
        out += `<rect x="${x0.toFixed(1)}" y="${strip.y}" width="${w.toFixed(1)}" height="${
          strip.h
        }" class="pcell" fill-opacity="${scale.shade(s.price).toFixed(2)}"/>`;
      }
      out += this._ribbon(slots, scale.ribbon, false);
      return out + this._stripLabels(slots, scale);
    }
    if (panel.key === "evlane") {
      let out = "";
      for (const s of slots) {
        const kwh = slotEv(s);
        if (kwh <= EV_MIN_KWH) continue;
        const x0 = this._x(s.startMs);
        const w = this._x(s.endMs) - x0;
        const gap = w >= 5 ? 2 : 0;
        const top = scale.y(kwh);
        out += this._bar(x0 + gap / 2, w - gap, floor, top, "evbar");
        if (w >= 20) {
          out += `<text x="${(x0 + w / 2).toFixed(1)}" y="${(top - 2).toFixed(
            1
          )}" class="dirlbl ev small" text-anchor="middle">${kwh.toFixed(1)}</text>`;
        }
      }
      return out;
    }
    if (panel.key === "flow") {
      const zero = scale.y(0);
      let out = "";
      if (pvMax > 0) {
        out +=
          `<path d="${this._stepArea(slots, (s) => s.pv_kwh || 0, scale.y, zero)}" class="pvarea" fill="url(#${this._gid}-pv)"/>` +
          `<path d="${this._stepPath(slots, (s) => s.pv_kwh || 0, scale.y)}" class="pvline"/>` +
          `<text x="${this._geo.padL + this._geo.plotW - 4}" y="${(panel.y + 11).toFixed(
            1
          )}" class="dirlbl pv" text-anchor="end">${esc(this._tr("pv"))}</text>`;
      }
      return (
        out +
        `<path d="${this._stepArea(slots, (s) => -slotConsumption(s), scale.y, zero)}" class="consarea" fill="url(#${this._gid}-cons)"/>` +
        `<path d="${this._stepPath(slots, (s) => -slotConsumption(s), scale.y)}" class="consline"/>` +
        `<text x="${this._geo.padL + this._geo.plotW - 4}" y="${(floor - 4).toFixed(
          1
        )}" class="dirlbl cons" text-anchor="end">${esc(this._tr("consumption"))}</text>`
      );
    }
    if (panel.key === "price") {
      let out =
        `<path d="${this._stepArea(slots, (s) => s.price, scale.y, floor)}" class="pricearea" fill="url(#${this._gid}-price)"/>` +
        `<path d="${this._stepPath(slots, (s) => s.price, scale.y)}" class="price"/>`;
      if (panel.h >= 50) out += this._peakLabel(slots, scale, Boolean(this._ev));
      return out;
    }
    if (panel.key === "energy") {
      let out = "";
      if (pvMax > 0) {
        out +=
          `<path d="${this._stepArea(
            slots,
            (s) => s.pv_kwh || 0,
            scale.y,
            floor
          )}" class="pvarea" fill="url(#${this._gid}-pv)"/>` +
          `<path d="${this._stepPath(slots, (s) => s.pv_kwh || 0, scale.y)}" class="pvline"/>`;
      }
      return (
        out + `<path d="${this._stepPath(slots, slotConsumption, scale.y)}" class="consline"/>`
      );
    }
    if (panel.key === "balance") {
      const zero = scale.y(0);
      const id = `sbp-clip-${(clipSeq += 1)}`;
      return (
        `<defs>` +
        `<clipPath id="${id}-p"><rect x="0" y="${panel.y}" width="${this._geo.width}" height="${(
          zero - panel.y
        ).toFixed(1)}"/></clipPath>` +
        `<clipPath id="${id}-n"><rect x="0" y="${zero.toFixed(1)}" width="${
          this._geo.width
        }" height="${(floor - zero).toFixed(1)}"/></clipPath>` +
        `</defs>` +
        `<path d="${this._stepArea(
          slots,
          (s) => Math.max(0, slotBalance(s)),
          scale.y,
          zero
        )}" class="balarea pos" fill="url(#${this._gid}-balpos)"/>` +
        `<path d="${this._stepArea(
          slots,
          (s) => Math.min(0, slotBalance(s)),
          scale.y,
          zero
        )}" class="balarea neg" fill="url(#${this._gid}-balneg)"/>` +
        `<path d="${this._stepPath(slots, slotBalance, scale.y)}" class="balline pos" clip-path="url(#${id}-p)"/>` +
        `<path d="${this._stepPath(slots, slotBalance, scale.y)}" class="balline neg" clip-path="url(#${id}-n)"/>` +
        `<text x="${this._geo.padL + 5}" y="${(zero - 5).toFixed(1)}" class="dirlbl pos">${esc(
          this._tr("surplus")
        )}</text>` +
        `<text x="${this._geo.padL + 5}" y="${(zero + 12).toFixed(1)}" class="dirlbl neg">${esc(
          this._tr("deficit")
        )}</text>`
      );
    }
    // soc, soc100
    const end = slots[slots.length - 1];
    const ex = this._x(end.endMs);
    const ey = scale.y(end.soc_forecast);
    let refs = "";
    if (scale.window) {
      // The operating window as two dashed lines, each named just above
      // itself. The SOC never runs above the ceiling, so that name always
      // has room; the reserve's goes where the curve stays clear of it.
      const { padL, plotW } = this._geo;
      for (const [v, key] of [[scale.window.lo, "soc_reserve"], [scale.window.hi, "soc_ceiling"]]) {
        const y = scale.y(v);
        refs += `<line x1="${padL}" y1="${y.toFixed(1)}" x2="${padL + plotW}" y2="${y.toFixed(
          1
        )}" class="socref"/>`;
        const right = key === "soc_ceiling" ? padL + plotW - 44 : this._clearSpan(slots, scale, y);
        if (right === null) continue;
        refs += `<text x="${right.toFixed(1)}" y="${(y - 4).toFixed(
          1
        )}" class="dirlbl ref" text-anchor="end">${esc(this._tr(key))} ${Math.round(v)}%</text>`;
      }
    }
    return (
      refs +
      `<path d="${this._stepArea(
        slots,
        (s) => s.soc_forecast,
        scale.y,
        floor
      )}" class="socarea" fill="url(#${this._gid}-soc)"/>` +
      `<path d="${this._stepPath(slots, (s) => s.soc_forecast, scale.y)}" class="socline"/>` +
      `<circle cx="${ex.toFixed(1)}" cy="${ey.toFixed(1)}" r="2.6" class="socdot"/>` +
      `<text x="${(ex - 6).toFixed(1)}" y="${(ey - 9).toFixed(1)}" class="dirlbl soc" text-anchor="end">${Math.round(
        end.soc_forecast
      )}%</text>`
    );
  }

  // The right end of the last stretch, clear of the end label, where the SOC
  // curve keeps at least a label's height above the line at `y` for 80px -
  // room for "Reserve 10%" - or null when the curve never leaves it.
  _clearSpan(slots, scale, y) {
    const { padL, plotW } = this._geo;
    const need = 80;
    let end = null;
    for (let i = slots.length - 1; i >= 0; i--) {
      const s = slots[i];
      const x1 = this._x(s.endMs);
      if (x1 > padL + plotW - 48 && i > 0) continue;
      if (scale.y(s.soc_forecast) > y - 15) {
        end = null;
        continue;
      }
      if (end === null) end = x1;
      if (end - this._x(s.startMs) >= need) return end - 4;
    }
    return null;
  }

  // The most expensive and the cheapest slot are the two the whole plan is
  // built around - sell or save for the one, buy in the other - so they get
  // the only numbers printed on the price curve. The cheapest one's label
  // goes under the curve, where a trough leaves room, unless the curve sits
  // on the baseline there. A plan with EV charging leaves the trough to the
  // charging window's own label, which sits right there. Bars take both
  // labels on top, since under a bar's end is the bar.
  _peakLabel(slots, scale, ev = false, bars = false) {
    const peak = slots.reduce((best, s) => (s.price > best.price ? s : best), slots[0]);
    const low = slots.reduce((best, s) => (s.price < best.price ? s : best), slots[0]);
    const panelBottom = scale.y(scale.ticks[0]);
    const mark = (slot, above) => {
      const px = (this._x(slot.startMs) + this._x(slot.endMs)) / 2;
      const py = scale.y(slot.price);
      const toTheRight = px > this._geo.padL + this._geo.plotW * 0.72;
      const under = !bars && !above && py + 15 <= panelBottom;
      return (
        `<circle cx="${px.toFixed(1)}" cy="${py.toFixed(1)}" r="2.6" class="pricedot"/>` +
        `<text x="${(px + (toTheRight ? -8 : 8)).toFixed(1)}" y="${(under ? py + 13 : py - 9).toFixed(
          1
        )}" class="dirlbl price" text-anchor="${toTheRight ? "end" : "start"}">${slot.price.toFixed(
          2
        )}</text>`
      );
    };
    let out = mark(peak, true);
    // A flat price day has no trough worth naming, and two labels a few
    // pixels apart would print over each other.
    const spread = scale.y(low.price) - scale.y(peak.price);
    if (!ev && low !== peak && spread >= 24) out += mark(low, false);
    return out;
  }

  // The band has no axis, so its two extremes are named above it, each on a
  // short tick pointing at its cell.
  _stripLabels(slots, scale) {
    const peak = slots.reduce((best, s) => (s.price > best.price ? s : best), slots[0]);
    const low = slots.reduce((best, s) => (s.price < best.price ? s : best), slots[0]);
    const { padL, plotW } = this._geo;
    const { strip } = scale;
    const mark = (slot) => {
      const px = (this._x(slot.startMs) + this._x(slot.endMs)) / 2;
      const anchor = px > padL + plotW * 0.85 ? "end" : px < padL + 24 ? "start" : "middle";
      return (
        `<line x1="${px.toFixed(1)}" y1="${strip.y - 3}" x2="${px.toFixed(1)}" y2="${
          strip.y
        }" class="ptick"/>` +
        `<text x="${px.toFixed(1)}" y="${strip.y - 4}" class="dirlbl strip" text-anchor="${anchor}">${slot.price.toFixed(
          2
        )}</text>`
      );
    };
    let out = mark(peak);
    // Two labels closer than this would run into each other.
    const apart = Math.abs(this._x(peak.startMs) - this._x(low.startMs)) >= 40;
    if (low !== peak && apart) out += mark(low);
    return out;
  }

  // --- EV -----------------------------------------------------------------

  // What the plan says about the car, or null when there is no EV charging on
  // it at all. Every EV mark, style and line of text sits behind this one
  // test, which is what keeps a card without an EV source unchanged.
  _evPlan(slots, attrs) {
    if (!slots.some((s) => slotEv(s) > EV_MIN_KWH)) return null;
    return {
      windows: slotRuns(slots, (s) => slotEv(s) > EV_MIN_KWH),
      held: slotRuns(slots, (s) => s.battery_blocked === true),
      limit: finiteOrNull(attrs.ev_price_limit),
      // evcc's own limit, on evcc's price axis. Missing (undefined) on a
      // backend older than 1.2.1, which the tooltip treats differently from
      // a newer one reporting no limit (null).
      limitEvcc:
        attrs.ev_price_limit_evcc === undefined ? undefined : finiteOrNull(attrs.ev_price_limit_evcc),
      limitShown: false,
    };
  }

  // Where a run of slots starts and how wide it is, in CSS px.
  _runSpan(run) {
    const x0 = this._x(run[0].startMs);
    return { x0, width: this._x(run[run.length - 1].endMs) - x0 };
  }

  // Charging windows as translucent columns through every panel, behind the
  // curves: the price that bought the energy and the SOC the house battery
  // kept meanwhile both read straight down the same column.
  _evWindows(ev, layout) {
    let out = "";
    for (const run of ev.windows) {
      const { x0, width } = this._runSpan(run);
      const edges = [x0.toFixed(1), (x0 + width).toFixed(1)];
      for (const panel of layout.panels) {
        const bottom = panel.y + panel.h;
        out += `<rect x="${edges[0]}" y="${panel.y}" width="${width.toFixed(1)}" height="${
          panel.h
        }" class="evwin"/>`;
        for (const ex of edges) {
          out += `<line x1="${ex}" y1="${panel.y}" x2="${ex}" y2="${bottom}" class="evedge"/>`;
        }
      }
    }
    return out;
  }

  // On top of the curves: the charger's price limit and the energy of each
  // window in the price panel, the battery held for the car in the SOC panel.
  // The energy panel stays the household's alone - the car's energy would
  // take over its scale.
  _evMarks(panel, scale, ev) {
    const { padL, plotW } = this._geo;
    let out = "";
    if (panel.key === "pricestrip") {
      // No line to draw on a band: a dot on every slot cheap enough for the
      // charger to take on price alone.
      if (ev.limit === null) return out;
      for (const s of this._slots) {
        if (s.price > ev.limit) continue;
        const cx = ((this._x(s.startMs) + this._x(s.endMs)) / 2).toFixed(1);
        out += `<circle cx="${cx}" cy="${(scale.strip.y + scale.strip.h / 2).toFixed(
          1
        )}" r="2.6" class="evbelow"/>`;
      }
      return out;
    }
    if (panel.key === "price" || panel.key === "pricebars") {
      if (scale.limit !== null) {
        const y = scale.y(scale.limit);
        // The line sits on this card's price axis, the label quotes the
        // limit as set in evcc - the number the tooltip quotes too.
        const named = typeof ev.limitEvcc === "number" ? ev.limitEvcc : scale.limit;
        // A limit along the top edge takes its label underneath instead.
        const ly = y - 4 < panel.y + 9 ? y + 11 : y - 4;
        out += `<line x1="${padL}" y1="${y.toFixed(1)}" x2="${padL + plotW}" y2="${y.toFixed(
          1
        )}" class="evlimit"/>`;
        // The compact view's price strip is too short for a label that
        // misses the curve; the legend names the line there.
        if (panel.h >= 50) {
          out += `<text x="${padL + plotW - 4}" y="${ly.toFixed(
            1
          )}" class="dirlbl ev" text-anchor="end">${esc(this._tr("ev_limit"))} ${named.toFixed(
            2
          )}</text>`;
        }
      }
      // Like the peak label: a strip as short as the compact view's has no
      // room under the curve, and the status line carries the figure anyway.
      // The bars view has a lane for the car's energy instead.
      const labelled = panel.key === "price" && panel.h >= 50;
      for (const run of labelled ? ev.windows : []) {
        const { x0, width } = this._runSpan(run);
        if (width < 46) continue;
        const kwh = run.reduce((sum, s) => sum + slotEv(s), 0);
        // Above the price curve: evcc charges where prices are low, so the
        // space over the window is free. At the bottom if the curve is high.
        const marks = run.map((s) => scale.y(s.price));
        // ...and above evcc's limit line, which runs just over those prices.
        if (scale.limit !== null) marks.push(scale.y(scale.limit));
        const top = Math.min(...marks) - 6;
        const ly = top < panel.y + 20 ? panel.y + panel.h - 4 : top;
        out += `<text x="${(x0 + width / 2).toFixed(1)}" y="${ly.toFixed(
          1
        )}" class="dirlbl ev" text-anchor="middle">${esc(this._tr("ev"))} ${kwh.toFixed(
          1
        )} kWh</text>`;
      }
    } else if (panel.key === "soc" || panel.key === "soc100") {
      for (const run of ev.held) {
        out += `<path d="${this._stepPath(run, (s) => s.soc_forecast, scale.y)}" class="evheld"/>`;
        const { x0, width } = this._runSpan(run);
        const soc = Number(run[0].soc_forecast);
        if (width < 46 || !Number.isFinite(soc)) continue;
        const ys = run.map((s) => scale.y(s.soc_forecast));
        // Above the segment, unless that would run into the panel caption.
        const above = Math.min(...ys) - 7;
        const ly = above < panel.y + 9 ? Math.max(...ys) + 13 : above;
        out += `<text x="${(x0 + width / 2).toFixed(1)}" y="${ly.toFixed(
          1
        )}" class="dirlbl soc" text-anchor="middle">${esc(this._tr("ev_held"))} ${Math.round(
          soc
        )}%</text>`;
      }
    }
    return out;
  }

  // The next charging session that has not ended yet: the charger's own
  // session list when it has one, otherwise the first window on the plan.
  // { start, end, kwh, source }, or null when nothing is left to charge.
  _evSession(ev, attrs, nowMs) {
    const sessions = Array.isArray(attrs.ev_sessions) ? attrs.ev_sessions : [];
    for (const session of sessions) {
      if (!session) continue;
      const s = Date.parse(session.start);
      const e = Date.parse(session.end);
      if (Number.isFinite(s) && Number.isFinite(e) && e > nowMs) {
        return {
          start: s,
          end: e,
          kwh: finiteOrNull(session.energy_kwh),
          source: session.source || null,
        };
      }
    }
    const run = ev.windows.find((r) => r[r.length - 1].endMs > nowMs);
    if (!run) return null;
    return {
      start: run[0].startMs,
      end: run[run.length - 1].endMs,
      kwh: run.reduce((sum, s) => sum + slotEv(s), 0),
      source: run[0].ev_source || null,
    };
  }

  _evSpan(session) {
    return `${this._fmtTime(session.start)}–${this._fmtTime(session.end)}`;
  }

  // The session as the status line puts it.
  _evStatus(session) {
    const energy = session.kwh !== null ? ` ${session.kwh.toFixed(1)} kWh ·` : "";
    return `${esc(this._tr("ev"))}:${energy} ${this._evSpan(session)}`;
  }

  // The EV source's state while nothing is planned: unreachable, nothing
  // plugged in, or the plugged-in cars' SOC. Null without that information
  // (no EV source, or a backend older than 1.2.3).
  _evIdleStatus(attrs) {
    if (attrs.ev_source !== "evcc" || !Array.isArray(attrs.ev_loadpoints)) return null;
    const label = `${esc(this._tr("ev"))}:`;
    if (attrs.ev_status === "offline") return `${label} ${esc(this._tr("ev_offline"))}`;
    const plugged = attrs.ev_loadpoints.filter((lp) => lp && lp.connected);
    if (!plugged.length) return `${label} ${esc(this._tr("ev_unplugged"))}`;
    const socs = plugged
      .map((lp) => finiteOrNull(lp.vehicle_soc))
      .filter((soc) => soc !== null && soc > 0)
      .map((soc) => `${Math.round(soc)} %`);
    const soc = socs.length ? ` ${socs.join(" / ")} ·` : "";
    return `${label}${soc} ${esc(this._tr("ev_idle"))}`;
  }

  // Why the car charges in a slot. An unknown reason from a newer backend is
  // shown as it arrives rather than hidden.
  _evSourceLabel(source) {
    const known = ["plan", "smart_cost", "now", "charging"];
    return known.includes(source) ? this._tr(`ev_src_${source}`) : String(source);
  }

  // --- compact extras -----------------------------------------------------

  // `width` is the card's, not the tiles': three 19px figures side by side
  // need about 420px between them, and below that "01:00 PM" wraps onto two
  // lines and the strip grows taller than the chart under it. A car session
  // adds a fourth tile; on a card that narrow the four go two by two.
  _tiles(slots, attrs, current, width, evSession = null) {
    const last = slots[slots.length - 1];
    const now = Date.now();
    const next = slots.find((s) => s.startMs > now && s.action !== current.action);
    const discharge = Number(attrs.battery_discharge_kwh);
    const gridCharge = Number(attrs.grid_charge_kwh);
    const cells = [
      {
        label: this._tr("soc"),
        value: `${Math.round(current.soc_forecast)}%`,
        sub: `→ ${Math.round(last.soc_forecast)}% ${this._fmtTime(last.endMs)}`,
      },
      {
        label: this._tr("next_change"),
        value: next ? this._fmtTime(next.startMs) : "—",
        sub: this._actionLabel(next ? next.action : current.action),
      },
      {
        label: this._tr("from_battery"),
        value: Number.isFinite(discharge) ? `${discharge.toFixed(1)} kWh` : "—",
        sub: Number.isFinite(gridCharge)
          ? `${this._actionLabel("charge")} ${gridCharge.toFixed(1)} kWh`
          : "",
      },
    ];
    if (evSession) {
      const source = evSession.source ? ` · ${this._evSourceLabel(evSession.source)}` : "";
      cells.push({
        cls: " ev",
        label: this._tr("ev"),
        value: evSession.kwh !== null ? `${evSession.kwh.toFixed(1)} kWh` : "—",
        sub: `${this._evSpan(evSession)}${source}`,
      });
    }
    const narrow = width < TILES_NARROW_W;
    this._tilesWrap = Boolean(evSession) && narrow;
    return (
      `<div class="tiles${evSession ? " four" : ""}${narrow ? " narrow" : ""}">` +
      cells
        .map(
          (c) =>
            `<div class="tile${c.cls || ""}"><div class="tl">${esc(c.label)}</div>` +
            `<div class="tv">${esc(c.value)}</div>` +
            `<div class="ts">${esc(c.sub)}</div></div>`
        )
        .join("") +
      `</div>`
    );
  }

  // --- legend -------------------------------------------------------------

  _legend(view, slots, pvMax, ev = null) {
    const present = ACTIONS.filter((a) => slots.some((s) => s.action === a));
    let out = present
      .map((key) => `<span class="lg"><i class="band-i ${key}"></i>${esc(this._actionLabel(key))}</span>`)
      .join("");
    if (view === "bars") {
      // An auto slot's bar is the plain price; say so where its swatch is.
      out += `<span class="lg"><i class="pbar-i"></i>${esc(this._actionLabel("auto"))} (${esc(
        this._tr("price")
      )})</span>`;
    } else if (view === "flow") {
      const prices = slots.map((s) => s.price);
      out += `<span class="lg"><i class="strip-i"></i>${this._tr("price")} ${Math.min(
        ...prices
      ).toFixed(2)}–${Math.max(...prices).toFixed(2)}</span>`;
    } else {
      out += `<span class="lg"><i class="li price-i"></i>${this._tr("price")}</span>`;
    }
    if (view === "tracks" || view === "bars" || view === "flow") {
      out += `<span class="lg"><i class="li cons-i"></i>${this._tr("consumption")}</span>`;
      if (pvMax > 0) out += `<span class="lg"><i class="pv-i"></i>${this._tr("pv")}</span>`;
    }
    out += `<span class="lg"><i class="li soc-i"></i>${this._tr("soc")}</span>`;
    if (ev) {
      out += `<span class="lg"><i class="ev-i"></i>${esc(this._tr("ev_charging"))}</span>`;
      if (ev.limitShown) {
        out += `<span class="lg"><i class="li evlim-i"></i>${esc(this._tr("ev_limit"))}</span>`;
      }
      if (ev.belowShown) {
        out += `<span class="lg"><i class="evbelow-i"></i>${esc(this._tr("ev_below_limit"))}</span>`;
      }
    }
    if (view === "tracks" || view === "balance") {
      const other = view === "tracks" ? "balance" : "tracks";
      out += `<button type="button" class="viewtog" data-view="${other}">${esc(
        this._tr(other === "balance" ? "balance" : "energy")
      )}</button>`;
    }
    return out;
  }

  // The tooltip's lines for one slot, apart from the pointer handling so they
  // can be checked without a layout to point at.
  _tipRows(slot) {
    const ev = this._ev;
    const evKwh = ev ? slotEv(slot) : 0;
    // Each series row opens with the colour of its curve, so the tooltip
    // doubles as the legend for the slot under the cursor.
    const key = (cls) => `<i class="tk ${cls}"></i>`;
    let price = `${key("price")}${this._tr("price")}: <b>${slot.price.toFixed(4)} ${this._priceUnit}</b>`;
    if (evKwh > EV_MIN_KWH && ev.limitEvcc !== undefined) {
      // evcc picked a smart_cost slot because its own price was at or below
      // its own limit. That price is not the one on this row (the plan's may
      // include fees evcc's leaves out), so the tag is the evidence, not a
      // comparison - and evcc's figure is the one worth quoting.
      if (slot.ev_source === "smart_cost" && ev.limitEvcc !== null) {
        price += ` ≤ ${esc(this._tr("ev_limit"))} ${ev.limitEvcc.toFixed(2)}`;
      }
    } else if (evKwh > EV_MIN_KWH && ev.limit !== null && slot.price <= ev.limit) {
      // A backend before 1.2.1 reports only the limit on the plan's axis.
      price += ` ≤ ${esc(this._tr("ev_limit"))} ${ev.limit.toFixed(2)}`;
    }
    const rows = [
      `<b>${this._fmtTime(slot.startMs)}–${this._fmtTime(
        slot.endMs
      )}</b> · ${esc(this._actionLabel(slot.action))}`,
      price,
      `${key("soc")}${this._tr("soc_forecast")}: <b>${slot.soc_forecast}%</b>`,
    ];
    const cons = Math.max(0, (slot.net_demand_kwh || 0) + (slot.pv_kwh || 0));
    rows.push(`${key("cons")}${this._tr("consumption")}: ${cons.toFixed(2)} kWh`);
    if (slot.pv_kwh) rows.push(`${key("pv")}${this._tr("pv")}: ${slot.pv_kwh.toFixed(2)} kWh`);
    if (slot.net_demand_kwh !== undefined)
      rows.push(`${this._tr("net_demand")}: ${slot.net_demand_kwh.toFixed(2)} kWh`);
    // charge_power_w is the pre-0.6.4 name for the same value.
    const power = slot.power_w ?? slot.charge_power_w;
    if (power)
      rows.push(`${this._tr("charge_power")}: ${Math.round(power)} W`);
    if (evKwh > EV_MIN_KWH) {
      const why = slot.ev_source ? ` · ${esc(this._evSourceLabel(slot.ev_source))}` : "";
      rows.push(`${esc(this._tr("ev"))}: <b>${evKwh.toFixed(2)} kWh</b>${why}`);
    }
    if (ev && slot.battery_blocked === true) rows.push(esc(this._tr("ev_battery_held")));
    return rows;
  }

  _attachEvents() {
    // The energy panel and the balance panel are two readings of the same
    // slots, so switching between them is a click rather than a config edit.
    const toggle = this.querySelector(".viewtog");
    if (toggle) {
      toggle.addEventListener("click", () => {
        this._viewOverride = toggle.dataset.view;
        this._render(this._renderedState);
      });
    }

    const svg = this.querySelector("svg");
    const tip = this.querySelector("#sbp-tip");
    const cursor = this.querySelector("#sbp-cursor");
    const dots = (this._hoverDots || []).map((d, i) => this.querySelector(`#sbp-dot-${i}`));
    const wrap = this.querySelector(".chartwrap");
    if (!svg || !tip) return;

    const onMove = (ev) => {
      const { width: geoW, padL, plotW } = this._geo;
      const rect = svg.getBoundingClientRect();
      // No layout yet (a hidden tab, a collapsed section): there is no
      // position to map the pointer onto, so show nothing rather than NaN.
      if (!rect.width) {
        onLeave();
        return;
      }
      const xSvg = ((ev.clientX - rect.left) / rect.width) * geoW;
      if (xSvg < padL || xSvg > padL + plotW) {
        onLeave();
        return;
      }
      const ms = this._t0 + ((xSvg - padL) / plotW) * (this._t1 - this._t0);
      const slot = this._slots.find((s) => ms >= s.startMs && ms < s.endMs);
      if (!slot) {
        onLeave();
        return;
      }
      tip.innerHTML = this._tipRows(slot)
        .map((row, i) => `<div class="${i ? "tr" : "th"}">${row}</div>`)
        .join("");
      tip.style.display = "block";

      const slotMidX = this._x((slot.startMs + slot.endMs) / 2);
      cursor.setAttribute("x1", slotMidX);
      cursor.setAttribute("x2", slotMidX);
      cursor.style.display = "";
      this._hoverDots.forEach((d, i) => {
        const dot = dots[i];
        if (!dot) return;
        const cy = d.y(slot);
        if (!Number.isFinite(cy)) {
          dot.style.display = "none";
          return;
        }
        dot.setAttribute("cx", slotMidX);
        dot.setAttribute("cy", cy);
        if (d.neg) dot.setAttribute("class", `dot ${d.cls}${d.neg(slot) ? " neg" : ""}`);
        dot.style.display = "";
      });

      // position tooltip near pointer, keep inside the card
      const wrapRect = wrap.getBoundingClientRect();
      let left = ev.clientX - wrapRect.left + 14;
      if (left + tip.offsetWidth > wrapRect.width - 4) {
        left = ev.clientX - wrapRect.left - tip.offsetWidth - 14;
      }
      let top = ev.clientY - wrapRect.top - tip.offsetHeight - 8;
      if (top < 0) top = ev.clientY - wrapRect.top + 16;
      tip.style.left = `${Math.max(2, left)}px`;
      tip.style.top = `${top}px`;
    };
    const onLeave = () => {
      tip.style.display = "none";
      cursor.style.display = "none";
      for (const dot of dots) if (dot) dot.style.display = "none";
    };
    svg.addEventListener("pointermove", onMove);
    svg.addEventListener("pointerleave", onLeave);

    this._measureChrome(svg);
  }

  // What the status line, tiles and legend cost, so that a percentage height
  // can be turned into a height for the chart alone.
  //
  // This runs last and returns quietly, because it is a measurement and
  // nothing else depends on it. It used to sit at the top of _attachEvents
  // and bail out early when the card had no layout to measure - which also
  // skipped the two lines above it, leaving a card that had first been drawn
  // off-screen with no hover for the rest of its life.
  _measureChrome(svg) {
    const cardH = this.getBoundingClientRect().height;
    const chartH = svg.getBoundingClientRect().height;
    if (cardH <= 0 || chartH <= 0) return;
    this._nonChartH = Math.max(0, Math.round(cardH - chartH));
    // The very first pass had to guess, so a percentage height comes out one
    // legend too tall. Redraw once - the flag stops the recursion, and a
    // second pass always measures the same legend, so once is enough.
    if (
      this._fillsHeight() &&
      !this._settling &&
      Math.abs(this._nonChartH - this._assumedNonChartH) >= 2
    ) {
      this._settling = true;
      try {
        this._render(this._renderedState);
      } finally {
        this._settling = false;
      }
    }
  }

  _html(title, body) {
    this.innerHTML = `
      <ha-card header="${esc(title)}">
        <style>
          ha-card { padding-bottom: 8px; }
          .chartwrap { position: relative; }
          /* The viewBox carries the measured pixel width, so this is a scale
             of exactly 1 and the type below keeps the size it is given. */
          svg { width: 100%; height: auto; display: block; touch-action: pan-y; }
          .empty { padding: 16px; color: var(--secondary-text-color); }
          .status { padding: 0 16px 6px; font-size: 14px; }
          .chip { display: inline-block; padding: 1px 10px 2px; border-radius: 999px;
                  font-weight: 500; line-height: 20px; color: #fff; }
          .chip.auto { background: var(--divider-color, #e0e0e0); color: var(--primary-text-color); }
          .chip.charge { background: #22a04a; }
          .chip.idle { background: #7166d9; }
          .chip.export { background: #e05252; }
          .next { color: var(--secondary-text-color); margin-left: 6px; }

          /* Compact view: the answer before the evidence. */
          .tiles { display: grid; grid-template-columns: repeat(3, 1fr);
                   gap: 1px; background: var(--divider-color, #e0e0e0);
                   border-top: 1px solid var(--divider-color, #e0e0e0);
                   border-bottom: 1px solid var(--divider-color, #e0e0e0);
                   margin: 0 0 8px; }
          .tile { background: var(--card-background-color, #fff); padding: 6px 16px 7px; }
          .tl { font-size: 11px; color: var(--secondary-text-color); }
          .tv { font-size: 19px; font-weight: 500; line-height: 1.3;
                color: var(--primary-text-color); font-variant-numeric: tabular-nums; }
          .ts { font-size: 11px; color: var(--secondary-text-color); }
          .tiles.narrow .tile { padding: 5px 10px 6px; }
          .tiles.narrow .tl { font-size: 10px; }
          .tiles.narrow .tv { font-size: 15px; }
          .tiles.narrow .ts { font-size: 10px; }

          /* The panels sit on the card itself: no tinted plot box, a hairline
             grid in the theme's divider colour, and the curves carry the
             colour. */
          .panel { fill: none; }
          .ax { font-size: 9px; fill: var(--secondary-text-color);
                font-variant-numeric: tabular-nums; }
          .ax.pr { text-anchor: end; }
          .ax.pl { font-size: 10px; font-weight: 500; fill: var(--primary-text-color); opacity: 0.72;
                   paint-order: stroke fill; stroke: var(--card-background-color, #fff);
                   stroke-width: 3px; stroke-linejoin: round; }
          .ax.tx { text-anchor: middle; }
          .ax.tx.s { text-anchor: start; }
          .ax.tx.e { text-anchor: end; }
          .ax.tx.day { font-weight: 600; }
          .grid { stroke: var(--divider-color, #e0e0e0); stroke-width: 1; opacity: 0.6;
                  shape-rendering: crispEdges; }
          .grid.hr { opacity: 0.35; }
          .grid.day { stroke: var(--secondary-text-color, #999); opacity: 0.5;
                      stroke-dasharray: 3 3; }
          .grid.zero { stroke: var(--secondary-text-color, #666); opacity: 0.7; }

          .band.auto { fill: var(--divider-color, #e0e0e0); opacity: 0.75; }
          .band.charge { fill: #22a04a; }
          .band.idle { fill: #7166d9; }
          .band.export { fill: #e05252; }
          .bandtx { font-size: 10px; font-weight: 600; text-anchor: middle; fill: #fff;
                    letter-spacing: 0.01em; }
          .bandtx.auto { fill: var(--secondary-text-color); }

          /* Area fills come from the gradients in the SVG's <defs>; a fill
             here would override them. */
          .price { fill: none; stroke: #eb6834; stroke-width: 2; stroke-linejoin: round;
                   stroke-linecap: round; }
          .pricearea { stroke: none; }
          .pricedot { fill: #eb6834; stroke: var(--card-background-color, #fff); stroke-width: 1.5; }
          .consline { fill: none; stroke: #1baf7a; stroke-width: 2; stroke-linejoin: round;
                      stroke-linecap: round; }
          .pvarea { stroke: none; }
          .pvline { fill: none; stroke: #e09a00; stroke-width: 1.5; stroke-linejoin: round;
                    stroke-linecap: round; }
          .socline { fill: none; stroke: #2a78d6; stroke-width: 2; stroke-linejoin: round;
                     stroke-linecap: round; }
          .socarea { stroke: none; }
          .socdot { fill: #2a78d6; stroke: var(--card-background-color, #fff); stroke-width: 1.5; }
          .balarea, .consarea { stroke: none; }
          /* bars view: the bar is the price, its colour the planned action */
          .pbar.charge { fill: #22a04a; }
          .pbar.idle { fill: #7166d9; }
          .pbar.export { fill: #e05252; }
          /* An auto bar is the plain price: a light fill under an orange edge,
             which stays orange on a dark card where a dimmed fill turns brown. */
          .pbar.auto { fill: #eb6834; fill-opacity: 0.3; stroke: #eb6834; stroke-width: 1.2;
                       stroke-linejoin: round; }
          /* flow view: the price as the depth of one orange */
          .pcell { fill: #eb6834; }
          .ptick { stroke: var(--primary-text-color, #212121); stroke-width: 1; }
          .socref { stroke: var(--secondary-text-color, #727272); stroke-width: 1;
                    stroke-dasharray: 2 3; opacity: 0.8; }
          .balline { fill: none; stroke-width: 2; stroke-linejoin: round; }
          .balline.pos { stroke: #2a78d6; }
          .balline.neg { stroke: #d03b3b; }
          /* These four numbers are printed on top of the curves they label.
             Stroking the glyphs in the card's own background colour first
             (paint-order puts the stroke behind the fill) knocks a halo out
             of whatever runs underneath, instead of letting the line cross
             the digits. */
          .dirlbl { font-size: 10px; font-weight: 500;
                    paint-order: stroke fill;
                    stroke: var(--card-background-color, #fff); stroke-width: 3px;
                    stroke-linejoin: round; }
          .dirlbl.pos { fill: #2a78d6; }
          .dirlbl.neg { fill: #d03b3b; }
          .dirlbl.soc { fill: #2a78d6; }
          .dirlbl.price { fill: #eb6834; }
          .dirlbl.strip { fill: var(--primary-text-color, #212121); }
          .dirlbl.pv { fill: #e09a00; }
          .dirlbl.cons { fill: #1baf7a; }
          .dirlbl.ref { fill: var(--secondary-text-color, #727272); font-size: 9px; }

          .now { stroke: var(--primary-text-color, #212121); stroke-width: 1.5; opacity: 0.6; }
          .nowcap { fill: var(--primary-text-color, #212121); stroke-linejoin: round; }
          .cursor { stroke: var(--secondary-text-color, #727272); stroke-width: 1; opacity: 0.7; }
          .dot { stroke: var(--card-background-color, #fff); stroke-width: 2; }
          .dot.price { fill: #eb6834; }
          .dot.cons { fill: #1baf7a; }
          .dot.pv { fill: #e09a00; }
          .dot.soc, .dot.bal { fill: #2a78d6; }
          .dot.bal.neg { fill: #d03b3b; }
          .tip { position: absolute; z-index: 5; pointer-events: none;
                 background: var(--card-background-color, #fff);
                 color: var(--primary-text-color, #222);
                 border: 1px solid var(--divider-color, #ddd); border-radius: 10px;
                 box-shadow: 0 4px 18px rgba(0, 0, 0, 0.18);
                 padding: 7px 11px 8px; font-size: 12px; line-height: 1.55; white-space: nowrap;
                 font-variant-numeric: tabular-nums; }
          .tip .th { padding-bottom: 4px; margin-bottom: 3px;
                     border-bottom: 1px solid var(--divider-color, #ddd); }
          .tip .tr { color: var(--secondary-text-color); }
          .tip .tr b { color: var(--primary-text-color); font-weight: 600; }
          .tip .tk { display: inline-block; width: 8px; height: 8px; border-radius: 50%;
                     margin-right: 6px; vertical-align: 0; }
          .tk.price { background: #eb6834; }
          .tk.soc { background: #2a78d6; }
          .tk.cons { background: #1baf7a; }
          .tk.pv { background: #e09a00; }

          .legend { padding: 6px 16px 0; font-size: 11px; color: var(--secondary-text-color);
                    display: flex; gap: 10px; flex-wrap: wrap; align-items: center; }
          .lg { display: inline-flex; align-items: center; gap: 4px; }
          .lg i { width: 12px; height: 10px; border-radius: 3px; display: inline-block; }
          .lg .li { width: 14px; height: 3px; border-radius: 2px; }
          .band-i.charge { background: #22a04a; }
          .band-i.idle { background: #7166d9; }
          .band-i.export { background: #e05252; }
          .price-i { background: #eb6834; }
          .soc-i { background: #2a78d6; }
          .cons-i { background: #1baf7a; }
          .pv-i { background: linear-gradient(rgba(237, 161, 0, 0.55), rgba(237, 161, 0, 0.12));
                  box-shadow: inset 0 1.5px 0 #e09a00; }
          .pbar-i { background: rgba(235, 104, 52, 0.3); box-shadow: inset 0 0 0 1.2px #eb6834; }
          .lg .strip-i { width: 26px;
                     background: linear-gradient(90deg, rgba(235, 104, 52, 0.12), #eb6834); }
          .viewtog { margin-left: auto; font: inherit; font-size: 11px; cursor: pointer;
                     color: var(--primary-color, #03a9f4); background: none;
                     border: 1px solid var(--divider-color, #e0e0e0); border-radius: 999px;
                     padding: 2px 10px; }
          .viewtog:hover { border-color: var(--primary-color, #03a9f4); }${
            this._ev ? EV_STYLES : ""
          }
        </style>
        ${body}
      </ha-card>`;
  }
}

// Guard against double-loading (extra_module_url + lovelace resource)
if (!customElements.get("smart-battery-pilot-card")) {
  customElements.define("smart-battery-pilot-card", SmartBatteryPilotCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "smart-battery-pilot-card",
    name: "Smart Battery Pilot Card",
    description: "Price curve, planned battery actions, PV and SOC forecast",
    preview: false,
  });
}
