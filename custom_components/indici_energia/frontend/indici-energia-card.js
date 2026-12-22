// Indici Energia card — custom:indici-energia-card, -luce-card, -gas-card
const VERSION = "0.6.6";
const MESI = ["gen","feb","mar","apr","mag","giu","lug","ago","set","ott","nov","dic"];
const MESI_L = ["gennaio","febbraio","marzo","aprile","maggio","giugno","luglio","agosto","settembre","ottobre","novembre","dicembre"];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmt = (v, d = 3) => v == null || isNaN(v) ? "—" : Number(v).toFixed(d).replace(".", ",");
const eur = v => v == null || isNaN(v) ? "—" : `${fmt(v, 2)} €`;
const pad2 = n => String(n).padStart(2, "0");
const hhmm = iso => iso ? String(iso).slice(11, 16) : "—";
const meseNome = key => key ? `${MESI_L[parseInt(String(key).slice(5, 7), 10) - 1]} ${String(key).slice(0, 4)}` : "";
const giornoPrefisso = (iso, refIso) => {
  if (!iso || !refIso) return "";
  const d = String(iso).slice(0, 10), r = String(refIso).slice(0, 10);
  if (d === r) return "";
  const diff = (Date.parse(d) - Date.parse(r)) / 86400000;
  return diff === 1 ? "domani " : `${d.slice(8, 10)}/${d.slice(5, 7)} `;
};
const MOTIVI = {
  prezzo_fisso_non_configurato: "prezzo fisso non configurato nelle opzioni",
  prezzo_fisso_alternativo_non_configurato: "inserisci un'offerta fissa da valutare nelle opzioni",
  spread_non_configurato: "spread indicizzato non configurato nelle opzioni",
  spread_alternativo_non_configurato: "spread dell'alternativa indicizzata non configurato nelle opzioni",
  tipo_tariffa_non_configurato: "scegli il tipo di tariffa attuale nelle opzioni",
  tipo_tariffa_non_valido: "tipo di tariffa non valido nelle opzioni",
  indice_mese_chiuso_non_disponibile: "nessun mese chiuso dell'indice disponibile",
  comune_non_configurato: "configura il comune nelle opzioni per le proposte ARERA",
  consumo_annuo_non_configurato: "configura il consumo per classificare le proposte",
  aggiornamento_in_corso: "aggiornamento proposte in corso",
  catalogo_arera_non_disponibile: "catalogo Open Data ARERA non disponibile al momento",
  nessuna_proposta_leggibile: "nessuna proposta leggibile per comune e consumi configurati",
  proposte_disattivate: "proposte disattivate nelle opzioni",
};
const NOTE_PENALI = "⚠ penali o costi di recesso dal contratto attuale inclusa solo se inserita manualmente nelle opzioni (vuoto = non considerata). Onere di recesso della nuova offerta mostrato quando presente negli Open Data. Esclusi oneri di rete e imposte; verificare scheda sintetica/CTE prima di sottoscrivere.";

const KIND = {
  luce: { icon: "💡", title: "Energia · Luce", index: "PUN", key: "valore_kwh",
    unit: "€/kWh", consUnit: "kWh", cls: "", entity: "pun_entity",
    defEntity: "sensor.indici_energia_pun_mensile" },
  gas: { icon: "🔥", title: "Energia · Gas", index: "PSV", key: "valore_smc",
    unit: "€/Smc", consUnit: "Smc", cls: "psv", entity: "psv_entity",
    defEntity: "sensor.indici_energia_psv_mensile" },
};

class IndiciEnergiaCommodityCard extends HTMLElement {
  constructor(kind) { super(); this._kind = kind; this._tab = "mese"; }
  setConfig(config) {
    const k = KIND[this._kind];
    this._config = {
      [k.entity]: k.defEntity,
      pun_orario_entity: "sensor.indici_energia_pun_orario",
      costo_avvio_entity: "sensor.indici_energia_costo_avvio_elettrodomestico",
      mostra_orario: true, mostra_proposte: true, mostra_storico: true,
      title: null, ...config,
    };
  }
  set hass(hass) { this._hass = hass; this._render(); }
  getCardSize() { return 10; }

  _state() {
    const k = KIND[this._kind];
    return this._hass.states[this._config[k.entity]];
  }

