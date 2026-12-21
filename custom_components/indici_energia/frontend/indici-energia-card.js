// Indici Energia card — custom:indici-energia-card
const VERSION = "0.5.3";
const MESI = ["gen","feb","mar","apr","mag","giu","lug","ago","set","ott","nov","dic"];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmt = (v, d = 3) => v == null || isNaN(v) ? "—" : Number(v).toFixed(d).replace(".", ",");
const pad2 = n => String(n).padStart(2, "0");
const hhmm = iso => iso ? String(iso).slice(11, 16) : "—";
// "domani " / "gg/mm " se l'istante non è lo stesso giorno del riferimento.
const giornoPrefisso = (iso, refIso) => {
  if (!iso || !refIso) return "";
  const d = String(iso).slice(0, 10), r = String(refIso).slice(0, 10);
  if (d === r) return "";
  const diff = (Date.parse(d) - Date.parse(r)) / 86400000;
  return diff === 1 ? "domani " : `${d.slice(8, 10)}/${d.slice(5, 7)} `;
};

class IndiciEnergiaCard extends HTMLElement {
  setConfig(config) {
    this._config = {
      pun_entity: "sensor.indici_energia_pun_mensile",
      psv_entity: "sensor.indici_energia_psv_mensile",
      pun_orario_entity: "sensor.indici_energia_pun_orario",
      costo_avvio_entity: "sensor.indici_energia_costo_avvio_elettrodomestico",
      mostra_orario: true,
      spread_luce: null, spread_gas: null,
      fornitore_luce: "Octopus", fornitore_gas: "Duferco",
      ...config,
    };
  }
  set hass(hass) { this._hass = hass; this._render(); }
  getCardSize() { return this._config && this._config.mostra_orario === false ? 5 : 8; }
  static getConfigElement() {
    return document.createElement("indici-energia-card-editor");
  }
  // Stub minimo: sensori e opzioni hanno default sensati in setConfig.
  static getStubConfig() { return { mostra_orario: true }; }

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

  // Sezione PUN orario + costo avvio (render approvato 19/12/2026):
  // barre di oggi (passate grigie, ora corrente arancio, future gialle),
  // min/max delle prossime ore, stato pubblicazione di domani e box
  // avvio ora vs ora migliore. Dati assenti = degrado dichiarato,
  // mai valori stimati; con tariffa fissa il risparmio è 0 dichiarato.
  _orarioSection() {
    const c = this._config;
    const st = this._hass.states[c.pun_orario_entity];
    const a = (st && st.attributes) || {};
    const serie = Array.isArray(a.serie_oraria) ? a.serie_oraria : [];
    const oggi = a.ora_inizio ? String(a.ora_inizio).slice(0, 10) : null;
    const ore = serie.filter(s => s && s.valore_kwh != null &&
      (!oggi || s.giorno === oggi)).sort((x, y) => x.ora - y.ora);
    const curVal = st ? parseFloat(st.state) : NaN;
    let html;
    if (!st || isNaN(curVal) || !ore.length) {
      html = `<div class="row"><span class="name">PUN orario</span>
        <span class="sub">dati orari non disponibili</span></div>
        <div class="delta">Prezzi orari GME non disponibili al momento` +
        `${a.errore_aggiornamento ? ` (${esc(a.errore_aggiornamento)})` : ""}` +
        `: nessun valore stimato, l'andamento mensile resta valido.</div>`;
    } else {
      const curOra = a.ora_inizio
        ? parseInt(String(a.ora_inizio).slice(11, 13), 10)
        : new Date().getHours();
      const max = Math.max(...ore.map(s => s.valore_kwh), 0.0001);
      const byOra = {};
      ore.forEach(s => { byOra[s.ora] = s; });
      let bars = "";
      for (let h = 0; h < 24; h++) {
        const slot = byOra[h];
        const cls = !slot ? "missing"
          : h < curOra ? "past" : h === curOra ? "cur" : "future";
        const height = slot
          ? Math.max(4, Math.round((slot.valore_kwh / max) * 100)) : 4;
        const label = h % 3 === 0 || h === 23 ? pad2(h) : "";
        bars += `<div class="b" title="${slot
          ? `${pad2(h)}:00 · ${fmt(slot.valore_kwh)} €/kWh${slot.fascia ? ` · ${esc(slot.fascia)}` : ""}`
          : `${pad2(h)}:00 · prezzo non pubblicato`}">
          <div class="hbar ${cls}" style="height:${height}%"></div>
          <label>${label}</label></div>`;
      }
      const prossime = ore.filter(s => s.ora >= curOra);
      const min = a.minimo_prossime_ore ||
        (prossime.length ? prossime.reduce((m, s) =>
          s.valore_kwh < m.valore_kwh ? s : m) : null);
      const maxSlot = a.massimo_prossime_ore ||
        (prossime.length ? prossime.reduce((m, s) =>
          s.valore_kwh > m.valore_kwh ? s : m) : null);
      const minMax = min && maxSlot
        ? `<span>min ${pad2(min.ora)}:00 · ${fmt(min.valore_kwh)} €/kWh</span>` +
          `<span>max ${pad2(maxSlot.ora)}:00 · ${fmt(maxSlot.valore_kwh)} €/kWh</span>`
        : "";
      html = `<div class="row"><span class="name">PUN orario</span>
        <span><span class="val">${fmt(curVal)}</span>
        <span class="unit">€/kWh · ora ${pad2(curOra)}${a.fascia ? ` · ${esc(a.fascia)}` : ""}</span></span></div>
        <div class="hbars">${bars}</div>
        <div class="hmeta">${minMax}<span>domani: ${a.domani_disponibile
          ? "disponibile" : "non ancora pubblicato"}</span></div>`;
    }
    return html + this._avvioBox();
  }

