// Indici Energia card — custom:indici-energia-card
const VERSION = "0.2.1";
const MESI = ["gen","feb","mar","apr","mag","giu","lug","ago","set","ott","nov","dic"];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmt = (v, d = 3) => v == null || isNaN(v) ? "—" : Number(v).toFixed(d).replace(".", ",");

class IndiciEnergiaCard extends HTMLElement {
  setConfig(config) {
    this._config = {
      pun_entity: "sensor.indici_energia_pun_mensile",
      psv_entity: "sensor.indici_energia_psv_mensile",
      spread_luce: null, spread_gas: null,
      fornitore_luce: "Octopus", fornitore_gas: "Duferco",
      ...config,
    };
  }
  set hass(hass) { this._hass = hass; this._render(); }
  getCardSize() { return 5; }
  static getStubConfig() { return {}; }

  _section(title, st, key, unit, cls, partialLabel) {
    const a = (st && st.attributes) || {};
    const serie = a.serie_mensile || [];
    if (!st || st.state === "unavailable" || st.state === "unknown" || !serie.length)
      return `<div class="row"><span class="name">${esc(title)}</span><span class="sub">non disponibile</span></div>`;
    const last = serie[serie.length - 1] || {};
    const prev = a.mese_precedente || {};
    const max = Math.max(...serie.map(s => s[key] || 0), 0.0001);
    const bars = serie.map((s, i) => {
      const h = Math.max(4, Math.round((s[key] / max) * 100));
      const mese = MESI[parseInt(s.mese.slice(5), 10) - 1];
      const show = serie.length <= 12 || i % 3 === 0 || i === serie.length - 1;
      return `<div class="b" title="${esc(s.mese)}: ${fmt(s[key])} ${esc(unit)}${s.parziale ? " (in corso)" : ""}">
        <div class="bar ${cls}${s.parziale ? " part" : ""}" style="height:${h}%"></div>
        <label>${show ? `${mese}${s.parziale ? "*" : ""}<br>${fmt(s[key])}` : ""}</label></div>`;
    }).join("");
    const delta = prev[key] != null
      ? `${MESI[parseInt(prev.mese.slice(5), 10) - 1]} ${fmt(prev[key])}` +
        (a.variazione_anno_pct != null ? ` · anno ${a.variazione_anno_pct > 0 ? "+" : ""}${fmt(a.variazione_anno_pct, 1)}%` : "")
      : "";
    const fasce = a.fasce && a.fasce.F1 != null
      ? `<div class="chips">${["F1","F2","F3"].map(f =>
          `<span class="chip">${f} <b>${fmt(a.fasce[f])}</b></span>`).join("")}</div>` : "";
    const stats = a.media_12_mesi != null
      ? `<div class="delta">media 12 mesi ${fmt(a.media_12_mesi)} · min ${fmt(a.minimo && a.minimo.valore)} (${esc(a.minimo && a.minimo.mese)}) · max ${fmt(a.massimo && a.massimo.valore)} (${esc(a.massimo && a.massimo.mese)})</div>` : "";
    const prev2 = a.previsione_chiusura
      ? `<div class="delta">chiusura mese stimata <b>${fmt(a.previsione_chiusura.valore_kwh_stimato)} €/kWh</b> (${a.previsione_chiusura.giorni_inclusi}/${a.previsione_chiusura.giorni_mese} giorni)</div>` : "";
    const cf = a.confronto;
    const confronto = cf
      ? `<div class="delta ${cf.conviene_valutare_cambio ? "good" : ""}">tuo fisso <b>${fmt(cf.prezzo_fisso)}</b> vs indicizzato <b>${fmt(cf.prezzo_indicizzato)}</b> ${esc(unit)}` +
        (cf.risparmio_mese_eur != null
          ? ` · ${cf.risparmio_mese_eur > 0 ? "risparmio stimato" : "costo extra stimato"} <b>${fmt(Math.abs(cf.risparmio_mese_eur), 2)} €/mese</b>` : "") +
        (cf.conviene_valutare_cambio ? ` · <b>conviene valutare cambio</b>` : "") + `</div>` : "";
    return `
      <div class="row"><span class="name">${esc(title)}</span>
        <span><span class="val">${fmt(last[key])}</span>
        <span class="unit">${esc(unit)} · ${MESI[parseInt((last.mese || "2026-01").slice(5), 10) - 1]}${last.parziale ? " " + partialLabel : ""}</span></span></div>
      <div class="delta">${esc(delta)}</div>
      <div class="bars">${bars}</div>${fasce}${prev2}${stats}${confronto}`;
  }