  _verdict(a, cf) {
    const k = KIND[this._kind];
    if (!cf || cf.disponibile === false) {
      if (cf && cf.prezzo_attuale != null) {
        const tipo = cf.tipo_attuale === "indicizzata" ? "indicizzata" : "fissa";
        const pareggio = cf.tipo_attuale === "indicizzata"
          && cf.pareggio_prezzo_fisso_media_12_mesi != null
          ? ` Una fissa conviene sotto <b>${fmt(cf.pareggio_prezzo_fisso_media_12_mesi)} ${k.unit}</b> a parità di quota (media 12 mesi).`
          : "";
        return `<div class="verdict"><div class="vk">✓ VERDETTO ${this._kind.toUpperCase()}</div>
          <div class="vbig">La tua ${tipo}: ${fmt(cf.prezzo_attuale)} ${k.unit}</div>
          <p>${cf.mese_indice ? `${esc(meseNome(cf.mese_indice))}: ` : ""}${cf.tipo_attuale === "indicizzata" ? `${k.index} ${fmt(cf.indice)} + spread ${fmt(cf.spread)}` : "prezzo fisso configurato"}${cf.quota_attuale ? ` · quota ${fmt(cf.quota_attuale, 2)} €/mese` : ""}.${pareggio} Confronto con le proposte ARERA qui sotto; l'alternativa manuale è facoltativa.</p></div>`;
      }
      return `<div class="verdict warn"><div class="vk">◐ VERDETTO ${this._kind.toUpperCase()}</div>
        <div class="vbig">Confronto da completare</div>
        <p>${esc(MOTIVI[cf && cf.motivo] || "Configura tariffa attuale e alternativa nelle opzioni.")}</p></div>`;
    }
    const saving = cf.risparmio_cambio_mese_eur;
    const altWins = cf.conviene_valutare_cambio;
    const tipoAlt = cf.tipo_alternativa === "fissa" ? "una fissa" : "l'indicizzata";
    const tipoCur = cf.tipo_attuale === "fissa" ? "la fissa" : "l'indicizzata";
    let text;
    if (saving != null) {
      text = altWins
        ? `A ${esc(meseNome(cf.mese_indice))} con ${tipoAlt} avresti risparmiato <b>${eur(Math.abs(saving))}</b> a costo totale.`
        : `A ${esc(meseNome(cf.mese_indice))} hai risparmiato <b>${eur(Math.abs(saving))}</b> rispetto a ${tipoAlt}, a costo totale.`;
    } else {
      text = `Prezzo attuale <b>${fmt(cf.prezzo_attuale)} ${k.unit}</b>, alternativa <b>${fmt(cf.prezzo_alternativa)} ${k.unit}</b> (${esc(meseNome(cf.mese_indice))}). Configura il consumo per il confronto in euro.`;
    }
    if (cf.pareggio_indice != null)
      text += ` Pareggio ${k.index}: <b>${fmt(cf.pareggio_indice)} ${k.unit}</b> (quote incluse).`;
    return `<div class="verdict${altWins ? " warn" : ""}">
      <div class="vk">${altWins ? "◐" : "✓"} VERDETTO ${this._kind.toUpperCase()}</div>
      <div class="vbig">${altWins ? `Valuta ${tipoAlt}` : `Tieni ${tipoCur}`}</div>
      <p>${text}</p></div>`;
  }

  _kpis(a, cf) {
    const k = KIND[this._kind];
    const serie = a.serie_mensile || [];
    const last = serie[serie.length - 1] || {};
    const closed = [...serie].reverse().find(s => !s.parziale && !s.stima);
    const kpi = (label, value, small, cls = "") =>
      `<div class="kpi"><label>${esc(label)}</label><b class="${cls}">${value}</b><small>${small}</small></div>`;
    const curLabel = cf && cf.tipo_attuale === "indicizzata"
      ? `La tua indicizzata · ${closed ? MESI[parseInt(closed.mese.slice(5), 10) - 1] : ""}`
      : cf && cf.tipo_attuale === "fissa" ? "La tua fissa" : "Tariffa attuale";
    const altLabel = cf && cf.tipo_alternativa === "fissa"
      ? "Fissa da valutare" : "Indicizzata da valutare";
    return `<div class="kpis">
      ${kpi(`${k.index} ${last.mese ? MESI[parseInt(last.mese.slice(5), 10) - 1] : ""}${last.parziale || last.stima ? "*" : ""}`,
        fmt(last[k.key]), `${k.unit}${a.previsione_chiusura ? ` · chiusura stimata ${fmt(a.previsione_chiusura.valore_kwh_stimato)}` : last.stima ? " · stima" : ""}`)}
      ${kpi(curLabel, cf && cf.prezzo_attuale != null ? fmt(cf.prezzo_attuale) : "—",
        cf && cf.quota_attuale != null ? `${k.unit} + ${fmt(cf.quota_attuale, 2)} €/mese` : k.unit, "green")}
      ${kpi(altLabel, cf && cf.prezzo_alternativa != null ? fmt(cf.prezzo_alternativa) : "—",
        cf && cf.prezzo_alternativa != null
          ? `${k.unit}${cf.quota_alternativa ? ` + ${fmt(cf.quota_alternativa, 2)} €/mese` : ""}`
          : "facoltativa · proposte sotto")}
      ${kpi("Media 12 mesi", fmt(a.media_12_mesi),
        `${k.unit}${a.variazione_anno_pct != null ? ` · anno ${a.variazione_anno_pct > 0 ? "+" : ""}${fmt(a.variazione_anno_pct, 1)}%` : ""}`,
        a.variazione_anno_pct > 0 ? "amber" : "")}
    </div>`;
  }

