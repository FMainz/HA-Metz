// HA-Metz programme guide. Local data only; all refreshes run on the HA server.
const metzEpgEsc = value => String(value ?? '').replace(/[&<>"']/g, c =>
  ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const METZ_EPG_WINDOW = 3 * 3600000;
// Keep the last half-hour visible on the next three-hour page.
const METZ_EPG_STEP = METZ_EPG_WINDOW - 1800000;
const metzEpgStationOrder = rows => [...(rows||[])].sort((a,b)=>
  (a.channel_number??65536)-(b.channel_number??65536)||a.station_id-b.station_id);
const metzEpgTVs = hass => Object.values(hass?.entities || {})
  .filter(e => e.platform === 'metz' && e.entity_id.startsWith('media_player.'))
  .map(e => ({id:e.entity_id, name:hass.states[e.entity_id]?.attributes?.friendly_name || e.entity_id}));
const metzEpgClock = value => new Date(value).toLocaleTimeString('de-DE', {hour:'2-digit', minute:'2-digit', hourCycle:'h23'});
const metzEpgDate = value => new Date(value).toLocaleString('de-DE', {weekday:'short', day:'2-digit', month:'2-digit', hour:'2-digit', minute:'2-digit', hourCycle:'h23'});
// Align to the preceding quarter hour, then include one more quarter:
// 15–30 minutes of recent programmes, while keeping readable tick labels.
const metzEpgStart = (now=Date.now()) => Math.floor(now/900000)*900000-900000;

const metzEpgProblem = error => {
  const raw=String(error?.message || error || '');
  const messages=[
    ['TV is off; waking was not requested','Der Fernseher ist im Standby. Bitte „TV einschalten und aktualisieren“ wählen.'],
    ['TV state or user intent changed; no wake sent','Der TV-Zustand hat sich geändert. Es wurde kein Einschaltbefehl gesendet.'],
    ['TV did not become reachable after Wake-on-LAN','Der Fernseher reagiert nach dem Einschalten nicht. Bitte prüfen.'],
    ['TV power state is not stable','Der TV-Zustand wird noch ermittelt. Bitte warten.'],
    ['Wake-on-LAN requires a configured MAC address','Zum Einschalten ist die MAC-Adresse in der Integration erforderlich.'],
    ['No TV stations received','Keine TV-Sender gefunden. Bitte aktualisieren, sobald der Fernseher bereit ist.'],
    ['TV became unavailable before the station list was loaded','Der Fernseher ist nicht mehr erreichbar. Die Senderliste konnte nicht geladen werden.'],
    ['TV not automatically returned to standby','Der Fernseher konnte nicht automatisch in Standby versetzt werden. Bitte TV-Zustand prüfen.'],
    ['EPG refresh is already running','Die Programmübersicht wird bereits aktualisiert.'],
    ['EPG-Speicher ist noch nicht verfügbar','Der EPG-Speicher ist noch nicht verfügbar. Bitte warten.'],
    ['EPG-Aktualisierung abgebrochen','EPG-Aktualisierung abgebrochen; TV-Zustand prüfen.'],
    ['EPG-Aktualisierung konnte nicht gestartet werden','EPG-Aktualisierung konnte nicht gestartet werden.'],
    ['EPG-Aktualisierung nicht abgeschlossen','EPG-Aktualisierung nicht abgeschlossen. Bitte erneut versuchen.'],
    ['Station not found in the TV station list','Sender nicht in der TV-Senderliste gefunden.'],
    ['Senderwahl durch eine andere TV-Bedienung abgebrochen','Senderwahl durch andere Bedienung abgebrochen.'],
    ['Fernseher oder gewünschte Quelle hat nicht rechtzeitig geantwortet','Fernseher oder TV-Eingang hat nicht rechtzeitig geantwortet.'],
    ['Senderwechsel wurde vom Fernseher nicht bestätigt','Senderwechsel wurde nicht bestätigt. Bitte TV prüfen.'],
    ['TV-Eingang nicht bestätigt','TV-Eingang wurde nicht bestätigt.'],
    ['Sender nicht in der TV-Senderliste gefunden','Sender nicht in der TV-Senderliste gefunden.'],
    ['Programmdaten haben sich geändert','Die Programmdaten haben sich geändert. Bitte aktualisieren.'],
    ['Eine andere TV-Aktion läuft bereits','Eine andere TV-Aktion läuft bereits. Bitte warten.'],
    ['Choose valid TV stations','Bitte gültige Sender und einen Zeitraum von ein bis sieben Tagen wählen.'],
    ['Keine Antwort von Home Assistant','Keine Antwort von Home Assistant. Bitte warten und erneut versuchen.'],
    ['Zuerst einen Metz Media Player auswählen','Bitte zuerst einen Metz Media Player auswählen.']
  ];
  const matched=messages.filter(([key])=>raw.includes(key)).map(([,label])=>label);
  return matched.length ? matched.join(' ') : 'Aktion konnte nicht bestätigt werden. Bitte HA-Protokoll bzw. Timerliste prüfen.';
};

class MetzEpgCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({mode:'open'});
    this.cfg = {};
    this.data = null;
    this.windowStart = metzEpgStart();
    this.draft = [];
    this.days = 3;
    this.selected = null;
    this.settings = false;
    this.busy = false;
    this.message = '';
    this.generation = 0;
  }
  static getStubConfig(hass) {
    const tvs=metzEpgTVs(hass); return {entity:tvs.length===1?tvs[0].id:undefined, title:'Metz Programmübersicht'};
  }
  static getConfigElement() { return document.createElement('metz-epg-card-editor'); }
  getCardSize() { return 3+(this.data?.stations?.length || 2); }
  setConfig(config) {
    this.cfg = {...config};
    this.data = null;
    this.selected = null;
    this.draft = [];
    this.settings = false;
    this.generation++;
    this.busy = false;
    this.render();
    if (this.isConnected && this.ha) this.load();
  }
  get entity() { const tvs=metzEpgTVs(this.ha); return this.cfg.entity || (tvs.length===1?tvs[0].id:undefined); }
  get phase() { return this.ha?.states?.[this.entity]?.attributes?.power_phase; }
  get playingStation() {
    const id=this.ha?.states?.[this.entity]?.attributes?.station_id;
    return this.phase==='on' && Number.isInteger(Number(id)) && Number(id)>0 ? Number(id) : null;
  }
  isPlaying(station,event,now=Date.now()) {
    return this.playingStation===station.station_id && Date.parse(event.start)<=now && Date.parse(event.end)>now;
  }
  scheduledTimer(station,event) {
    if(station.channel_number==null)return null;
    const start=Date.parse(event.start), end=Date.parse(event.end);
    return (this.data?.timers||[]).find(t=>{
      if(t.channel_number!==station.channel_number)return false;
      const a=Date.parse(t.start), b=Date.parse(t.end);
      if(!(b>start&&a<end)) return false;
      return (a===start&&b>=end&&b-end<60000) ||
        (event.event_id>0&&t.event_id===event.event_id);
    })||null;
  }
  set hass(value) {
    const oldEntity = this.entity, oldPhase = this.phase, oldStation=this.playingStation;
    this.ha = value;
    if (oldEntity !== this.entity) {
      this.data = null; this.selected = null; this.draft = []; this.settings = false;
      this.generation++; this.busy=false; this._initialLoad=false;
    }
    if (this.isConnected && !this.data && !this.busy && !this._initialLoad) {
      this._initialLoad = true;
      this.load();
    }
    if (oldPhase !== this.phase || oldEntity !== this.entity || oldStation!==this.playingStation) this.render();
  }
  connectedCallback() {
    if (this.interval) clearInterval(this.interval);
    this.interval = setInterval(() => { if (!this.busy) this.load(); }, 30000);
    this.render();
    if (this.ha) this.load();
  }
  disconnectedCallback() {
    clearInterval(this.interval);
    this.interval = null;
    this.generation++;
    this.busy = false;
  }
  async call(service, data={}, entity=this.entity) {
    if (!entity) throw new Error('Zuerst einen Metz Media Player auswählen.');
    const result = await this.ha.callWS({type:'call_service', domain:'metz', service,
      target:{entity_id:entity}, service_data:data, return_response:true});
    const response = result?.response?.[entity];
    if (!response) throw new Error('Keine Antwort von Home Assistant.');
    return response;
  }
  async load() {
    if (!this.entity || this.busy) return;
    const generation = this.generation, entity = this.entity;
    this.busy = true;
    try {
      const data = await this.call('get_epg_cache', {}, entity);
      if (generation !== this.generation || entity !== this.entity) return;
      this.data = data;
      if (this.selected) {
        const station=data.stations?.find(s=>s.station_id===this.selected.station.station_id);
        const event=station?.events?.find(e=>e.event_id===this.selected.event.event_id&&e.start===this.selected.event.start);
        this.selected=event?{station,event}:null;
      }
      if (!this.settings) {
        this.draft = data.station_ids?.length ? [...data.station_ids] :
          metzEpgStationOrder(data.catalog).slice(0,6).map(s=>s.station_id);
        this.days = data.days || 3;
      }
    } catch (e) {
      if (generation === this.generation) this.message = metzEpgProblem(e);
    } finally {
      if (generation === this.generation) { this.busy = false; this.render(); }
    }
  }
  async configure() {
    if (this.busy) return;
    const generation = this.generation, entity=this.entity;
    this.busy=true; this.message=''; this.render();
    try {
      const response = await this.call('configure_epg_cache',
        {station_ids:this.draft.map(Number), days:Number(this.days)}, entity);
      if(generation !== this.generation) return;
      this.data=response;
      this.settings=false;
      this.message=this.phase==='on' ? 'Aktualisierung angefordert.' : 'Auswahl gespeichert. Aktualisierung beim nächsten Einschalten.';
    } catch(e) { if(generation===this.generation) this.message=metzEpgProblem(e); }
    finally { if(generation===this.generation){this.busy=false;this.render();} }
  }
  async refresh() {
    if(this.busy || this.data?.manual_busy || !this.entity || !['on','off'].includes(this.phase)) return;
    const wake = this.phase === 'off';
    if(wake && !window.confirm('Der Fernseher wird für die EPG-Aktualisierung kurz eingeschaltet und danach wieder in Standby versetzt. Fortfahren?')) return;
    const generation=this.generation, entity=this.entity;
    this.busy=true;this.message='';this.render();
    try {
      const result=await this.call('refresh_epg_cache',{wake_if_off:wake},entity);
      if(generation!==this.generation)return;
      this.data=result;
      this.message='Aktualisierung angefordert.';
    } catch(e) { if(generation===this.generation)this.message=metzEpgProblem(e); }
    finally { if(generation===this.generation){this.busy=false;this.render();} }
  }
  async keepTVOn() {
    try {
      this.data=await this.call('keep_epg_tv_on');
      this.message='Der Fernseher bleibt eingeschaltet.';
    } catch(e){this.message=metzEpgProblem(e);}
    this.render();
  }
  async watch(station,event) {
    if(this.busy || this.isPlaying(station,event) || !['on','off'].includes(this.phase) ||
        Date.parse(event.start)>Date.now() || Date.parse(event.end)<=Date.now()) return;
    const wake=this.phase==='off', entity=this.entity, generation=this.generation;
    if(wake && !window.confirm('Fernseher einschalten und „'+station.station_name+'“ ansehen?')) return;
    this.selected={station,event};
    this.busy=true;
    this.message=wake?'Fernseher wird eingeschaltet, warte auf Senderbestätigung …':'Sender wird gewählt …';
    this.render();
    try {
      const result=await this.call('watch_station',{station_id:station.station_id,wake_if_off:wake},entity);
      if(generation!==this.generation)return;
      this.message='Sender bestätigt: '+(result.station_name || station.station_name);
    } catch(e) { if(generation===this.generation)this.message=metzEpgProblem(e); }
    finally { if(generation===this.generation){this.busy=false;this.render();} }
  }
  async record() {
    const selected = this.selected;
    if(!selected || this.scheduledTimer(selected.station,selected.event) || this.data?.manual_busy || !['on','off'].includes(this.phase) || Date.parse(selected.event.start) <= Date.now() || this.busy) return;
    const {station,event}=selected, entity=this.entity, generation=this.generation;
    const wake=this.phase==='off';
    if (!window.confirm('Aufnahmetimer für „'+event.title+'“ anlegen?'+
        (wake?' Der TV wird dafür bei Bedarf kurz eingeschaltet und danach in Standby versetzt.':'')+
        (station.stale?' Die älteren Programmdaten werden dabei überprüft.':''))) return;
    this.busy=true;this.message='Programmdaten und Timer werden geprüft …';this.render();
    try {
      const result=await this.call('create_timer',{station_id:station.station_id,start:event.start,
        duration_minutes:Math.ceil((Date.parse(event.end)-Date.parse(event.start))/60000),
        wake_if_off:wake, expected_event_id:event.event_id, expected_end:event.end},entity);
      if(generation!==this.generation) return;
      if(Array.isArray(result.timers))this.data={...this.data,timers:result.timers};
      else if(result.timer)this.data={...this.data,timers:[...(this.data?.timers||[]).filter(t=>t.timer_id!==result.timer.timer_id),result.timer]};
      this.message=result.created ? 'Aufnahmetimer bestätigt: '+result.timer.title :
        'Aufnahmetimer war bereits vorhanden: '+result.timer.title;
      if(result.power_result==='standby')this.message+=' · TV wieder im Standby.';
      if(result.power_result==='kept_on')this.message+=' · TV vorsichtshalber angelassen. Bitte Zustand prüfen.';
    } catch(e) { if(generation===this.generation) this.message=metzEpgProblem(e); }
    finally { if(generation===this.generation){this.busy=false;this.render();} }
  }
  render() {
    const now=Date.now(), earliest=metzEpgStart(now);
    // Keep navigation within the short recent viewing window.
    this.windowStart=Math.max(earliest,this.windowStart);
    const canGoBack=this.windowStart>earliest;
    const data=this.data, end=this.windowStart+METZ_EPG_WINDOW;
    const showNow=now>=this.windowStart&&now<end;
    const nowPosition=(now-this.windowStart)/METZ_EPG_WINDOW*100;
    const marker=showNow?`<span class="now-line" style="left:${nowPosition}%" aria-hidden="true"></span>`:'';
    const rows=data?.stations || [], catalog=metzEpgStationOrder(data?.catalog);
    const storage=data?.storage_error ? ' · Speicherfehler: Daten ggf. nur vorübergehend verfügbar' : '';
    const manualLabels={checking:'TV-Zustand wird geprüft',waking:'TV wird eingeschaltet',refreshing:'EPG-Daten werden gelesen',standby:'Standby-Rückkehr wird geprüft',returning:'TV kehrt in Standby zurück',
      complete:'Letzte manuelle Aktualisierung beendet',kept_on:'TV nach Aktualisierung bewusst angelassen',error:'Aktualisierung beendet · Hinweis beachten'};
    const progress=data?.refreshing&&data.refresh_total>0?' · '+data.refresh_done+'/'+data.refresh_total+' Sender':'';
    const status=(data?.manual_busy || ['error','kept_on'].includes(data?.manual_status) ? manualLabels[data.manual_status] :
      data?.refreshing?'EPG wird aktualisiert':({on:'TV erreichbar',off:'TV im Standby oder nicht erreichbar',turning_on:'TV wird eingeschaltet',turning_off:'TV schaltet ab'}[this.phase]||'TV-Zustand wird ermittelt'))+progress+storage;
    const sel=this.selected;
    const event=sel?.event;
    const scroll=this.shadowRoot.querySelector('.scroll')?.scrollLeft || 0;
    const stationScroll=this.shadowRoot.querySelector('.stations')?.scrollTop || 0;
    this.shadowRoot.innerHTML=`<style>
      :host{display:block;color:var(--primary-text-color,#182831);font:500 14px/1.35 system-ui}
      ha-card{display:block;padding:16px;background:var(--card-background-color,#fff);border-radius:16px}
      header{display:flex;gap:8px;align-items:center;justify-content:space-between;flex-wrap:wrap}
      h2{margin:0;font-size:19px}small,.sub{color:var(--secondary-text-color,#666)}
      .toolbar{display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin:10px 0}
      button,select{font:inherit;color:inherit;background:color-mix(in srgb,currentColor 7%,transparent);
        border:1px solid var(--divider-color,#8886);border-radius:8px;padding:8px 10px;cursor:pointer}
      button:hover{background:color-mix(in srgb,currentColor 12%,transparent)}
      button:focus-visible,input:focus-visible{outline:2px solid var(--primary-color,#168c99)}
      button:disabled{opacity:.45;cursor:default}
      .scroll{overflow-x:auto;container-type:inline-size;border:1px solid var(--divider-color,#8886);border-radius:10px}
      .grid{min-width:740px}.row{display:grid;grid-template-columns:145px 1fr;border-bottom:1px solid var(--divider-color,#8886)}
      .row:last-child{border-bottom:0}.station{padding:9px;font-weight:650;overflow-wrap:anywhere;position:sticky;left:0;z-index:2;
        background:var(--card-background-color,#fff);border-right:1px solid var(--divider-color,#8886)}
      .station small{font-weight:400;display:block;font-size:11px}
      .axis{position:relative;isolation:isolate;display:grid;grid-template-columns:repeat(6,1fr);align-items:center;font-size:12px}
      .axis span:not(.now-line){padding:7px;border-left:1px solid var(--divider-color,#8886)}
      .now-line{position:absolute;top:0;bottom:0;width:0;border-left:2px dashed var(--error-color,#c64242);
        z-index:3;pointer-events:none;transform:translateX(-1px)}
      .now-clock{color:var(--error-color,#c64242);font-weight:650}
      .lane{min-height:74px;position:relative;isolation:isolate;overflow:hidden;background:repeating-linear-gradient(to right,transparent 0,transparent calc(16.666% - 1px),var(--divider-color,#8886) calc(16.666% - 1px),var(--divider-color,#8886) 16.666%)}
      .event{position:absolute;top:3px;bottom:3px;box-sizing:border-box;overflow:hidden;text-align:left;
        padding:5px 7px;background:color-mix(in srgb,var(--primary-color,#168c99) 12%,var(--card-background-color,#fff));
        border:1px solid color-mix(in srgb,var(--primary-color,#168c99) 40%,transparent)}
      .event.current{border:2px solid var(--primary-color,#168c99);padding-right:34px}
      .event.past{background:color-mix(in srgb,var(--secondary-text-color,#777) 12%,var(--card-background-color,#fff));
        color:var(--secondary-text-color,#666);border-color:var(--divider-color,#8886)}
      .event.playing{padding-right:7px;border:2px solid var(--success-color,#219653);
        background:color-mix(in srgb,var(--success-color,#219653) 29%,var(--card-background-color,#fff))}
      .event.playing small{color:var(--primary-text-color,#182831)}
      /* Short clipped programmes must fit their exact time slot, not the
         minimum space normally needed for text and a separate Play icon. */
      .event.compact{min-width:0;padding:0 2px;text-align:center;border-radius:4px}
      .event.compact.narrow{padding:0;border-width:1px}
      .event.compact strong{display:block;overflow:hidden;text-overflow:ellipsis}
      .event.compact small{display:none}
      .watch{position:absolute;top:calc(50% - 14px);height:28px;max-width:28px;padding:0;
        z-index:1;border:0;border-radius:6px;color:var(--text-primary-color,#fff);
        background:var(--primary-color,#168c99);font-size:15px;line-height:28px}
      .watch:hover{background:var(--primary-color,#168c99);filter:brightness(.9)}
      .event strong,.event small{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
      .empty{padding:24px;color:var(--secondary-text-color,#666)}
      .details{position:sticky;left:0;box-sizing:border-box;width:100cqw;max-width:100%;
        padding:13px 16px;border-bottom:1px solid var(--divider-color,#8886);
        border-left:3px solid var(--primary-color,#168c99);
        background:color-mix(in srgb,var(--primary-color,#168c99) 6%,var(--card-background-color,#fff))}
      .event[aria-expanded=true]{outline:2px solid var(--primary-color,#168c99);outline-offset:-2px}
      .details h3{margin:5px 0}.details p{white-space:pre-wrap;overflow-wrap:anywhere}
      .stations{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:7px;max-height:230px;overflow:auto;margin:8px 0}
      .stations label{display:flex;align-items:center;gap:5px}.settings{margin:8px 0;padding:10px;border:1px solid var(--divider-color,#8886);border-radius:8px}
      output{display:block;margin-top:8px;overflow-wrap:anywhere}.status{margin-top:4px}
      .record,.timer-mark{color:var(--error-color,#b92d2d);font-weight:650}
      </style><ha-card>
        <header><h2>${metzEpgEsc(this.cfg.title || 'Metz Programmübersicht')}</h2>
          <button data-act="settings" aria-expanded="${this.settings}" title="${this.settings?'Senderauswahl einklappen':'Senderauswahl aufklappen'}">Sender · ${data?.station_ids?.length || 0} <span aria-hidden="true">${this.settings?'▴':'▾'}</span></button></header>
        <div class="status sub">${metzEpgEsc(status)}
        ${data?.manual_status==='error'?` · <span title="${metzEpgEsc(data.manual_message)}">${metzEpgEsc(metzEpgProblem(data.manual_message))}</span>`:''}
        ${data?.manual_busy&&data?.manual_initial_power==='off'&&data?.manual_status!=='returning'?` <button data-act="keep-on">TV anlassen</button>`:''}</div>
        ${this.settings?`<div class="settings"><b>Sender auswählen</b> <span class="sub" id="selection-count">${this.draft.length} ausgewählt</span>
          <div class="toolbar"><label>Erste <input id="preset-stations" type="number" min="1" max="${catalog.length}" value="${Math.max(1,this.presetCount??(this.draft.length||Math.min(6,catalog.length)))}" ${!catalog.length?'disabled':''} style="width:5em"> Sender</label>
          <button data-act="select-first" ${!catalog.length?'disabled':''}>Übernehmen</button><button data-act="select-all" ${!catalog.length?'disabled':''}>Alle auswählen</button><button data-act="select-none" ${!catalog.length?'disabled':''}>Auswahl leeren</button></div>
          <div class="stations">${catalog.length?catalog.map(s=>`<label><input type="checkbox" data-station="${s.station_id}" ${this.draft.includes(s.station_id)?'checked':''}>
              ${metzEpgEsc(s.channel_number ? s.channel_number+' · '+s.station_name : s.station_name || s.station_id)}</label>`).join(''):'Senderliste noch nicht verfügbar.'}</div>
          <label>Vorschau <select id="days">${[1,2,3,4,5,6,7].map(d=>`<option value="${d}" ${d===Number(this.days)?'selected':''}>${d} Tage</option>`).join('')}</select></label>
          <button data-act="configure" ${this.busy||data?.manual_busy||!this.draft.length?'disabled':''}>Auswahl speichern &amp; bei laufendem TV laden</button>
          <small>Viele Sender können die Aktualisierungszeit verlängern.</small></div>`:''}
        <div class="toolbar"><button data-act="prevday" title="Einen Tag zurück" ${canGoBack?'':'disabled'}>« Tag</button><button data-act="prev" title="2½ Stunden zurück (30 Minuten Überlappung)" ${canGoBack?'':'disabled'}>‹</button><button data-act="now">Jetzt</button>
          <button data-act="next" title="2½ Stunden weiter (30 Minuten Überlappung)">›</button><button data-act="nextday" title="Einen Tag weiter">Tag »</button>
          <b>${metzEpgDate(this.windowStart)} – ${metzEpgClock(end)}</b>${showNow?'<small class="now-clock">Jetzt: '+metzEpgClock(now)+'</small>':''}
          <button data-act="refresh" ${this.busy||data?.manual_busy||data?.refreshing||!this.entity||!['on','off'].includes(this.phase)?'disabled':''}>${this.phase==='off'?'TV einschalten und aktualisieren':'Aktualisieren'}</button>
          ${this.phase==='off'?'<small class="standby-hint">(Danach automatisch zurück in Standby)</small>':''}</div>
        ${rows.length?`<div class="scroll"><div class="grid"><div class="row"><div class="station">Sender</div><div class="axis">${Array.from({length:6},(_,i)=>`<span>${metzEpgClock(this.windowStart+i*1800000)}</span>`).join('')}${marker}</div></div>
        ${rows.map((s,si)=> {
          const events=(s.events||[]).map((e,i)=>({e,i})).filter(({e})=>Date.parse(e.start)<end&&Date.parse(e.end)>this.windowStart);
          return `<div class="row" data-station-id="${s.station_id}"><div class="station">${metzEpgEsc(s.channel_number?s.channel_number+' · '+(s.station_name||s.station_id):s.station_name||s.station_id)}
          <small title="${metzEpgEsc(s.sampled_at?'Stand: '+metzEpgDate(s.sampled_at):'Noch keine Messung')}">${s.available_until?'bis '+metzEpgDate(s.available_until):'keine Vorschau'}${s.stale?' · älter':''}</small></div>
          <div class="lane">${events.length?events.map(({e,i})=>{
            const a=Math.max(this.windowStart,Date.parse(e.start)), b=Math.min(end,Date.parse(e.end));
            const past=Date.parse(e.end)<=now, current=Date.parse(e.start)<=now&&!past, playing=this.isPlaying(s,e,now);
            const compact=b-a<=20*60000, narrow=b-a<=10*60000;
            const scheduled=this.scheduledTimer(s,e);
            const label=metzEpgClock(e.start)+'–'+metzEpgClock(e.end)+' · '+(e.title||'–')+(playing?' · Läuft bereits':'')+(scheduled?' · Aufnahme programmiert':'');
            return `<button class="event ${past?'past':''} ${current?'current':''} ${playing?'playing':''} ${compact?'compact':''} ${narrow?'narrow':''}" data-event="${si}:${i}" aria-expanded="${sel?.station.station_id===s.station_id && sel.event.event_id===e.event_id && sel.event.start===e.start}" style="left:${(a-this.windowStart)/METZ_EPG_WINDOW*100}%;width:${(b-a)/METZ_EPG_WINDOW*100}%"
             title="${metzEpgEsc(label)}" aria-label="${metzEpgEsc(label)}"><small>${metzEpgClock(e.start)}–${metzEpgClock(e.end)}${playing?' · Läuft bereits':''}</small><strong>${scheduled?'<span class="timer-mark" aria-hidden="true">● </span>':''}${narrow?(scheduled?'':'…'):metzEpgEsc(e.title||'–')}</strong></button>
             ${current&&!playing&&!compact?`<button class="watch" data-watch="${si}:${i}" style="right:${100-(b-this.windowStart)/METZ_EPG_WINDOW*100}%;width:min(28px,${(b-a)/METZ_EPG_WINDOW*100}%)"
             aria-label="${metzEpgEsc((s.station_name||'Sender')+' jetzt ansehen')}" title="Jetzt ansehen"
             ${this.busy||!['on','off'].includes(this.phase)?'disabled':''}>▶</button>`:''}`;
          }).join(''):'<div class="empty">Keine Programmdaten im Zeitfenster</div>'}${marker}</div></div>
          ${event&&sel.station.station_id===s.station_id?`<section class="details" data-details-station="${s.station_id}"><small>${metzEpgEsc(sel.station.station_name)} · ${metzEpgDate(event.start)}–${metzEpgClock(event.end)}</small>
          <h3>${metzEpgEsc(event.title)}</h3><p>${metzEpgEsc(event.short)}</p><p>${metzEpgEsc(event.long)}</p>
          ${Date.parse(event.start)<=now&&Date.parse(event.end)>now?`<button data-act="watch-detail" ${this.busy||this.isPlaying(sel.station,event,now)||!['on','off'].includes(this.phase)?'disabled':''}>${this.isPlaying(sel.station,event,now)?'Läuft bereits':'▶ Jetzt ansehen'}</button>`:''}
          <button class="record" data-act="record" ${this.busy||this.scheduledTimer(sel.station,event)||data?.manual_busy||!['on','off'].includes(this.phase)||Date.parse(event.start)<=now?'disabled':''}>${this.scheduledTimer(sel.station,event)?'● Aufnahme programmiert':'● Aufnehmen'}</button>
          <button data-act="close">Schließen</button>${sel.station.stale?'<p class="sub">Programmdaten sind älter. Vor dem Anlegen werden sie am TV überprüft.</p>':''}<output role="status">${metzEpgEsc(this.message)}</output></section>`:''}`;
        }).join('')}</div></div>`:'<div class="empty">Klicke auf „Aktualisieren“, um die ersten sechs TV-Sender zu laden. Anschließend kannst du die Auswahl über „Sender“ ändern.</div>'}
        ${!event?`<output role="status">${metzEpgEsc(this.message)}</output>`: ''}
      </ha-card>`;
    const scroller=this.shadowRoot.querySelector('.scroll'); if(scroller)scroller.scrollLeft=scroll;
    const stationScroller=this.shadowRoot.querySelector('.stations'); if(stationScroller)stationScroller.scrollTop=stationScroll;
    this.shadowRoot.querySelector('ha-card').onclick=e=>{
      const button=e.target.closest('button');
      if(!button||button.disabled)return;
      if(button.dataset.watch){
        const [si,i]=button.dataset.watch.split(':').map(Number);
        this.watch(rows[si],rows[si].events[i]);return;
      }
      if(button.dataset.event){
        const [si,i]=button.dataset.event.split(':').map(Number);
        const station=rows[si], chosen=station.events[i];
        const same=this.selected?.station.station_id===station.station_id &&
          this.selected.event.event_id===chosen.event_id && this.selected.event.start===chosen.start;
        this.selected=same?null:{station,event:chosen};
        this.message='';
        this.render();return;
      }
      switch(button.dataset.act){
        case 'settings':this.settings=!this.settings;this.presetCount=this.draft.length||null;break;
        case 'select-first':{
          const count=Number(this.shadowRoot.querySelector('#preset-stations').value);
          if(!Number.isInteger(count)||count<1||count>catalog.length){
            this.message='Bitte eine Anzahl von 1 bis '+catalog.length+' wählen.';
            break;
          }
          this.presetCount=count;
          this.draft=catalog.slice(0,count).map(s=>s.station_id);
          this.message='';
          break;
        }
        case 'select-all':this.draft=[...new Set(catalog.map(s=>s.station_id))];this.presetCount=this.draft.length;break;
        case 'select-none':this.draft=[];break;
        case 'prevday':this.windowStart=Math.max(metzEpgStart(),this.windowStart-86400000);this.selected=null;break;
        case 'nextday':this.windowStart+=86400000;this.selected=null;break;
        case 'prev':this.windowStart=Math.max(metzEpgStart(),this.windowStart-METZ_EPG_STEP);this.selected=null;break;
        case 'next':this.windowStart=Math.max(metzEpgStart(),this.windowStart)+METZ_EPG_STEP;this.selected=null;break;
        case 'now':this.windowStart=metzEpgStart();this.selected=null;break;
        case 'close':this.selected=null;break;
        case 'configure':this.configure();return;
        case 'refresh':this.refresh();return;
        case 'keep-on':this.keepTVOn();return;
        case 'watch-detail':if(this.selected)this.watch(this.selected.station,this.selected.event);return;
        case 'record':this.record();return;
      }
      this.render();
    };
    this.shadowRoot.querySelector('ha-card').onchange=e=>{
      if(e.target.id==='days'){this.days=Number(e.target.value);return;}
      if(e.target.id==='preset-stations'){this.presetCount=Number(e.target.value);return;}
      if(e.target.dataset.station!==undefined){
        const uid=Number(e.target.dataset.station);
        this.draft=e.target.checked?[...new Set([...this.draft,uid])]:this.draft.filter(id=>id!==uid);
        this.shadowRoot.querySelector('#selection-count').textContent=this.draft.length+' ausgewählt';
        this.shadowRoot.querySelector('[data-act="configure"]').disabled=this.busy||!!data?.manual_busy||!this.draft.length;
      }
    };
  }
}