  _render() {
    if (!this._hass || !this._config) return;
    const c = this._config;
    const pun = this._hass.states[c.pun_entity];
    const psv = this._hass.states[c.psv_entity];
    const punVal = pun ? parseFloat(pun.state) : NaN;
    const psvVal = psv ? parseFloat(psv.state) : NaN;
    let note = `<b>Confronto bollette:</b> spread effettivo = prezzo materia prima in bolletta − indice del mese. Indicativa: luce buona fino a 0,02 €/kWh, gas fino a 0,06 €/Smc.`;
    const righe = [];
    if (c.spread_luce != null && !isNaN(punVal))
      righe.push(`${esc(c.fornitore_luce)}: PUN + ${fmt(c.spread_luce)} = <b>${fmt(punVal + Number(c.spread_luce))} €/kWh</b> stimati`);
    if (c.spread_gas != null && !isNaN(psvVal))
      righe.push(`${esc(c.fornitore_gas)}: PSV + ${fmt(c.spread_gas)} = <b>${fmt(psvVal + Number(c.spread_gas))} €/Smc</b> stimati`);
    if (righe.length) note += `<br>${righe.join("<br>")}`;
    this.innerHTML = `
    <style>
      .ie-card{background:var(--ha-card-background,var(--card-background-color));border-radius:24px;
        padding:18px;color:var(--primary-text-color);font-family:var(--primary-font-family,Arial,sans-serif);
        box-shadow:var(--ha-card-box-shadow,none)}
      .ie-card h1{font-size:18px;margin:0 0 4px}
      .sub{color:var(--secondary-text-color);font-size:13px;margin-bottom:8px}
      .row{display:flex;justify-content:space-between;align-items:baseline;margin-top:14px}
      .name{font-weight:700}.val{font-size:26px;font-weight:800}
      .unit{color:var(--secondary-text-color);font-size:13px}
      .delta{color:#ff9f0a;font-size:13px;min-height:16px;margin-top:6px}
      .delta.good{color:#30d158}
      .chips{display:flex;gap:8px;margin-top:8px;flex-wrap:wrap}
      .chip{background:var(--secondary-background-color);border-radius:999px;
        padding:4px 10px;font-size:12px;color:var(--secondary-text-color)}
      .chip b{color:var(--primary-text-color)}
      .bars{display:flex;align-items:flex-end;gap:3px;height:104px;margin-top:10px;
        border-bottom:1px solid var(--divider-color)}
      .b{flex:1;display:flex;flex-direction:column;align-items:center;gap:5px;height:100%;justify-content:flex-end;min-width:0}
      .bar{width:100%;border-radius:4px 4px 0 0;background:#ffd60a}
      .bar.psv{background:#64d2ff}
      .bar.part{opacity:.6;background:repeating-linear-gradient(45deg,#ffd60a 0 6px,#b89a00 6px 12px)}
      .bar.psv.part{background:repeating-linear-gradient(45deg,#64d2ff 0 6px,#2f7ea6 6px 12px)}
      label{font-size:10px;color:var(--secondary-text-color);text-align:center;line-height:1.25;min-height:25px}
      .note{margin-top:16px;background:var(--secondary-background-color);border-radius:12px;padding:12px;font-size:13px;line-height:1.45}
      .src{color:var(--secondary-text-color);font-size:11px;margin-top:12px;line-height:1.4}
    </style>
    <div class="ie-card">
      <h1>⚡ Indici energia</h1>
      <div class="sub">Andamento mensile</div>
      ${this._section("PUN luce", pun, "valore_kwh", "€/kWh", "", "parziale")}
      ${this._section("PSV gas", psv, "valore_smc", "€/Smc", "psv",
        psv && psv.attributes.stima ? "stima" : "parziale")}
      <div class="note">${note}</div>
      <div class="src">* Mese in corso, barra tratteggiata. PUN: GME. PSV mesi chiusi: ARERA (CMEM,m); mese corrente stimato ed etichettato.</div>
    </div>`;
  }
}
customElements.define("indici-energia-card", IndiciEnergiaCard);

window.customCards = window.customCards || [];
window.customCards.push({
  type: "indici-energia-card",
  name: "Indici Energia",
  description: "Andamento mensile PUN e PSV con confronto spread bollette",
  preview: false,
});
console.info(`Indici Energia card ${VERSION}`);