  _comparison(cf) {
    const k = KIND[this._kind];
    if (!cf || cf.disponibile === false) return "";
    const hasCost = cf.costo_mese_attuale_eur != null;
    const curWins = !cf.conviene_valutare_cambio;
    const box = (win, label, price, detail, cost) => `
      <div class="vsbox${win ? " win" : ""}"><div class="vslab">${esc(label)}</div>
      <div class="vsprice">${fmt(price)}</div><div class="vsunit">${detail}</div>
      ${cost != null ? `<div class="vsmonth">${eur(cost)}/mese</div>` : ""}
      ${win ? `<span class="vsbadge">✓ CONVIENE</span>` : ""}</div>`;
    const detail = tipo => tipo === "fissa"
      ? `${k.unit}${cf.quota_fissa ? ` + ${fmt(cf.quota_fissa, 2)} €/mese` : ""}`
      : `${k.index} ${fmt(cf.indice)} + spread ${fmt(cf.spread_tipico)}${cf.quota_indicizzata ? ` · quota ${fmt(cf.quota_indicizzata, 2)} €/mese` : ""}`;
    const tot = hasCost ? cf.costo_mese_attuale_eur + cf.costo_mese_alternativa_eur : 0;
    const wCur = hasCost && tot > 0 ? Math.round(cf.costo_mese_attuale_eur / tot * 100) : 50;
    return `<div class="sec"><h2>Confronto ${esc(meseNome(cf.mese_indice))}${cf.consumo_mese != null ? ` · ${fmt(cf.consumo_mese, 0)} ${k.consUnit}/mese` : ""}</h2>
      <div class="muted">Costo totale materia prima + quota fissa · consumo ${esc(cf.consumo_fonte === "manuale" ? "manuale dichiarato" : cf.consumo_fonte ? "da sensore" : "non configurato")}</div>
      <div class="vs">
        ${box(curWins, `La tua ${cf.tipo_attuale}`, cf.prezzo_attuale, detail(cf.tipo_attuale),
          hasCost ? cf.costo_mese_attuale_eur : null)}
        <div class="vsmid">VS</div>
        ${box(!curWins, cf.tipo_alternativa === "fissa" ? "Offerta fissa" : "Indicizzata",
          cf.prezzo_alternativa, detail(cf.tipo_alternativa),
          hasCost ? cf.costo_mese_alternativa_eur : null)}
      </div>
      ${hasCost ? `<div class="vsbar"><i class="vsf" style="width:${wCur}%"></i><i class="vsi" style="width:${100 - wCur}%"></i></div>
      <div class="vslegend"><span>Attuale</span><span>Alternativa</span></div>` : ""}
      <div class="chips">
        ${cf.pareggio_indice != null ? `<span class="chip">Pareggio ${k.index} <b>${fmt(cf.pareggio_indice)} ${k.unit}</b></span>` : ""}
        ${cf.pareggio_prezzo_fisso_media_12_mesi != null ? `<span class="chip">Pareggio fisso su media 12 mesi <b>${fmt(cf.pareggio_prezzo_fisso_media_12_mesi)} ${k.unit}</b></span>` : ""}
      </div></div>`;
  }

  _chart(a, cf) {
    const k = KIND[this._kind];
    const serie = (a.serie_mensile || []).slice(-12);
    if (!serie.length) return "";
    const max = Math.max(...serie.map(s => s[k.key] || 0),
      cf && cf.prezzo_fisso ? cf.prezzo_fisso : 0, 0.0001);
    const bars = serie.map(s => {
      const h = Math.max(4, Math.round((s[k.key] / max) * 100));
      const mese = MESI[parseInt(s.mese.slice(5), 10) - 1];
      return `<div class="b" title="${esc(s.mese)}: ${fmt(s[k.key])} ${k.unit}${s.parziale || s.stima ? " (in corso/stima)" : ""}">
        <div class="bar ${k.cls}${s.parziale || s.stima ? " part" : ""}" style="height:${h}%"></div>
        <label>${mese}${s.parziale || s.stima ? "*" : ""}</label></div>`;
    }).join("");
    const fixed = cf && cf.prezzo_fisso != null
      ? `<div class="fixedline" style="bottom:${Math.round(cf.prezzo_fisso / max * 100)}%"><span>fissa ${fmt(cf.prezzo_fisso)}</span></div>` : "";
    const fasce = a.fasce && a.fasce.F1 != null
      ? `<div class="chips">${["F1","F2","F3"].map(f =>
          `<span class="chip">${f} <b>${fmt(a.fasce[f])}</b></span>`).join("")}</div>` : "";
    return `<div class="sec"><h2>${k.index} ultimi 12 mesi</h2>
      <div class="muted">${cf && cf.prezzo_fisso != null ? "Linea verde: prezzo fisso di confronto · " : ""}*mese in corso/stimato</div>
      <div class="bars">${fixed}${bars}</div>${fasce}</div>`;
  }