class MetzEpgCardEditor extends HTMLElement {
  constructor(){super();this.attachShadow({mode:'open'});}
  setConfig(config){this.cfg={...config};this.render();}
  set hass(value){this.ha=value;this.render();}
  render(){
    if(!this.cfg)return;
    const entries=metzEpgTVs(this.ha);
    this.shadowRoot.innerHTML=`<style>label{display:block;margin:10px 0}select,input{display:block;width:100%;padding:8px;box-sizing:border-box;color:var(--primary-text-color);background:var(--card-background-color);border:1px solid var(--divider-color);border-radius:6px}</style>
      <label>Fernseher<select id="entity"><option value="">Automatisch</option>${entries.map(t=>`<option value="${metzEpgEsc(t.id)}" ${this.cfg.entity===t.id?'selected':''}>${metzEpgEsc(t.name)}</option>`).join('')}</select></label>
      <label>Titel<input id="title" value="${metzEpgEsc(this.cfg.title||'Metz Programmübersicht')}"></label>`;
    for(const input of this.shadowRoot.querySelectorAll('select,input'))input.onchange=e=>{
      this.cfg={...this.cfg,[e.target.id]:e.target.value};
      this.dispatchEvent(new CustomEvent('config-changed',{detail:{config:this.cfg},bubbles:true,composed:true}));
    };
  }
}

if(!customElements.get('metz-epg-card-editor'))customElements.define('metz-epg-card-editor',MetzEpgCardEditor);
if(!customElements.get('metz-epg-card'))customElements.define('metz-epg-card',MetzEpgCard);
window.customCards=window.customCards||[];
if(!window.customCards.some(card=>card.type==='metz-epg-card'))window.customCards.push({
  type:'metz-epg-card',name:'Metz Programmübersicht',description:'EPG mit lokalem Cache und Aufnahmetimern',preview:true
});