  _avvioBox() {
    const st = this._hass.states[this._config.costo_avvio_entity];
    const a = (st && st.attributes) || {};
    const titoloBase = "Costo avvio elettrodomestico";
    if (!st)
      return `<div class="avvio"><div class="avviotitle">${titoloBase}</div>
        <div class="avvionote">Sensore costo avvio non trovato
        (${esc(this._config.costo_avvio_entity)}): controlla l'entity_id
        in configurazione card o aggiorna l'integrazione.</div></div>`;
    const parti = [];
    if (a.potenza_w != null) parti.push(`${fmt(a.potenza_w, 0)} W`);
    if (a.durata_minuti != null) parti.push(`${fmt(a.durata_minuti, 0)} min`);
    if (a.tariffa === "indicizzata")
      parti.push(`indicizzata${a.spread_kwh != null
        ? ` (spread ${fmt(a.spread_kwh)})` : ""}`);
    else if (a.tariffa === "fissa")
      parti.push(`fissa${a.prezzo_fisso_kwh != null
        ? ` (${fmt(a.prezzo_fisso_kwh)} €/kWh)` : ""}`);
    const titolo = parti.length ? `${titoloBase} · ${parti.join(" · ")}` : titoloBase;
    if (a.disponibile !== true || a.costo_ora_eur == null) {
      const motivi = {
        potenza_o_durata_non_configurata:
          "configura potenza media (W) e durata ciclo (minuti) nelle opzioni dell'integrazione",
        tipo_tariffa_non_configurato:
          "scegli il tipo di tariffa luce (fissa o indicizzata) nelle opzioni dell'integrazione",
        tipo_tariffa_non_valido:
          "tipo di tariffa luce non valido nelle opzioni dell'integrazione",
        spread_non_configurato:
          "spread indicizzato non configurato nelle opzioni dell'integrazione",
        prezzo_fisso_non_configurato:
          "prezzo fisso luce non configurato nelle opzioni dell'integrazione",
        dati_orari_non_disponibili:
          "prezzi orari GME non ancora disponibili",
        dati_orari_mancanti:
          "prezzi orari pubblicati insufficienti a coprire l'intero ciclo",
      };
      const finoA = a.dati_fino_a
        ? ` Prezzi pubblicati fino alle ${hhmm(a.dati_fino_a)}.` : "";
      return `<div class="avvio"><div class="avviotitle">${esc(titolo)}</div>
        <div class="avvionote">Costo avvio non disponibile:
        ${esc(motivi[a.motivo] || a.motivo || "dati mancanti")}.${finoA}</div></div>`;
    }
    const fissa = a.tariffa === "fissa";
    const oraOra = Array.isArray(a.confronto) && a.confronto.length
      ? a.confronto[0].inizio : null;
    const risparmio = a.risparmio_eur != null ? Number(a.risparmio_eur) : 0;
    const migliore = fissa ? "qualsiasi ora"
      : `${giornoPrefisso(a.ora_migliore, oraOra)}${hhmm(a.ora_migliore)}`;
    const col = (label, value, cls) => `
      <div><div class="avviolab">${esc(label)}</div>
      <div class="avvioval${cls ? ` ${cls}` : ""}">${value}</div></div>`;
    let nota;
    if (fissa) {
      nota = a.messaggio ||
        "Tariffa fissa: nessuna differenza di costo tra avviare ora o nelle ore successive.";
    } else {
      nota = "Solo materia prima (PUN + spread); oneri, imposte e quota fissa esclusi.";
      if (risparmio <= 0 && a.messaggio) nota += ` ${a.messaggio}`;
      if (a.dati_fino_a)
        nota += ` Prezzi pubblicati fino a ${giornoPrefisso(a.dati_fino_a, oraOra)}${hhmm(a.dati_fino_a)}.`;
    }
    return `<div class="avvio">
      <div class="avviotitle">${esc(titolo)}</div>
      <div class="avviogrid">
        ${col(`Ora (${hhmm(oraOra)})`, `${fmt(a.costo_ora_eur, 2)} €`)}
        ${col(`Ora migliore ${migliore}`, `${fmt(a.costo_migliore_eur, 2)} €`,
          risparmio > 0 ? "good" : "")}
        ${col("Risparmio stimato", `${fmt(risparmio, 2)} €`,
          risparmio > 0 ? "good" : "")}
      </div>
      <div class="avvionote">${esc(nota)}</div>
    </div>`;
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
      .hbars{display:flex;align-items:flex-end;gap:3px;height:88px;margin-top:10px;
        border-bottom:1px solid var(--divider-color)}
      .hbar{width:100%;border-radius:4px 4px 0 0;background:#ffd60a}
      .hbar.past{background:#636366}
      .hbar.cur{background:#ff9f0a}
      .hbar.missing{background:var(--divider-color);opacity:.4}
      .hmeta{display:flex;flex-wrap:wrap;gap:6px 16px;color:#ff9f0a;
        font-size:13px;margin-top:8px}
      .avvio{background:var(--secondary-background-color);border-radius:16px;
        padding:14px;margin-top:14px}
      .avviotitle{font-weight:700;font-size:14px}
      .avviogrid{display:grid;grid-template-columns:1fr 1fr 1fr;gap:10px;margin-top:10px}
      .avviolab{color:var(--secondary-text-color);font-size:12px;min-height:28px}
      .avvioval{font-size:24px;font-weight:800}
      .avvioval.good{color:#30d158}
      .avvionote{color:var(--secondary-text-color);font-size:12.5px;
        line-height:1.45;margin-top:10px}
      .note{margin-top:16px;background:var(--secondary-background-color);border-radius:12px;padding:12px;font-size:13px;line-height:1.45}
      .src{color:var(--secondary-text-color);font-size:11px;margin-top:12px;line-height:1.4}
    </style>
    <div class="ie-card">
      <h1>⚡ Indici energia</h1>
      <div class="sub">Andamento mensile${c.mostra_orario === false ? "" : " · PUN orario e costo avvio"}</div>
      ${this._section("PUN luce", pun, "valore_kwh", "€/kWh", "", "parziale", "PUN", "kWh")}
      ${c.mostra_orario === false ? "" : this._orarioSection()}
      ${this._section("PSV gas", psv, "valore_smc", "€/Smc", "psv",
        psv && psv.attributes.stima ? "stima" : "parziale", "PSV", "Smc")}
      <div class="note">${note}</div>
      <div class="src">* Mese in corso, barra tratteggiata. PUN mensile e orario: GME (domani dopo la pubblicazione del pomeriggio). PSV mesi chiusi: ARERA (CMEM,m); mese corrente stimato ed etichettato.</div>
    </div>`;
  }
}
// Editor visivo (getConfigElement): opzioni reali della card via ha-form.
// Chiavi non gestite (es. type, grid_options, chiavi future/YAML) sono
// preservate; valori vuoti o uguali al default vengono rimossi dalla
// configurazione, cosi' resta pulita e il default continua ad applicarsi.
const IE_EDITOR_SCHEMA = [
  { name: "mostra_orario", label: "Mostra PUN orario e costo avvio",
    default: true, selector: { boolean: {} } },
  { name: "spread_luce", label: "Spread luce sopra il PUN (€/kWh, vuoto = non mostrato)",
    selector: { number: { min: -1, max: 1, step: 0.001, mode: "box" } } },
  { name: "fornitore_luce", label: "Nome fornitore luce (per lo spread)",
    default: "Octopus", selector: { text: {} } },
  { name: "spread_gas", label: "Spread gas sopra il PSV (€/Smc, vuoto = non mostrato)",
    selector: { number: { min: -1, max: 1, step: 0.001, mode: "box" } } },
  { name: "fornitore_gas", label: "Nome fornitore gas (per lo spread)",
    default: "Duferco", selector: { text: {} } },
  { name: "pun_entity", label: "Sensore PUN mensile",
    default: "sensor.indici_energia_pun_mensile",
    selector: { entity: { domain: "sensor" } } },
  { name: "psv_entity", label: "Sensore PSV mensile",
    default: "sensor.indici_energia_psv_mensile",
    selector: { entity: { domain: "sensor" } } },
  { name: "pun_orario_entity", label: "Sensore PUN orario",
    default: "sensor.indici_energia_pun_orario",
    selector: { entity: { domain: "sensor" } } },
  { name: "costo_avvio_entity", label: "Sensore costo avvio elettrodomestico",
    default: "sensor.indici_energia_costo_avvio_elettrodomestico",
    selector: { entity: { domain: "sensor" } } },
];
function ieEditorData(config) {
  const data = { ...(config || {}) };
  for (const f of IE_EDITOR_SCHEMA)
    if (data[f.name] === undefined && f.default !== undefined)
      data[f.name] = f.default;
  return data;
}
function ieCleanConfig(config, value) {
  const out = { ...(config || {}) };
  for (const f of IE_EDITOR_SCHEMA) {
    let v = value ? value[f.name] : undefined;
    if (v === "" || v === null || v === undefined) { delete out[f.name]; continue; }
    if (f.selector && f.selector.number) v = Number(v);
    if (f.default !== undefined && v === f.default) { delete out[f.name]; continue; }
    out[f.name] = v;
  }
  return out;
}
class IndiciEnergiaCardEditor extends HTMLElement {
  setConfig(config) {
    const next = { ...(config || {}) };
    // Lovelace richiama setConfig con la config appena emessa da noi:
    // non ricostruire il form (perderebbe il focus).
    if (this._rendered &&
        JSON.stringify(next) === JSON.stringify(this._config)) return;
    this._config = next;
    this._render();
  }
  set hass(hass) {
    this._hass = hass;
    const form = this.querySelector("ha-form");
    if (form) form.hass = hass;
  }
  _render() {
    this._rendered = true;
    this.innerHTML = `<div style="display:grid;gap:12px;padding:8px 0">
      <div style="color:var(--secondary-text-color);font-size:.9em">Prezzi fissi, spread di confronto e costo avvio si configurano nelle opzioni dell'integrazione Indici Energia, non nella card.</div>
    </div>`;
    const form = document.createElement("ha-form");
    form.hass = this._hass;
    form.data = ieEditorData(this._config);
    form.schema = IE_EDITOR_SCHEMA;
    form.computeLabel = field => field.label || field.name;
    form.addEventListener("value-changed", ev => {
      const config = ieCleanConfig(this._config, ev.detail.value);
      this._config = config;
      this.dispatchEvent(new CustomEvent("config-changed", {
        detail: { config }, bubbles: true, composed: true,
      }));
    });
    this.firstElementChild.appendChild(form);
  }
}
if (!customElements.get("indici-energia-card-editor"))
  customElements.define("indici-energia-card-editor", IndiciEnergiaCardEditor);
if (!customElements.get("indici-energia-card"))
  customElements.define("indici-energia-card", IndiciEnergiaCard);

window.customCards = window.customCards || [];
if (!window.customCards.some(c => c.type === "indici-energia-card"))
  window.customCards.push({
    type: "indici-energia-card",
    name: "Indici Energia",
    description: "PUN e PSV mensili, PUN orario, confronto fissa/indicizzata e costo avvio elettrodomestico.",
    preview: true,
  });
console.info(`Indici Energia card ${VERSION}`);