  _history(cf) {
    if (this._config.mostra_storico === false || !cf || !Array.isArray(cf.storico_confronto)
        || !cf.storico_confronto.length) return "";
    const rows = cf.storico_confronto.map(h => `<tr>
      <td>${esc(MESI_L[parseInt(h.mese.slice(5), 10) - 1])}</td>
      <td>${eur(h.costo_attuale_eur)}</td><td>${eur(h.costo_alternativa_eur)}</td>
      <td class="${h.differenza_eur > 0 ? "red" : "green"}">${h.differenza_eur == null ? "—" : `${h.differenza_eur > 0 ? "+" : ""}${eur(h.differenza_eur)}`}</td></tr>`).join("");
    const total = cf.storico_differenza_totale_eur;
    const title = cf.tipo_alternativa === "fissa"
      ? "Se avessi avuto una fissa" : "Se fossi stato indicizzato";
    return `<div class="sec"><h2>${title}</h2>
      <div class="muted">Simulazione stessi consumi, ultimi ${cf.storico_confronto.length} mesi chiusi</div>
      <table><tr><th>Mese</th><th>Attuale</th><th>Alternativa</th><th>Differenza</th></tr>${rows}
      ${total != null ? `<tr><td><b>Totale</b></td><td></td><td></td>
        <td><b class="${total > 0 ? "green" : "red"}">${total > 0 ? "risparmiati" : "pagati in più"} ${eur(Math.abs(total))}</b></td></tr>` : ""}
      </table></div>`;
  }

  _proposals(a, cf) {
    if (this._config.mostra_proposte === false) return "";
    const k = KIND[this._kind];
    const p = a.proposte || (cf && cf.proposte);
    let body = "";
    if (!p || p.disponibile === false) {
      body = `<div class="muted">${esc(MOTIVI[p && p.motivo] || "Proposte non disponibili.")}</div>`;
    } else {
      const cur = p.costo_annuo_attuale_eur != null ? `
        <div class="offer cur"><div><div class="who">La tua tariffa attuale</div>
        <div class="det">stima su indice medio 12 mesi</div></div>
        <div class="tot"><b>${eur(p.costo_annuo_attuale_eur)}</b><small>/anno</small></div></div>` : "";
      const offers = (p.proposte || []).map((o, i) => `
        <div class="offer${i === 0 && o.risparmio_annuo_eur > 0 ? " best" : ""}">
          <div><div class="who">${i + 1} · ${esc(o.venditore || "")} ${esc(o.nome || "")}</div>
          <div class="det">${o.tipo_prezzo === "fissa"
            ? `${fmt(o.prezzo, 4)} ${k.unit}`
            : `${k.index} + ${fmt(o.spread, 4)} · stimato ${fmt(o.prezzo_stimato, 4)} ${k.unit}`}
            · quota ${fmt(o.quota_mese_eur, 2)} €/mese
            ${o.validita_fino ? `<br>valida fino al ${esc(o.validita_fino)}` : ""}
            ${o.codice ? `<br>cod. ${esc(o.codice)}` : ""}
            ${o.onere_recesso_nuova_presente ? `<br>⚠ onere recesso nuova offerta${o.onere_recesso_nuova_eur != null ? `: max ${eur(o.onere_recesso_nuova_eur)}` : " presente (vedi scheda)"}` : ""}
            ${o.penale_recesso_attuale_eur != null ? `<br>primo anno con penale attuale: <b>${eur(o.costo_primo_anno_eur)}</b> · risparmio ${eur(o.risparmio_primo_anno_eur)}${o.ammortamento_penale_mesi != null ? ` · ammortamento ${fmt(o.ammortamento_penale_mesi, 1)} mesi` : ""}` : ""}
            ${o.link ? ` · <a href="${esc(o.link)}" target="_blank" rel="noopener">scheda</a>` : ""}</div></div>
          <div class="tot"><b class="${o.risparmio_annuo_eur > 0 ? "green" : ""}">${eur(o.costo_totale_annuo_eur)}</b>
          <small>${eur(o.parte_variabile_annua_eur)} + ${eur(o.quota_annua_eur)} quota</small>
          ${o.differenza_vs_attuale_eur != null ? `<small class="${o.differenza_vs_attuale_eur < 0 ? "green" : "red"}">${o.differenza_vs_attuale_eur > 0 ? "+" : ""}${eur(o.differenza_vs_attuale_eur)}/anno</small>` : ""}</div>
        </div>`).join("");
      body = `<div class="formula">Costo annuo materia prima = <b>consumo annuo × prezzo + quota fissa × 12</b><br>
        Base: ${fmt(p.consumo_annuo, 0)} ${k.consUnit}/anno (${esc(p.consumo_annuo_fonte === "mensile_x12" ? "mensile × 12" : "configurato")})
        · indicizzate stimate su ${k.index} medio 12 mesi ${fmt(p.indice_medio_12_mesi)} ${k.unit}</div>
        ${cur}${offers}`;
    }
    return `<div class="sec"><h2>Proposte cambio offerta · ${this._kind === "luce" ? "Luce" : "Gas"}</h2>
      <div class="muted">Migliori alternative da Open Data Portale Offerte (ARERA/Acquirente Unico), ordinate per <b>costo totale annuo</b> — non per prezzo unitario.</div>
      ${body}<p class="note">${NOTE_PENALI}</p></div>`;
  }

