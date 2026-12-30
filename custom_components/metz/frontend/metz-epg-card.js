// HA-Metz programme guide. Local data only; all refreshes run on the HA server.
const metzEpgEsc = value => String(value ?? '').replace(/[&<>"']/g, c =>
  ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const METZ_EPG_WINDOW = 3 * 3600000;
// Keep the last half-hour visible on the next three-hour page.
const METZ_EPG_STEP = METZ_EPG_WINDOW - 1800000;
const metzEpgArray = value => Array.isArray(value)?value:[];
const metzEpgStationId = id => Number.isInteger(id)&&id>=1&&id<=65535;
const metzEpgRows = rows => metzEpgArray(rows).filter(s=>metzEpgStationId(s?.station_id));
const metzEpgEvent = e => Number.isInteger(e?.event_id)&&e.event_id>=0&&e.event_id<=65535
  &&typeof e.start==='string'&&typeof e.end==='string'
  &&Number.isFinite(Date.parse(e.start))&&Date.parse(e.end)>Date.parse(e.start);
const metzEpgSameEvent = (a,b) => metzEpgEvent(a)&&metzEpgEvent(b)&&a.event_id===b.event_id
  &&a.start===b.start&&a.end===b.end;
const metzEpgStationOrder = rows => metzEpgRows(rows).sort((a,b)=>
  (a.channel_number??65536)-(b.channel_number??65536)||a.station_id-b.station_id);
const metzEpgTVs = hass => Object.values(hass?.entities || {})
  .filter(e => e?.platform === 'metz' && typeof e.entity_id==='string' && e.entity_id.startsWith('media_player.'))
  .map(e => ({id:e.entity_id, name:hass?.states?.[e.entity_id]?.attributes?.friendly_name || e.entity_id}));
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
    ['Bereits ein Timer für diesen Zeitraum vorhanden','Für diesen Zeitraum ist bereits ein nicht eindeutig zuordenbarer Timer vorhanden. Bitte die Timerliste prüfen.'],
    ['refers to a different station','Der Fernseher meldet einen Timer für einen anderen Sender. Bitte die Timerliste prüfen.'],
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
    this.actionError = '';
    this.cacheError = '';
    this.confirmation = null;
    this.generation = 0;
    this.dataRevision=0;
    this.keepingTVOn=false;
  }
  static getStubConfig(hass) {
    const tvs=metzEpgTVs(hass); return {entity:tvs.length===1?tvs[0].id:undefined, title:'Metz Programmübersicht'};
  }
  static getConfigElement() { return document.createElement('metz-epg-card-editor'); }
  getCardSize() { return 3+(metzEpgRows(this.data?.stations).length || 2); }
  setConfig(config) {
    // Lovelace may reapply an equivalent configuration while laying out the
    // view. Do not clear the live programme grid (and collapse its height).
    if(this._configured&&this.cfg.entity===config.entity&&this.cfg.title===config.title)return;
    this._configured=true;
    this.cfg = {...config};
    this.data = null;
    this.selected = null;
    this.draft = [];
    this.settings = false;
    this.generation++;
    this.confirmation=null;
    this.message=this.actionError=this.cacheError='';
    this.busy = false;
    this._initialLoad=false;
    this.keepingTVOn=false;
    this.render();
    if (this.isConnected && this.player) this.load();
  }
  get entity() {
    const tvs=metzEpgTVs(this.ha);
    if(this.cfg.entity) return typeof this.cfg.entity==='string'&&this.cfg.entity.startsWith('media_player.')?this.cfg.entity:undefined;
    return tvs.length===1?tvs[0].id:undefined;
  }
  get player() { return this.ha?.states?.[this.entity]; }
  get phase() {
    const phase=this.player?.attributes?.power_phase;
    if(this.player?.state==='unavailable')return undefined;
    if(phase==='on'&&['on','playing'].includes(this.player?.state))return phase;
    if(phase==='off'&&this.player?.state==='off')return phase;
    return ['turning_on','turning_off'].includes(phase)?phase:undefined;
  }
  get canCall() { return !!this.player && typeof this.ha?.callWS==='function'; }
  get canControl() { return this.canCall && ['on','off'].includes(this.phase); }
  get canKeepOn() { return this.canCall && !!this.data?.manual_busy; }
  resolveSelection(station,event) {
    if(!metzEpgStationId(station?.station_id)||!metzEpgEvent(event))return null;
    const current=metzEpgRows(this.data?.stations).find(s=>s.station_id===station.station_id);
    const chosen=metzEpgArray(current?.events).find(e=>metzEpgSameEvent(e,event));
    return chosen?{station:current,event:chosen}:null;
  }
  resolveIndex(rows, index) {
    if(typeof index!=='string'||!/^\d+:\d+$/.test(index))return null;
    const [si,i]=index.split(':').map(Number);
    if(!Number.isSafeInteger(si)||!Number.isSafeInteger(i))return null;
    const station=rows[si];
    return this.resolveSelection(station,metzEpgArray(station?.events)[i]);
  }
  reconcileSelection() {
    if(this.selected)this.selected=this.resolveSelection(this.selected.station,this.selected.event);
  }
  get playingStation() {
    const id=this.ha?.states?.[this.entity]?.attributes?.station_id;
    return this.phase==='on' && Number.isInteger(Number(id)) && Number(id)>0 ? Number(id) : null;
  }
  isPlaying(station,event,now=Date.now()) {
    return metzEpgStationId(station?.station_id)&&metzEpgEvent(event)&&this.playingStation===station.station_id && Date.parse(event.start)<=now && Date.parse(event.end)>now;
  }
  scheduledTimer(station,event) {
    if(!metzEpgStationId(station?.station_id)||!metzEpgEvent(event))return null;
    const start=Date.parse(event.start), end=Date.parse(event.end);
    const normalize=name=>typeof name==='string'?name.trim().toLowerCase():'';
    return metzEpgArray(this.data?.timers).find(t=>{
      if(metzEpgStationId(t?.station_id)){
        if(t.station_id!==station.station_id)return false;
      }else if(normalize(t?.station_name)){
        // The TV's raw programme number may refer to a different list/slot.
        // Resolve a label only when the full catalogue makes it unambiguous.
        const matching=metzEpgRows(this.data?.catalog).filter(s=>normalize(s.station_name)===normalize(t.station_name));
        if(matching.length!==1||matching[0].station_id!==station.station_id)return false;
      }else if(station.channel_number==null||t?.channel_number!==station.channel_number)return false;
      const a=Date.parse(t.start), b=Date.parse(t.end);
      if(!(b>start&&a<end)) return false;
      return (a===start&&b>=end&&b-end<60000) ||
        (event.event_id>0&&t.event_id===event.event_id);
    })||null;
  }
  set hass(value) {
    const oldEntity = this.entity, oldPhase = this.phase, oldStation=this.playingStation, hadPlayer=!!this.player, hadCall=this.canCall;
    this.ha = value;
    if (oldEntity !== this.entity || hadPlayer!==!!this.player) {
      this.data = null; this.selected = null; this.draft = []; this.settings = false;
      this.generation++; this.confirmation=null; this.message=this.actionError=this.cacheError=''; this.busy=false; this._initialLoad=false; this.keepingTVOn=false;
    }
    if (this.isConnected && this.canCall && !this.data && !this.busy && !this._initialLoad) {
      this._initialLoad = true;
      this.load();
    }
    if (oldPhase !== this.phase || oldEntity !== this.entity || oldStation!==this.playingStation || hadPlayer!==!!this.player || hadCall!==this.canCall) this.render();
  }
  connectedCallback() {
    if (this.interval) clearInterval(this.interval);
    this.interval = setInterval(() => { if (!this.busy) this.load(); }, 30000);
    this.render();
    if (this.ha) this.load();
  }
  disconnectedCallback() {
    this._dashboardScrollRestore?.cancel();
    clearInterval(this.interval);
    this.interval = null;
    this.generation++;
    this.confirmation=null;
    this.message=this.actionError=this.cacheError='';
    this.busy = false;
    this.keepingTVOn=false;
  }
  async call(service, data={}, entity=this.entity) {
    if (!entity || entity!==this.entity || !this.canCall) throw new Error('Zuerst einen Metz Media Player auswählen.');
    const result = await this.ha.callWS({type:'call_service', domain:'metz', service,
      target:{entity_id:entity}, service_data:data, return_response:true});
    const response = result?.response?.[entity];
    if (!response || typeof response!=='object' || Array.isArray(response)) throw new Error('Keine Antwort von Home Assistant.');
    return response;
  }
  async load() {
    if (!this.canCall || this.busy || this.keepingTVOn) return;
    const generation = this.generation, entity = this.entity, revision=this.dataRevision;
    this.busy = true;
    if(this.confirmation)this.render();
    try {
      const data = await this.call('get_epg_cache', {}, entity);
      if (generation !== this.generation || entity !== this.entity || revision!==this.dataRevision) return;
      this.data = data;
      this.cacheError='';
      this.reconcileSelection();
      if (!this.settings) {
        this.draft = metzEpgArray(data.station_ids).length ? metzEpgArray(data.station_ids).filter(metzEpgStationId) :
          metzEpgStationOrder(data.catalog).slice(0,6).map(s=>s.station_id);
        this.days = data.days || 3;
      }
    } catch (e) {
      if (generation === this.generation && revision===this.dataRevision) this.cacheError = metzEpgProblem(e);
    } finally {
      if (generation === this.generation) { this.busy = false; this.render(); }
    }
  }
  async configure() {
    if (this.busy || this.data?.manual_busy || !this.canCall) return;
    const ids=[...new Set(this.draft)], days=Number(this.days);
    if(!ids.length||ids.some(id=>!metzEpgStationId(id))
        ||!Number.isInteger(days)||days<1||days>7)return;
    const generation = this.generation, entity=this.entity;
    this.busy=true; this.message=this.actionError=''; this.render();
    try {
      const response = await this.call('configure_epg_cache',
        {station_ids:ids, days}, entity);
      if(generation !== this.generation) return;
      this.data=response;
      this.settings=false;
      this.message=this.phase==='on' ? 'Aktualisierung angefordert.' : 'Auswahl gespeichert. Aktualisierung beim nächsten Einschalten.';
    } catch(e) { if(generation===this.generation){this.message='';this.actionError=metzEpgProblem(e);} }
    finally { if(generation===this.generation){this.busy=false;this.render();} }
  }
  requestConfirmation(kind,title,detail,station=null,event=null) {
    if(this.confirmation)return;
    const active=this.shadowRoot.activeElement;
    const focus=active ? ['act','event','watch'].find(k=>active.dataset[k]!==undefined):null;
    this.confirmation={kind,title,detail,station,event,generation:this.generation,entity:this.entity,
      phase:this.phase,focus:focus?{key:focus,value:active.dataset[focus]}:null};
    this.render();
  }
  hasApproval(approval,kind,station=null,event=null) {
    return approval===this.approvedConfirmation && !!approval && approval.kind===kind &&
      approval.generation===this.generation && approval.entity===this.entity && approval.phase===this.phase &&
      (!station || (approval.station?.station_id===station.station_id&&metzEpgSameEvent(approval.event,event)));
  }
  confirmationValid(pending) {
    if(!pending||pending.generation!==this.generation||pending.entity!==this.entity||
        pending.phase!==this.phase||!this.canControl)return false;
    if(pending.kind==='refresh')return !this.data?.manual_busy&&!this.data?.refreshing;
    const chosen=this.resolveSelection(pending.station,pending.event);
    if(!chosen||this.selected?.station.station_id!==chosen.station.station_id||
        !metzEpgSameEvent(this.selected?.event,chosen.event))return false;
    if(pending.kind==='watch')return !this.isPlaying(chosen.station,chosen.event)&&
        Date.parse(chosen.event.start)<=Date.now()&&Date.parse(chosen.event.end)>Date.now();
    return !this.data?.manual_busy&&!this.scheduledTimer(chosen.station,chosen.event)&&Date.parse(chosen.event.start)>Date.now();
  }
  finishConfirmation(accepted) {
    const pending=this.confirmation;
    if(!pending)return;
    const inline=!!this.shadowRoot.querySelector('dialog.inline-confirm');
    this.confirmation=null;
    if(accepted&&(!this.confirmationValid(pending)||this.busy)){
      this.actionError='TV-Zustand oder Programmdaten haben sich geändert. Bitte erneut versuchen.';
      accepted=false;
    }
    this.render();
    if(pending.focus){
      [...this.shadowRoot.querySelectorAll('button')].find(b=>b.dataset[pending.focus.key]===pending.focus.value)?.focus({preventScroll:!inline});
    }
    if(!accepted)return;
    this.approvedConfirmation=pending;
    try {
      if(pending.kind==='refresh')return this.refresh(pending);
      if(pending.kind==='watch')return this.watch(pending.station,pending.event,pending);
      if(pending.kind==='record')return this.record(pending);
    } finally { this.approvedConfirmation=null; }
  }
  async refresh(approval=null) {
    if(this.busy || this.data?.manual_busy || this.data?.refreshing || !this.canControl) return;
    const wake = this.phase === 'off';
    if(wake && !this.hasApproval(approval,'refresh')){
      this.requestConfirmation('refresh','TV einschalten und aktualisieren?', 'Danach kehrt der TV nach Möglichkeit in Standby zurück.');
      return;
    }
    const generation=this.generation, entity=this.entity;
    this.busy=true;this.message=this.actionError='';this.render();
    try {
      const result=await this.call('refresh_epg_cache',{wake_if_off:wake},entity);
      if(generation!==this.generation)return;
      this.data=result;
      this.message='Aktualisierung angefordert.';
    } catch(e) { if(generation===this.generation){this.message='';this.actionError=metzEpgProblem(e);} }
    finally { if(generation===this.generation){this.busy=false;this.render();} }
  }
  async keepTVOn() {
    if(this.keepingTVOn||!this.canKeepOn||this.data?.manual_status==='returning')return;
    const generation=this.generation, entity=this.entity;
    // Do not block this time-sensitive flag on an unrelated in-flight cache read.
    this.dataRevision++;
    this.keepingTVOn=true;this.message=this.actionError='';this.render();
    try {
      const result=await this.call('keep_epg_tv_on',{},entity);
      if(generation!==this.generation)return;
      this.data=result;
      this.message='Der Fernseher bleibt eingeschaltet.';
    } catch(e){if(generation===this.generation){this.message='';this.actionError=metzEpgProblem(e);}}
    finally {if(generation===this.generation){this.keepingTVOn=false;this.render();}}
  }
  async watch(station,event,approval=null) {
    const current=this.resolveSelection(station,event);
    if(!current)return;
    ({station,event}=current);
    if(this.busy || this.isPlaying(station,event) || !this.canControl ||
        Date.parse(event.start)>Date.now() || Date.parse(event.end)<=Date.now()) return;
    const wake=this.phase==='off', entity=this.entity, generation=this.generation;
    if(wake && !this.hasApproval(approval,'watch',station,event)){
      this.selected={station,event};
      this.requestConfirmation('watch','TV einschalten?', 'Sender „'+station.station_name+'“ ansehen.', station,event);
      return;
    }
    this.selected={station,event};
    this.busy=true;
    this.actionError='';
    this.message=wake?'Fernseher wird eingeschaltet, warte auf Senderbestätigung …':'Sender wird gewählt …';
    this.render();
    try {
      const result=await this.call('watch_station',{station_id:station.station_id,wake_if_off:wake},entity);
      if(generation!==this.generation)return;
      this.message='Sender bestätigt: '+(result.station_name || station.station_name);
    } catch(e) { if(generation===this.generation){this.message='';this.actionError=metzEpgProblem(e);} }
    finally { if(generation===this.generation){this.busy=false;this.render();} }
  }
  async record(approval=null) {
    this.reconcileSelection();
    const selected = this.selected;
    if(!selected || this.scheduledTimer(selected.station,selected.event) || this.data?.manual_busy || !this.canControl || Date.parse(selected.event.start) <= Date.now() || this.busy) return;
    const {station,event}=selected, entity=this.entity, generation=this.generation;
    const wake=this.phase==='off';
    if(!this.hasApproval(approval,'record',station,event)){
      this.requestConfirmation('record','Aufnahme programmieren?',
        '„'+event.title+'“ · '+metzEpgDate(event.start)+'–'+metzEpgClock(event.end)+
        (wake?' · TV wird kurz eingeschaltet und danach ggf. in Standby versetzt.':'')+
        (station.stale?' Ältere Programmdaten werden überprüft.':''),station,event);
      return;
    }
    this.busy=true;this.actionError='';this.message='Programmdaten und Timer werden geprüft …';this.render();
    try {
      const result=await this.call('create_timer',{station_id:station.station_id,start:event.start,
        duration_minutes:Math.ceil((Date.parse(event.end)-Date.parse(event.start))/60000),
        wake_if_off:wake, expected_event_id:event.event_id, expected_end:event.end},entity);
      if(generation!==this.generation) return;
      if(!result.timer)throw new Error('Keine Antwort von Home Assistant.');
      if(Array.isArray(result.timers))this.data={...this.data,timers:result.timers};
      else if(result.timer)this.data={...this.data,timers:[...metzEpgArray(this.data?.timers).filter(t=>t&&t.timer_id!==result.timer.timer_id),result.timer]};
      this.message=result.created ? 'Aufnahmetimer bestätigt: '+result.timer.title :
        'Aufnahmetimer war bereits vorhanden: '+result.timer.title;
      if(result.power_result==='standby')this.message+=' · TV wieder im Standby.';
      if(result.power_result==='kept_on')this.message+=' · TV vorsichtshalber angelassen. Bitte Zustand prüfen.';
    } catch(e) { if(generation===this.generation){this.message='';this.actionError=metzEpgProblem(e);} }
    finally { if(generation===this.generation){this.busy=false;this.render();} }
  }
  patchChildren(parent, source) {
    // Keep the live card, grid, sender rows and buttons mounted. Replacing
    // innerHTML tears down the focused tile and the dashboard's scroll anchor.
    const key=node=>{
      if(node.nodeType!==1)return '#'+node.nodeType;
      for(const attr of ['id','data-station-id','data-details-station','data-event','data-watch','data-act','data-station'])
        if(node.hasAttribute(attr))return node.localName+':'+attr+':'+node.getAttribute(attr);
      return node.localName+':'+(node.localName==='dialog'?'':node.getAttribute('class')||'');
    };
    const old=new Map();
    for(const node of parent.childNodes){
      const k=key(node);if(!old.has(k))old.set(k,[]);old.get(k).push(node);
    }
    const next=[...source.childNodes].map(template=>({template,node:old.get(key(template))?.shift()}));
    // Remove obsolete details before placing rows, so closing or moving a
    // detail section doesn't move every surviving row (and its focus).
    for(const nodes of old.values())for(const node of nodes)node.remove();
    let cursor=parent.firstChild;
    for(const {template,node} of next){
      const current=node||template.cloneNode(true);
      if(current!==cursor)parent.insertBefore(current,cursor);
      if(node&&!node.isEqualNode(template)){
        if(node.nodeType!==1){node.nodeValue=template.nodeValue;}
        else{
          const dialog=node.localName==='dialog';
          for(const attr of [...node.attributes]){
            // Native and inline dialog state is managed separately below.
            if((dialog&&['open','class','role'].includes(attr.name))||attr.name==='inert')continue;
            if(!template.hasAttribute(attr.name))node.removeAttribute(attr.name);
          }
          for(const attr of template.attributes)
            if(node.getAttribute(attr.name)!==attr.value)node.setAttribute(attr.name,attr.value);
          this.patchChildren(node,template);
          if(node.localName==='input'){
            if(node.type==='checkbox')node.checked=template.checked;
            else if(this.shadowRoot.activeElement!==node&&node.value!==template.value)node.value=template.value;
          }else if(node.localName==='select'&&node.value!==template.value)node.value=template.value;
        }
      }
      cursor=current.nextSibling;
    }
  }
  dashboardScrollPositions() {
    // HA dashboards can scroll in an ancestor inside a different shadow root,
    // not in the window or the EPG grid itself. Keep every scrollable ancestor.
    const positions=[];
    const visited=new Set();
    let node=this;
    while(node){
      node=node.assignedSlot || node.parentElement || node.getRootNode()?.host;
      if(!node||visited.has(node))break;
      visited.add(node);
      if(node.scrollTop||node.scrollLeft||node.scrollHeight>node.clientHeight||node.scrollWidth>node.clientWidth)
        positions.push([node,node.scrollLeft,node.scrollTop]);
    }
    const page=this.ownerDocument.scrollingElement;
    if(page&&!visited.has(page))positions.push([page,page.scrollLeft,page.scrollTop]);
    return positions;
  }
  restoreDashboardScroll(positions) {
    // Lovelace/Firefox may adjust the outer scroll container after our DOM
    // update, e.g. when a ResizeObserver lays out the dashboard. Preserve
    // the current reading position through those next layout frames, but
    // release it immediately if the user performs any real navigation.
    this._dashboardScrollRestore?.cancel();
    const win=this.ownerDocument.defaultView;
    if(!win||!positions.some(([,left,top])=>left||top))return;
    let active=true,first=0,second=0,last=0;
    const events=['wheel','touchstart','touchmove','pointerdown','keydown'];
    const restore=()=>{
      if(!active||!this.isConnected)return;
      for(const [node,left,top] of positions){
        if(node.isConnected&&(node.scrollLeft!==left||node.scrollTop!==top))
          node.scrollTo({left,top,behavior:'instant'});
      }
    };
    const cancel=()=>{
      if(!active)return;
      active=false;
      win.cancelAnimationFrame(first);win.cancelAnimationFrame(second);win.clearTimeout(last);
      for(const event of events)win.removeEventListener(event,cancel,true);
      if(this._dashboardScrollRestore?.cancel===cancel)this._dashboardScrollRestore=null;
    };
    this._dashboardScrollRestore={restore,cancel};
    for(const event of events)win.addEventListener(event,cancel,{capture:true,passive:true});
    restore();
    first=win.requestAnimationFrame(()=>{
      restore();
      second=win.requestAnimationFrame(restore);
    });
    last=win.setTimeout(()=>{restore();cancel();},180);
  }
  render() {
    const now=Date.now(), earliest=metzEpgStart(now);
    // Keep navigation within the short recent viewing window.
    this.windowStart=Math.max(earliest,this.windowStart);
    const canGoBack=this.windowStart>earliest;
    const data=this.data, end=this.windowStart+METZ_EPG_WINDOW;
    const showNow=now>=this.windowStart&&now<end;
    const nowPosition=(Math.floor(now/60000)*60000-this.windowStart)/METZ_EPG_WINDOW*100;
    const marker=showNow?`<span class="now-line" style="left:${nowPosition}%" aria-hidden="true"></span>`:'';
    const rows=metzEpgRows(data?.stations), catalog=metzEpgStationOrder(data?.catalog);
    const storage=data?.storage_error ? ' · Speicherfehler: Daten ggf. nur vorübergehend verfügbar' : '';
    const manualLabels={checking:'TV-Zustand wird geprüft',waking:'TV wird eingeschaltet',refreshing:'EPG-Daten werden gelesen',standby:'Standby-Rückkehr wird geprüft',returning:'TV kehrt in Standby zurück',
      complete:'Letzte manuelle Aktualisierung beendet',kept_on:'TV nach Aktualisierung bewusst angelassen',error:'Aktualisierung beendet · Hinweis beachten'};
    const progress=data?.refreshing&&data.refresh_total>0?' · '+data.refresh_done+'/'+data.refresh_total+' Sender':'';
    const status=(data?.manual_busy || ['error','kept_on'].includes(data?.manual_status) ? manualLabels[data.manual_status] :
      data?.refreshing?'EPG wird aktualisiert':({on:'TV erreichbar',off:'TV im Standby oder nicht erreichbar',turning_on:'TV wird eingeschaltet',turning_off:'TV schaltet ab'}[this.phase]||'TV-Zustand wird ermittelt'))+progress+storage;
    this.reconcileSelection();
    if(this.confirmation&&!this.confirmationValid(this.confirmation)){
      this.confirmation=null;
      this.actionError='TV-Zustand oder Programmdaten haben sich geändert. Bitte erneut versuchen.';
    }
    const confirmation=this.confirmation;
    const oldDialog=this.shadowRoot.querySelector('dialog');
    const oldFocus=this.shadowRoot.activeElement;
    const oldDialogFocus=oldFocus?.dataset?.act;
    const sel=this.selected;
    const event=sel?.event;
    const actionFeedback=`<output role="status">${metzEpgEsc(this.message)}</output>
      <div class="error action-error" role="alert">${metzEpgEsc(this.actionError)}</div>`;
    const scroll=this.shadowRoot.querySelector('.scroll')?.scrollLeft || 0;
    const stationScroll=this.shadowRoot.querySelector('.stations')?.scrollTop || 0;
    const html=`<style>
      /* Firefox/Chromium must not choose a changing programme or detail as the dashboard scroll anchor. */
      :host{display:block;overflow-anchor:none;color:var(--primary-text-color,#182831);font:500 14px/1.35 system-ui}
      ha-card{display:block;padding:16px;background:var(--card-background-color,#fff);border-radius:16px}
      header{display:flex;gap:8px;align-items:center;justify-content:space-between;flex-wrap:wrap}
      .settings-icon{font-size:1.2em;line-height:1;vertical-align:-.05em}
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
      output:empty,.error:empty{display:none}
      .error{color:var(--error-color,#b92d2d)}
      dialog{color:inherit;background:var(--card-background-color,#fff);border:1px solid var(--divider-color,#8886);border-radius:14px;padding:20px;max-width:min(420px,calc(100vw - 64px));box-shadow:0 12px 40px #0005}
      dialog::backdrop{background:#0007}
      dialog.inline-confirm{position:static;margin:12px auto;width:auto;box-shadow:none}
      dialog h3{margin:0 0 10px}dialog p{overflow-wrap:anywhere}
      dialog .toolbar{justify-content:flex-end;margin-bottom:0}
      .record,.timer-mark{color:var(--error-color,#b92d2d);font-weight:650}
      </style><ha-card>
        <header><h2>${metzEpgEsc(this.cfg.title || 'Metz Programmübersicht')}</h2>
          <button data-act="settings" aria-expanded="${this.settings}" title="${this.settings?'Sender- und Vorschau-Einstellungen schließen':'Sender- und Vorschau-Einstellungen öffnen'}"><span class="settings-icon" aria-hidden="true">⚙︎</span> Sender · ${metzEpgArray(data?.station_ids).length}</button></header>
        <div class="status sub">${metzEpgEsc(status)}
        ${data?.manual_status==='error'?` · <span title="${metzEpgEsc(data.manual_message)}">${metzEpgEsc(metzEpgProblem(data.manual_message))}</span>`:''}
        ${data?.manual_busy&&data?.manual_initial_power==='off'&&data?.manual_status!=='returning'?` <button data-act="keep-on" ${this.keepingTVOn||!this.canKeepOn?'disabled':''}>TV anlassen</button>`:''}</div>
        <div class="error" role="alert">${metzEpgEsc(this.cacheError)}</div>
        ${this.settings?`<div class="settings"><b>Sender auswählen</b> <span class="sub" id="selection-count">${this.draft.length} ausgewählt</span>
          <div class="toolbar"><label>Erste <input id="preset-stations" type="number" min="1" max="${catalog.length}" value="${Math.max(1,this.presetCount??(this.draft.length||Math.min(6,catalog.length)))}" ${!catalog.length?'disabled':''} style="width:5em"> Sender</label>
          <button data-act="select-first" ${!catalog.length?'disabled':''}>Übernehmen</button><button data-act="select-all" ${!catalog.length?'disabled':''}>Alle auswählen</button><button data-act="select-none" ${!catalog.length?'disabled':''}>Auswahl leeren</button></div>
          <div class="stations">${catalog.length?catalog.map(s=>`<label><input type="checkbox" data-station="${s.station_id}" ${this.draft.includes(s.station_id)?'checked':''}>
              ${metzEpgEsc(s.channel_number ? s.channel_number+' · '+s.station_name : s.station_name || s.station_id)}</label>`).join(''):'Senderliste noch nicht verfügbar.'}</div>
          <label>Vorschau <select id="days">${[1,2,3,4,5,6,7].map(d=>`<option value="${d}" ${d===Number(this.days)?'selected':''}>${d} Tage</option>`).join('')}</select></label>
          <button data-act="configure" ${this.busy||data?.manual_busy||!this.draft.length||!this.canCall?'disabled':''}>Auswahl speichern &amp; bei laufendem TV laden</button>
          <small>Viele Sender können die Aktualisierungszeit verlängern.</small></div>`:''}
        <div class="toolbar"><button data-act="prevday" title="Einen Tag zurück" ${canGoBack?'':'disabled'}>« Tag</button><button data-act="prev" title="2½ Stunden zurück (30 Minuten Überlappung)" ${canGoBack?'':'disabled'}>‹</button><button data-act="now">Jetzt</button>
          <button data-act="next" title="2½ Stunden weiter (30 Minuten Überlappung)">›</button><button data-act="nextday" title="Einen Tag weiter">Tag »</button>
          <b>${metzEpgDate(this.windowStart)} – ${metzEpgClock(end)}</b>${showNow?'<small class="now-clock">Jetzt: '+metzEpgClock(now)+'</small>':''}
          <button data-act="refresh" ${this.busy||data?.manual_busy||data?.refreshing||!this.canControl?'disabled':''}>${this.phase==='off'?'TV einschalten und aktualisieren':'Aktualisieren'}</button>
          ${this.phase==='off'?'<small class="standby-hint">(Danach automatisch zurück in Standby)</small>':''}</div>
        ${!event?actionFeedback:''}
        ${rows.length?`<div class="scroll"><div class="grid"><div class="row"><div class="station">Sender</div><div class="axis">${Array.from({length:6},(_,i)=>`<span>${metzEpgClock(this.windowStart+i*1800000)}</span>`).join('')}${marker}</div></div>
        ${rows.map((s,si)=> {
          const events=metzEpgArray(s.events).map((e,i)=>({e,i})).filter(({e})=>metzEpgEvent(e)&&Date.parse(e.start)<end&&Date.parse(e.end)>this.windowStart);
          return `<div class="row" data-station-id="${s.station_id}"><div class="station">${metzEpgEsc(s.channel_number?s.channel_number+' · '+(s.station_name||s.station_id):s.station_name||s.station_id)}
          <small title="${metzEpgEsc(s.sampled_at?'Stand: '+metzEpgDate(s.sampled_at):'Noch keine Messung')}">${s.available_until?'bis '+metzEpgDate(s.available_until):'keine Vorschau'}${s.stale?' · älter':''}</small></div>
          <div class="lane">${events.length?events.map(({e,i})=>{
            const a=Math.max(this.windowStart,Date.parse(e.start)), b=Math.min(end,Date.parse(e.end));
            const past=Date.parse(e.end)<=now, current=Date.parse(e.start)<=now&&!past, playing=this.isPlaying(s,e,now);
            const compact=b-a<=20*60000, narrow=b-a<=10*60000;
            const scheduled=this.scheduledTimer(s,e);
            const label=metzEpgClock(e.start)+'–'+metzEpgClock(e.end)+' · '+(e.title||'–')+(playing?' · Läuft bereits':'')+(scheduled?' · Aufnahme programmiert':'');
            return `<button class="event ${past?'past':''} ${current?'current':''} ${playing?'playing':''} ${compact?'compact':''} ${narrow?'narrow':''}" data-event="${si}:${i}" aria-expanded="${sel?.station.station_id===s.station_id && metzEpgSameEvent(sel.event,e)}" style="left:${(a-this.windowStart)/METZ_EPG_WINDOW*100}%;width:${(b-a)/METZ_EPG_WINDOW*100}%"
             title="${metzEpgEsc(label)}" aria-label="${metzEpgEsc(label)}"><small>${metzEpgClock(e.start)}–${metzEpgClock(e.end)}${playing?' · Läuft bereits':''}</small><strong>${scheduled?'<span class="timer-mark" aria-hidden="true">● </span>':''}${narrow?(scheduled?'':'…'):metzEpgEsc(e.title||'–')}</strong></button>
             ${current&&!playing&&!compact?`<button class="watch" data-watch="${si}:${i}" style="right:${100-(b-this.windowStart)/METZ_EPG_WINDOW*100}%;width:min(28px,${(b-a)/METZ_EPG_WINDOW*100}%)"
             aria-label="${metzEpgEsc((s.station_name||'Sender')+' jetzt ansehen')}" title="Jetzt ansehen"
             ${this.busy||!this.canControl?'disabled':''}>▶</button>`:''}`;
          }).join(''):'<div class="empty">Keine Programmdaten im Zeitfenster</div>'}${marker}</div></div>
          ${event&&sel.station.station_id===s.station_id?`<section class="details" data-details-station="${s.station_id}"><small>${metzEpgEsc(sel.station.station_name)} · ${metzEpgDate(event.start)}–${metzEpgClock(event.end)}</small>
          <h3>${metzEpgEsc(event.title)}</h3><p>${metzEpgEsc(event.short)}</p><p>${metzEpgEsc(event.long)}</p>
          ${Date.parse(event.start)<=now&&Date.parse(event.end)>now?`<button data-act="watch-detail" ${this.busy||this.isPlaying(sel.station,event,now)||!this.canControl?'disabled':''}>${this.isPlaying(sel.station,event,now)?'Läuft bereits':'▶ Jetzt ansehen'}</button>`:''}
          <button class="record" data-act="record" ${this.busy||this.scheduledTimer(sel.station,event)||data?.manual_busy||!this.canControl||Date.parse(event.start)<=now?'disabled':''}>${this.scheduledTimer(sel.station,event)?'● Aufnahme programmiert':'● Aufnehmen'}</button>
          <button data-act="close">Schließen</button>${sel.station.stale?'<p class="sub">Programmdaten sind älter. Vor dem Anlegen werden sie am TV überprüft.</p>':''}${actionFeedback}</section>`:''}`;
        }).join('')}</div></div>`:'<div class="empty">Klicke auf „Aktualisieren“, um die ersten sechs TV-Sender zu laden. Anschließend kannst du die Auswahl über „Sender“ ändern.</div>'}
        ${confirmation?`<dialog aria-labelledby="confirm-title" aria-describedby="confirm-detail">
          <h3 id="confirm-title">${metzEpgEsc(confirmation.title)}</h3><p id="confirm-detail">${metzEpgEsc(confirmation.detail)}</p>
          <div class="toolbar"><button data-act="cancel-confirm" autofocus>Abbrechen</button><button data-act="accept-confirm" ${this.busy?'disabled':''}>Bestätigen</button></div>
        </dialog>`:''}
      </ha-card>`;
    // Cache polls often return the same visible content. Do not detach the
    // focused controls or the browser's scroll anchor for an unchanged view.
    const changed=this._renderedHTML!==html;
    if(changed&&this._dashboardScrollRestore){
      this._dashboardScrollRestore.restore();
      this._dashboardScrollRestore.cancel();
    }
    const dashboardScroll=changed?this.dashboardScrollPositions():[];
    if(changed){
      const template=this.ownerDocument.createElement('template');
      template.innerHTML=html;
      this.patchChildren(this.shadowRoot,template.content);
      this._renderedHTML=html;
    }
    const dialog=this.shadowRoot.querySelector('dialog');
    let openingInlineDialog=false;
    if(!dialog&&oldDialog?.classList.contains('inline-confirm'))
      for(const child of this.shadowRoot.querySelector('ha-card').children)child.removeAttribute('inert');
    if(dialog&&dialog!==oldDialog){
      dialog.addEventListener('cancel',e=>{e.preventDefault();this.finishConfirmation(false);});
      try {
        dialog.showModal();
      } catch {
        // Older embedded WebViews may not support modal dialogs. Present
        // the same explicit choice inline, disabling the surrounding card.
        dialog.classList.add('inline-confirm');
        dialog.setAttribute('open','');
        dialog.setAttribute('role','dialog');
        for(const sibling of dialog.parentElement.children){
          if(sibling!==dialog)sibling.setAttribute('inert','');
        }
        dialog.addEventListener('keydown',e=>{
          if(e.key==='Escape'){e.preventDefault();this.finishConfirmation(false);}
        });
        openingInlineDialog=!oldDialog;
        dialog.querySelector('[data-act="cancel-confirm"]').focus({preventScroll:!openingInlineDialog});
      }
      if(oldDialogFocus==='accept-confirm'&&!this.busy)dialog.querySelector('[data-act="accept-confirm"]').focus({preventScroll:true});
    }
    if(dialog?.classList.contains('inline-confirm'))
      for(const sibling of dialog.parentElement.children)if(sibling!==dialog)sibling.setAttribute('inert','');
    if(changed&&!dialog&&oldFocus?.isConnected&&this.shadowRoot.activeElement!==oldFocus)
      oldFocus.focus({preventScroll:true});
    const scroller=this.shadowRoot.querySelector('.scroll'); if(scroller)scroller.scrollLeft=scroll;
    const stationScroller=this.shadowRoot.querySelector('.stations'); if(stationScroller)stationScroller.scrollTop=stationScroll;
    // Flush layout before restoring scroll offsets. Explicit instant scrolling
    // also cancels scroll anchoring adjustments from replacing the old rows.
    if(changed&&!openingInlineDialog)this.restoreDashboardScroll(dashboardScroll);
    this.shadowRoot.querySelector('ha-card').onclick=e=>{
      const button=e.target.closest('button');
      if(!button||button.disabled||!this.shadowRoot.contains(button))return;
      if(this.confirmation){
        if(button.dataset.act==='cancel-confirm'||button.dataset.act==='accept-confirm')
          this.finishConfirmation(button.dataset.act==='accept-confirm');
        return;
      }
      if(button.dataset.watch){
        const chosen=this.resolveIndex(rows,button.dataset.watch);
        if(chosen)this.watch(chosen.station,chosen.event);
        return;
      }
      if(button.dataset.event){
        const chosen=this.resolveIndex(rows,button.dataset.event);
        if(!chosen)return;
        const same=this.selected?.station.station_id===chosen.station.station_id &&
          metzEpgSameEvent(this.selected.event,chosen.event);
        this.selected=same?null:chosen;
        this.render();return;
      }
      switch(button.dataset.act){
        case 'settings':this.settings=!this.settings;this.presetCount=this.draft.length||null;break;
        case 'select-first':{
          const count=Number(this.shadowRoot.querySelector('#preset-stations').value);
          if(!Number.isInteger(count)||count<1||count>catalog.length){
            this.actionError='Bitte eine Anzahl von 1 bis '+catalog.length+' wählen.';
            break;
          }
          this.presetCount=count;
          this.draft=catalog.slice(0,count).map(s=>s.station_id);
          this.actionError='';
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
      if(!this.shadowRoot.contains(e.target))return;
      if(e.target.id==='days'){this.days=Number(e.target.value);return;}
      if(e.target.id==='preset-stations'){this.presetCount=Number(e.target.value);return;}
      if(e.target.dataset.station!==undefined){
        const uid=Number(e.target.dataset.station);
        if(!metzEpgStationId(uid)||!catalog.some(s=>s.station_id===uid))return;
        this.draft=e.target.checked?[...new Set([...this.draft,uid])]:this.draft.filter(id=>id!==uid);
        this.shadowRoot.querySelector('#selection-count').textContent=this.draft.length+' ausgewählt';
        this.shadowRoot.querySelector('[data-act="configure"]').disabled=this.busy||!!data?.manual_busy||!this.draft.length||!this.canCall;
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
