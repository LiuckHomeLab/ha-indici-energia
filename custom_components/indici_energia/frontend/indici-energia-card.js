// Indici Energia card — custom:indici-energia-card
const VERSION = "0.3.0";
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

  _section(title, st, key, unit, cls, partialLabel, indexName, consUnit) {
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
    let confronto = "";
    if (cf && cf.disponibile === false) {
      const motivi = {
        prezzo_fisso_non_configurato: "prezzo fisso non configurato nelle opzioni",
        spread_non_configurato: "spread indicizzato non configurato nelle opzioni",
        indice_mese_chiuso_non_disponibile: "nessun mese chiuso dell'indice disponibile",
      };
      confronto = `
      <div class="vshead">Confronto bolletta ${esc(title.split(" ")[1] || "")}</div>
      <div class="vsverdict">Confronto non disponibile: ${esc(motivi[cf.motivo] || cf.motivo || "dati mancanti")}.</div>`;
    } else if (cf && cf.prezzo_fisso != null && cf.prezzo_indicizzato != null) {
      const hasCost = cf.costo_mese_fisso_eur != null && cf.costo_mese_indicizzato_eur != null;
      const fixedWins = hasCost
        ? cf.costo_mese_fisso_eur <= cf.costo_mese_indicizzato_eur
        : cf.prezzo_fisso <= cf.prezzo_indicizzato;
      const saving = hasCost ? Math.abs(cf.costo_mese_fisso_eur - cf.costo_mese_indicizzato_eur) : null;
      const threshold = cf.prezzo_fisso - (cf.spread_tipico || 0);
      const meseCf = cf.mese_indice
        ? `${MESI[parseInt(cf.mese_indice.slice(5), 10) - 1]} ${cf.mese_indice.slice(0, 4)}` : "";
      const tot = hasCost ? cf.costo_mese_fisso_eur + cf.costo_mese_indicizzato_eur : 0;
      const wFixed = hasCost && tot > 0 ? Math.round(cf.costo_mese_fisso_eur / tot * 100) : 50;
      const box = (win, label, price, detail, cost) => `
        <div class="vsbox${win ? " win" : ""}">
          <div class="vslab">${esc(label)}</div>
          <div class="vsprice">${fmt(price)}</div>
          <div class="vsunit">${esc(detail)}</div>
          ${cost != null ? `<div class="vsmonth">${fmt(cost, 2)} €/mese</div>` : ""}
          ${win ? `<span class="vsbadge">✓ CONVIENE</span>` : ""}
        </div>`;
      confronto = `
      <div class="vshead">Confronto bolletta ${esc(title.split(" ")[1] || "")} <span>${esc(meseCf)}${cf.consumo_mese != null ? ` · consumo ${fmt(cf.consumo_mese, 0)} ${esc(consUnit)}/mese (${esc(cf.consumo_fonte === "manuale" ? "manuale" : "sensore reale")})` : " · consumo non configurato"}</span></div>
      <div class="vs">
        ${box(fixedWins, "La tua fissa", cf.prezzo_fisso,
          `${unit}${cf.quota_fissa ? ` + ${fmt(cf.quota_fissa, 2)} €/mese` : ""}`,
          hasCost ? cf.costo_mese_fisso_eur : null)}
        <div class="vsmid">VS</div>
        ${box(!fixedWins, "Indicizzata", cf.prezzo_indicizzato,
          `${indexName} ${fmt(cf.indice)} + spread ${fmt(cf.spread_tipico)}`,
          hasCost ? cf.costo_mese_indicizzato_eur : null)}
      </div>
      ${hasCost ? `<div class="vsbar"><i class="vsf" style="width:${wFixed}%"></i><i class="vsi" style="width:${100 - wFixed}%"></i></div>
      <div class="vslegend"><span>Fissa</span><span>Indicizzata</span></div>` : ""}
      <div class="vsverdict">${saving != null
        ? `${fixedWins ? "Risparmi" : "Risparmieresti"} <b>${fmt(saving, 2)} €/mese</b> con ${fixedWins ? "la fissa" : "l'indicizzata"}. `
        : ""}${cf.risparmio_annuo_eur != null && saving != null ? `Proiezione annua (ultimo mese chiuso × 12): <b>${fmt(Math.abs(cf.risparmio_annuo_eur), 2)} €/anno</b>. ` : ""}${fixedWins
        ? `Il cambio conviene solo se il ${esc(indexName)} scende sotto <b>${fmt(threshold)} ${esc(unit)}</b>.`
        : `<b>Conviene valutare il cambio</b>: ${esc(indexName)} sotto la soglia di <b>${fmt(threshold)} ${esc(unit)}</b>.`}</div>`;
    }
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

      .vshead{font-weight:700;margin-top:16px}
      .vshead span{color:var(--secondary-text-color);font-size:12px;font-weight:400}
      .vs{display:grid;grid-template-columns:1fr auto 1fr;gap:10px;align-items:stretch;margin-top:10px}
      .vsbox{background:var(--secondary-background-color);border-radius:16px;padding:14px;text-align:center}
      .vsbox.win{outline:2px solid #34c759}
      .vslab{font-size:12px;color:var(--secondary-text-color);text-transform:uppercase;letter-spacing:.5px}
      .vsprice{font-size:26px;font-weight:800;margin:6px 0 2px}
      .vsunit{font-size:12px;color:var(--secondary-text-color)}
      .vsmonth{font-size:15px;margin-top:8px}
      .vsbadge{display:inline-block;background:#34c759;color:#000;font-size:11px;font-weight:700;border-radius:999px;padding:2px 8px;margin-top:8px}
      .vsmid{align-self:center;font-weight:700;color:var(--secondary-text-color)}
      .vsbar{height:10px;border-radius:999px;background:var(--divider-color);margin-top:12px;overflow:hidden;display:flex}
      .vsbar i{display:block;height:100%}
      .vsf{background:#34c759}.vsi{background:#ff453a}
      .vslegend{display:flex;justify-content:space-between;font-size:11px;color:var(--secondary-text-color);margin-top:4px}
      .vsverdict{margin-top:12px;background:var(--secondary-background-color);border-radius:16px;padding:12px 14px;font-size:14px;line-height:1.45}
      .vsverdict b{color:#34c759}
      .note{margin-top:16px;background:var(--secondary-background-color);border-radius:12px;padding:12px;font-size:13px;line-height:1.45}
      .src{color:var(--secondary-text-color);font-size:11px;margin-top:12px;line-height:1.4}
    </style>
    <div class="ie-card">
      <h1>⚡ Indici energia</h1>
      <div class="sub">Andamento mensile</div>
      ${this._section("PUN luce", pun, "valore_kwh", "€/kWh", "", "parziale", "PUN", "kWh")}
      ${this._section("PSV gas", psv, "valore_smc", "€/Smc", "psv",
        psv && psv.attributes.stima ? "stima" : "parziale", "PSV", "Smc")}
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