  _scadenze(a) {
    const items = [];
    if (a.scadenza) items.push(`Scadenza tariffa attuale: <b>${esc(a.scadenza.scadenza)}</b> (${a.scadenza.giorni_alla_scadenza} giorni)`);
    if (a.scadenza_alternativa) items.push(`Scadenza alternativa: <b>${esc(a.scadenza_alternativa.scadenza)}</b>`);
    return items.length ? `<div class="sec"><h2>Scadenze</h2><div class="muted">${items.join("<br>")}</div></div>` : "";
  }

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
      html = `<div class="sec"><h2>PUN orario</h2>
        <div class="muted">Prezzi orari GME non disponibili al momento: nessun valore stimato.</div></div>`;
    } else {
      const curOra = a.ora_inizio
        ? parseInt(String(a.ora_inizio).slice(11, 13), 10)
        : new Date().getHours();
      const max = Math.max(...ore.map(s => s.valore_kwh), 0.0001);
      const byOra = {}; ore.forEach(s => { byOra[s.ora] = s; });
      let bars = "";
      for (let h = 0; h < 24; h++) {
        const slot = byOra[h];
        const cls = !slot ? "missing" : h < curOra ? "past" : h === curOra ? "cur" : "future";
        const height = slot ? Math.max(4, Math.round((slot.valore_kwh / max) * 100)) : 4;
        bars += `<div class="b" title="${slot ? `${pad2(h)}:00 · ${fmt(slot.valore_kwh)} €/kWh` : `${pad2(h)}:00 · non pubblicato`}">
          <div class="hbar ${cls}" style="height:${height}%"></div>
          <label>${h % 3 === 0 || h === 23 ? pad2(h) : ""}</label></div>`;
      }
      const domani = serie.filter(s => s.giorno && oggi && s.giorno > oggi);
      const domaniHtml = domani.length ? `<div class="muted" style="margin-top:8px">Domani: min ${fmt(Math.min(...domani.map(s => s.valore_kwh)))} · max ${fmt(Math.max(...domani.map(s => s.valore_kwh)))} €/kWh</div>` : "";
      html = `<div class="sec"><h2>PUN orario · ${fmt(curVal)} €/kWh</h2>
        <div class="muted">Ora ${pad2(curOra)}${a.fascia ? ` · ${esc(a.fascia)}` : ""} · domani ${a.domani_disponibile ? "disponibile" : "non ancora pubblicato"}</div>
        <div class="hbars">${bars}</div>${domaniHtml}</div>`;
    }
    return html + this._avvioBox();
  }

  _avvioBox() {
    const st = this._hass.states[this._config.costo_avvio_entity];
    const a = (st && st.attributes) || {};
    if (!st) return `<div class="sec"><h2>Costo avvio elettrodomestico</h2>
      <div class="muted">Sensore costo avvio non trovato (${esc(this._config.costo_avvio_entity)}).</div></div>`;
    if (a.disponibile !== true || a.costo_ora_eur == null) {
      return `<div class="sec"><h2>Costo avvio elettrodomestico</h2>
        <div class="muted">Non disponibile: ${esc(a.motivo || "dati mancanti")}. Configura potenza, durata e tariffa nelle opzioni.</div></div>`;
    }
    const fissa = a.tariffa === "fissa";
    const oraOra = Array.isArray(a.confronto) && a.confronto.length ? a.confronto[0].inizio : null;
    const risparmio = Number(a.risparmio_eur || 0);
    return `<div class="sec"><h2>Costo avvio elettrodomestico${a.potenza_w ? ` · ${fmt(a.potenza_w, 0)} W · ${fmt(a.durata_minuti, 0)} min` : ""}</h2>
      <div class="avviogrid">
        <div><div class="avviolab">Ora (${hhmm(oraOra)})</div><div class="avvioval">${eur(a.costo_ora_eur)}</div></div>
        <div><div class="avviolab">Ora migliore ${fissa ? "qualsiasi ora" : `${giornoPrefisso(a.ora_migliore, oraOra)}${hhmm(a.ora_migliore)}`}</div>
        <div class="avvioval${risparmio > 0 ? " green" : ""}">${eur(a.costo_migliore_eur)}</div></div>
        <div><div class="avviolab">Risparmio stimato</div><div class="avvioval${risparmio > 0 ? " green" : ""}">${eur(risparmio)}</div></div>
      </div><div class="muted" style="margin-top:8px">${esc(a.messaggio || "Solo materia prima; oneri, imposte e quota fissa esclusi.")}</div></div>`;
  }

  _content() {
    const k = KIND[this._kind];
    const st = this._state();
    const a = (st && st.attributes) || {};
    const cf = a.confronto;
    if (!st || !(a.serie_mensile || []).length)
      return `<div class="sec"><h2>${k.icon} ${esc(this._config.title || k.title)}</h2>
        <div class="muted">Dati non disponibili.</div></div>`;
    const tipo = cf && cf.tipo_attuale
      ? `tariffa attuale ${cf.tipo_attuale}` : "tariffa da configurare";
    const tabs = this._kind === "luce" && this._config.mostra_orario !== false
      ? `<div class="tabs"><button data-tab="mese" class="${this._tab === "mese" ? "on" : ""}">Mese</button>
         <button data-tab="orario" class="${this._tab === "orario" ? "on" : ""}">🕐 Orario</button></div>` : "";
    const mese = `${this._verdict(a, cf)}${this._kpis(a, cf)}${this._comparison(cf)}
      ${this._chart(a, cf)}${this._history(cf)}${this._proposals(a, cf)}${this._scadenze(a)}`;
    return `<div class="head"><div><div class="title">${k.icon} ${esc(this._config.title || k.title)}</div>
      <div class="sub">Card separata · ${esc(tipo)}</div></div>
      <div class="upd">● aggiornato<br>${esc(a.aggiornato || "")}</div></div>
      ${tabs}${this._tab === "orario" && this._kind === "luce" ? this._orarioSection() : mese}
      <div class="src">Fonti: ${this._kind === "luce" ? "GME (PUN mensile/orario)" : "ARERA CMEM,m (PSV mesi chiusi), mese corrente stimato"} · proposte Open Data Portale Offerte · oneri e imposte esclusi.</div>`;
  }

  _render() {
    if (!this._hass || !this._config) return;
    this.innerHTML = `<style>${IE_CSS}</style><div class="ie-card">${this._content()}</div>`;
    this.querySelectorAll("[data-tab]").forEach(b => b.onclick = () => {
      this._tab = b.dataset.tab; this._render();
    });
  }
}

class IndiciEnergiaLuceCard extends IndiciEnergiaCommodityCard {
  constructor() { super("luce"); }
  static getConfigElement() { return document.createElement("indici-energia-luce-card-editor"); }
  static getStubConfig() { return { mostra_orario: true }; }
}
class IndiciEnergiaGasCard extends IndiciEnergiaCommodityCard {
  constructor() { super("gas"); }
  static getConfigElement() { return document.createElement("indici-energia-gas-card-editor"); }
  static getStubConfig() { return {}; }
}

// Card combinata legacy: Luce (con orario) + Gas nella stessa card.
class IndiciEnergiaCard extends HTMLElement {
  setConfig(config) {
    this._config = { mostra_orario: true, ...config };
    this._luce = new IndiciEnergiaLuceCard();
    this._gas = new IndiciEnergiaGasCard();
    this._luce.setConfig(config || {});
    this._gas.setConfig(config || {});
  }
  set hass(hass) {
    this._hass = hass;
    if (!this._luce) this.setConfig(this._config || {});
    this.innerHTML = `<style>${IE_CSS}</style><div class="ie-combined">
      <div class="ie-card" id="ie-luce"></div>
      <div class="ie-card" id="ie-gas"></div></div>`;
    const luce = this.querySelector("#ie-luce"), gas = this.querySelector("#ie-gas");
    this._luce._hass = hass; this._gas._hass = hass;
    luce.innerHTML = this._luce._content();
    gas.innerHTML = this._gas._content();
    luce.querySelectorAll("[data-tab]").forEach(b => b.onclick = () => {
      this._luce._tab = b.dataset.tab; this.hass = hass;
    });
  }
  getCardSize() { return 16; }
  static getConfigElement() { return document.createElement("indici-energia-card-editor"); }
  static getStubConfig() { return { mostra_orario: true }; }
}

const IE_CSS = `
  .ie-combined{display:grid;grid-template-columns:minmax(0,1fr);gap:12px;align-items:start}
  @media(min-width:900px){.ie-combined{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}}
  .ie-card{background:var(--ha-card-background,var(--card-background-color,#1b1c1e));border-radius:18px;
    border:1px solid var(--divider-color,rgba(255,255,255,.09));
    padding:18px;color:var(--primary-text-color);font-family:var(--primary-font-family,Arial,sans-serif);
    box-shadow:var(--ha-card-box-shadow,none);box-sizing:border-box}
  .ie-card *{box-sizing:border-box}
  .head{display:flex;justify-content:space-between;align-items:flex-start;gap:12px}
  .title{font-size:20px;font-weight:800}.sub{color:var(--secondary-text-color);font-size:12px;margin-top:2px}
  .upd{color:var(--success-color,#34d399);font-size:11px;text-align:right;white-space:nowrap}
  .verdict{margin-top:16px;background:rgba(52,211,153,.10);border:1px solid rgba(52,211,153,.35);
    border-radius:18px;padding:16px;color:var(--primary-text-color,#f5f5f5)}
  .verdict.warn{background:rgba(251,191,36,.10);border-color:rgba(251,191,36,.35)}
  .vk{color:var(--success-color,#34d399);font-size:12px;font-weight:800;letter-spacing:.06em}
  .verdict.warn .vk{color:var(--warning-color,#fbbf24)}
  .vbig{font-size:25px;font-weight:850;margin:5px 0}
  .verdict p{margin:0;color:var(--secondary-text-color,#a8adb3);line-height:1.45;font-size:14px}
  .tabs{display:grid;grid-template-columns:1fr 1fr;background:var(--secondary-background-color);
    border-radius:999px;padding:4px;margin:16px 0 4px}
  .tabs button{border:0;background:transparent;color:var(--secondary-text-color);
    padding:9px;border-radius:999px;font-weight:700;cursor:pointer;font-size:14px}
  .tabs button.on{background:var(--primary-text-color,#f5f5f5);color:var(--card-background-color,#111)}
  .kpis{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:12px}
  .kpi{background:var(--secondary-background-color);border-radius:18px;padding:14px;min-width:0}
  .kpi label{color:var(--secondary-text-color);font-size:12px}
  .kpi b{display:block;font-size:24px;margin:4px 0;overflow-wrap:anywhere}
  .kpi small{color:var(--secondary-text-color)}
  .green{color:var(--success-color,#34d399)}.red{color:var(--error-color,#f87171)}.amber{color:var(--warning-color,#fbbf24)}
  .sec{background:var(--secondary-background-color,#232527);border-radius:18px;padding:16px;margin-top:12px}
  .sec h2{font-size:16px;margin:0 0 4px}
  .muted{color:var(--secondary-text-color);font-size:12.5px;line-height:1.45}
  .vs{display:grid;grid-template-columns:1fr auto 1fr;gap:10px;align-items:stretch;margin-top:12px}
  .vsbox{background:var(--ha-card-background,var(--card-background-color));border-radius:16px;padding:13px;text-align:center;min-width:0}
  .vsbox.win{outline:2px solid #34d399}
  .vslab{color:var(--secondary-text-color);font-size:11px;text-transform:uppercase}
  .vsprice{font-size:25px;font-weight:800;margin:5px}
  .vsunit{font-size:12px;color:var(--secondary-text-color);line-height:1.4}
  .vsmonth{font-size:15px;margin-top:8px}
  .vsbadge{display:inline-block;background:#34d399;color:#111;border-radius:999px;
    padding:3px 9px;font-size:11px;font-weight:850;margin-top:8px}
  .vsmid{align-self:center;color:var(--secondary-text-color);font-weight:800}
  .vsbar{height:10px;border-radius:999px;background:var(--divider-color);margin-top:12px;overflow:hidden;display:flex}
  .vsbar i{display:block;height:100%}.vsf{background:#34d399}.vsi{background:#f87171}
  .vslegend{display:flex;justify-content:space-between;font-size:11px;color:var(--secondary-text-color);margin-top:4px}
  .chips{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}
  .chip{background:var(--ha-card-background,var(--card-background-color));border-radius:999px;padding:7px 11px;font-size:12.5px}
  .chip b{color:#ffd60a}
  .bars{display:flex;align-items:flex-end;gap:5px;height:150px;margin-top:16px;
    border-bottom:1px solid var(--divider-color);position:relative}
  .b{flex:1;display:flex;flex-direction:column;align-items:center;gap:5px;height:100%;
    justify-content:flex-end;min-width:0}
  .bar{width:100%;border-radius:5px 5px 0 0;background:#ffd60a}
  .bar.psv{background:#64d2ff}
  .bar.part{opacity:.75;background:repeating-linear-gradient(45deg,#ffd60a 0 6px,#a98d00 6px 12px)}
  .bar.psv.part{background:repeating-linear-gradient(45deg,#64d2ff 0 6px,#2f7ea6 6px 12px)}
  .b label{font-size:10px;color:var(--secondary-text-color)}
  .fixedline{position:absolute;left:0;right:0;border-top:2px dashed #34d399;pointer-events:none}
  .fixedline span{position:absolute;right:0;top:-18px;color:var(--success-color,#34d399);font-size:11px;
    background:var(--secondary-background-color);padding:0 4px}
  table{width:100%;border-collapse:collapse;margin-top:10px;font-size:13px}
  td,th{padding:8px 4px;border-bottom:1px solid var(--divider-color);text-align:right}
  td:first-child,th:first-child{text-align:left}
  th{color:var(--secondary-text-color);font-weight:600}
  .formula{background:var(--ha-card-background,var(--card-background-color));border-radius:12px;
    padding:9px 12px;font-size:12px;margin-top:10px;line-height:1.5}
  .offer{display:flex;justify-content:space-between;gap:10px;
    background:var(--ha-card-background,var(--card-background-color));
    border-radius:14px;padding:11px 13px;margin-top:8px;align-items:center}
  .offer.best{outline:2px solid #34d399}.offer.cur{outline:1px dashed #64d2ff}
  .offer .who{font-weight:750;font-size:13.5px;overflow-wrap:anywhere}
  .offer .det{color:var(--secondary-text-color);font-size:11.5px;line-height:1.4;margin-top:2px;overflow-wrap:anywhere}
  .offer .tot{text-align:right;white-space:nowrap}.offer .tot b{font-size:17px}
  .offer .tot small{display:block;color:var(--secondary-text-color);font-size:10.5px}
  .note{color:var(--warning-color,#fbbf24);font-size:11.5px;line-height:1.5;margin-top:10px}
  .hbars{display:flex;align-items:flex-end;gap:3px;height:110px;margin-top:14px;
    border-bottom:1px solid var(--divider-color)}
  .hbar{width:100%;border-radius:4px 4px 0 0;background:#ffd60a}
  .hbar.past{background:var(--disabled-text-color,#7d838a)}.hbar.cur{background:#ff9f0a}
  .hbar.missing{background:var(--divider-color);opacity:.4}
  .avviogrid{display:grid;grid-template-columns:1fr 1fr 1fr;gap:10px;margin-top:10px}
  .avviolab{color:var(--secondary-text-color);font-size:12px;min-height:28px}
  .avvioval{font-size:24px;font-weight:800}
  .src{color:var(--secondary-text-color);font-size:11px;margin-top:12px;line-height:1.4}
  @media(max-width:420px){.kpis{grid-template-columns:1fr 1fr}.vsprice{font-size:21px}
    .avvioval{font-size:19px}.offer{align-items:flex-start}}
`;

// Editor visivi: chiavi ignote preservate, vuoti/default rimossi.
function ieSchema(kind) {
  const common = [
    { name: "title", label: "Titolo (vuoto = predefinito)", selector: { text: {} } },
    { name: "mostra_proposte", label: "Mostra proposte cambio offerta ARERA",
      default: true, selector: { boolean: {} } },
    { name: "mostra_storico", label: "Mostra simulazione storica",
      default: true, selector: { boolean: {} } },
  ];
  if (kind === "luce") return [
    { name: "mostra_orario", label: "Mostra scheda PUN orario e costo avvio",
      default: true, selector: { boolean: {} } },
    ...common,
    { name: "pun_entity", label: "Sensore PUN mensile",
      default: "sensor.indici_energia_pun_mensile", selector: { entity: { domain: "sensor" } } },
    { name: "pun_orario_entity", label: "Sensore PUN orario",
      default: "sensor.indici_energia_pun_orario", selector: { entity: { domain: "sensor" } } },
    { name: "costo_avvio_entity", label: "Sensore costo avvio elettrodomestico",
      default: "sensor.indici_energia_costo_avvio_elettrodomestico",
      selector: { entity: { domain: "sensor" } } },
  ];
  if (kind === "gas") return [
    ...common,
    { name: "psv_entity", label: "Sensore PSV mensile",
      default: "sensor.indici_energia_psv_mensile", selector: { entity: { domain: "sensor" } } },
  ];
  return [
    { name: "mostra_orario", label: "Mostra PUN orario e costo avvio",
      default: true, selector: { boolean: {} } },
    ...common,
    { name: "pun_entity", label: "Sensore PUN mensile",
      default: "sensor.indici_energia_pun_mensile", selector: { entity: { domain: "sensor" } } },
    { name: "psv_entity", label: "Sensore PSV mensile",
      default: "sensor.indici_energia_psv_mensile", selector: { entity: { domain: "sensor" } } },
    { name: "pun_orario_entity", label: "Sensore PUN orario",
      default: "sensor.indici_energia_pun_orario", selector: { entity: { domain: "sensor" } } },
    { name: "costo_avvio_entity", label: "Sensore costo avvio elettrodomestico",
      default: "sensor.indici_energia_costo_avvio_elettrodomestico",
      selector: { entity: { domain: "sensor" } } },
  ];
}
function ieEditorClass(kind) {
  return class extends HTMLElement {
    setConfig(config) {
      const next = { ...(config || {}) };
      if (this._rendered && JSON.stringify(next) === JSON.stringify(this._config)) return;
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
      const schema = ieSchema(kind);
      this.innerHTML = `<div style="display:grid;gap:12px;padding:8px 0">
        <div style="color:var(--secondary-text-color);font-size:.9em">Tariffa attuale, alternativa, consumi e proposte ARERA si configurano nelle opzioni dell'integrazione Indici Energia o dalla pagina Habix, non nella card.</div>
      </div>`;
      const form = document.createElement("ha-form");
      form.hass = this._hass;
      const data = { ...(this._config || {}) };
      for (const f of schema)
        if (data[f.name] === undefined && f.default !== undefined) data[f.name] = f.default;
      form.data = data;
      form.schema = schema;
      form.computeLabel = field => field.label || field.name;
      form.addEventListener("value-changed", ev => {
        const config = { ...(this._config || {}) };
        for (const f of schema) {
          const v = ev.detail.value ? ev.detail.value[f.name] : undefined;
          if (v === "" || v === null || v === undefined ||
              (f.default !== undefined && v === f.default)) delete config[f.name];
          else config[f.name] = v;
        }
        this._config = config;
        this.dispatchEvent(new CustomEvent("config-changed", {
          detail: { config }, bubbles: true, composed: true,
        }));
      });
      this.firstElementChild.appendChild(form);
    }
  };
}
for (const [tag, cls] of [
  ["indici-energia-card", IndiciEnergiaCard],
  ["indici-energia-luce-card", IndiciEnergiaLuceCard],
  ["indici-energia-gas-card", IndiciEnergiaGasCard],
  ["indici-energia-card-editor", ieEditorClass("combinata")],
  ["indici-energia-luce-card-editor", ieEditorClass("luce")],
  ["indici-energia-gas-card-editor", ieEditorClass("gas")],
]) {
  if (!customElements.get(tag)) customElements.define(tag, cls);
}
window.customCards = window.customCards || [];
for (const card of [
  { type: "indici-energia-luce-card", name: "Indici Energia · Luce",
    description: "PUN, confronto bidirezionale fissa/indicizzata, proposte ARERA a costo totale, PUN orario e costo avvio.",
    preview: true },
  { type: "indici-energia-gas-card", name: "Indici Energia · Gas",
    description: "PSV, confronto bidirezionale indicizzata/fissa, proposte ARERA a costo totale e storico.",
    preview: true },
  { type: "indici-energia-card", name: "Indici Energia",
    description: "Card combinata Luce + Gas (legacy): preferire le card separate.",
    preview: true },
]) {
  if (!window.customCards.some(c => c.type === card.type))
    window.customCards.push(card);
}
console.info(`Indici Energia card ${VERSION}`);
