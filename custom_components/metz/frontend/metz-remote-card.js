// HA-Metz • local dashboard card, no external dependencies
const keys = {
  power:'Ein / Aus', av:'AV', home:'Home', menu:'Menü', epg:'EPG',
  back:'Zurück', exit:'Exit', up:'Nach oben', down:'Nach unten',
  left:'Nach links', right:'Nach rechts', ok:'OK', mute:'Stumm',
  vol_up:'Lauter', vol_down:'Leiser', ch_up:'Nächster Sender', ch_down:'Vorheriger Sender',
  red:'Rot', green:'Grün', yellow:'Gelb', blue:'Blau', rewind:'Rückwärts',
  play:'Wiedergabe', pause:'Pause', stop:'Stopp', forward:'Vorwärts', record:'Aufnahme',
  text:'Text', pip:'PiP', portal:'Portal', help:'Hilfe', f1:'F1', f2:'F2', f3:'F3'
};
const icons = {power:'⏻',up:'▲',down:'▼',left:'◀',right:'▶',vol_up:'+',vol_down:'−',
  ch_up:'+',ch_down:'−',rewind:'◀◀',forward:'▶▶',play:'▶',pause:'Ⅱ',stop:'■',record:'●'};
const tooltips = {
  text:'Videotext', pip:'Bild in Bild', portal:'Internetdienste', epg:'Programmübersicht',
  av:'externe Anschlüsse', back:'zurück', mute:'Mute/Stumm',
  f1:'Funktionstaste 1', f2:'Funktionstaste 2', f3:'Funktionstaste 3'
};
// The standalone preview has no Home Assistant icon component.
function symbol(icon, path) {
  return `<ha-icon aria-hidden="true" icon="mdi:${icon}"></ha-icon><svg aria-hidden="true" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="${path}"/></svg>`;
}
icons.back = symbol('arrow-u-left-top', 'M9 3 4 8l5 5M4 8h11a6 6 0 0 1 0 12h-4');
icons.mute = symbol('volume-off', 'M3 3l18 18M6 9H3v6h4l5 4v-7M9 7l3-2v5M16 5q6 4 3 11');
function key(id) {
  const name = keys[id] || id;
  const tooltip = tooltips[id] || name;
  return `<button data-key="${id}" title="${tooltip}" aria-label="${tooltip}">${icons[id] || name}</button>`;
}
const row = ids => '<div class="row">'+ids.split(' ').map(key).join('')+'</div>';
const layout = `<style>
:host{display:block;color:var(--primary-text-color,#182831);font:500 14px/1.35 system-ui}
ha-card{display:block;background:var(--card-background-color,#fff);border-radius:22px;overflow:hidden}
main{max-width:430px;margin:auto;padding:14px;box-sizing:border-box;container-type:inline-size}
header{display:flex;align-items:center;gap:12px;padding:2px 3px 12px}
header b{font-size:17px;flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
section{padding:16px;border-radius:16px;background:linear-gradient(115deg,#113047,#0b515e);color:white;overflow-wrap:anywhere}
#station{color:#7fe8df;font-weight:650}h2{font-size:21px;line-height:1.2;margin:6px 0}
#next{color:#d2e6ee;font-size:13px}
.row,.deck,.pad,.rocker{display:grid;gap:7px;align-items:center}
.row{grid-auto-flow:column;grid-auto-columns:1fr;margin-top:8px}
button{color:inherit;background:color-mix(in srgb,currentColor 7%,transparent);border:none;border-radius:12px;min-width:0;height:44px;font:600 14px system-ui;cursor:pointer;touch-action:manipulation;padding:0}
button ha-icon:not(:defined),button ha-icon:defined + svg{display:none}
button svg,button ha-icon{vertical-align:middle;pointer-events:none}
button:hover{background:color-mix(in srgb,currentColor 14%,transparent)}
button:active{transform:scale(.94)}button:focus-visible,summary:focus-visible{outline:3px solid #1cb2ba}
button:disabled{opacity:.42;cursor:default}
[data-key=power]{width:46px;color:#838b93;font-size:23px}
[data-key=power][data-state=on]{color:#159451}
[data-key=power][data-state=off]{color:#dc3545}
button[data-key=power]:disabled{opacity:1}
.deck{grid-template-columns:19% 1fr 19%;margin:16px 0}
.rocker{text-align:center;font-size:12px;font-weight:bold}
.rocker button{font-size:23px;height:53px}
.pad{grid-template-columns:repeat(3,1fr);gap:3px;background:#172f42;color:#fff;border-radius:42px;padding:5px}
.pad button{border-radius:50%;background:transparent;height:48px}
.pad button ha-icon:not(:defined),button ha-icon:defined + svg{display:none}
button svg,button ha-icon{vertical-align:middle;pointer-events:none}
button:hover{background:#ffffff24}.pad [data-key=ok]{background:#71e1d3;color:#0c3341}
.pad [data-key=up]{grid-column:2}.pad [data-key=left]{grid-column:1}.pad [data-key=down]{grid-column:2}
.colors button:before{content:'';display:block;width:52%;height:7px;background:var(--ink);border-radius:6px;margin:auto}
[data-key=red]{--ink:#ee5454}[data-key=green]{--ink:#26b77c}[data-key=yellow]{--ink:#edb720}[data-key=blue]{--ink:#408cf4}
[data-key=record]{color:#e4494d;font-size:21px}section label{display:flex;align-items:center;gap:12px;border-top:1px solid #ffffff36;margin-top:12px;padding-top:10px;font-size:13px;color:#d2e6ee}
select{min-width:0;flex:1;background:#ffffff19;color:white;border:1px solid #ffffff38;border-radius:9px;font:600 14px system-ui;height:38px;padding:0 6px;cursor:pointer}
option{background:#12384b;color:white}
details{margin-top:8px;border-radius:12px;background:color-mix(in srgb,currentColor 4%,transparent)}
details[open]{padding:0 8px 8px}
summary span{font:bold 12px system-ui;letter-spacing:1px;background:#147583;color:white;border-radius:5px;padding:3px 6px;margin-right:5px}
summary::after{content:'⌄';margin-left:auto;font-size:20px;line-height:1;transform:translateY(-3px)}
details[open] summary::after{transform:rotate(180deg)}
summary{display:flex;align-items:center;list-style:none;padding:12px;font-weight:600;cursor:pointer}output{display:block;font-size:12px;overflow-wrap:anywhere}
@container(max-width:290px){button{font-size:12px}.row{gap:4px}.deck{gap:4px}}
.unlock{display:flex;align-items:center;justify-content:space-between;cursor:pointer;padding:6px 0;margin-top:12px;border-top:1px solid var(--divider-color,#8886);font-size:13px;color:var(--primary-text-color,#182831)}
.unlock input{appearance:none;width:42px;height:24px;border-radius:12px;background:var(--secondary-text-color,#777);cursor:pointer}
.unlock input:before{content:"";display:block;width:18px;height:18px;margin:3px;border-radius:50%;background:white}
.unlock input:checked{background:var(--primary-color,#007fad)}
.unlock input:checked:before{transform:translateX(18px)}
.unlock input:disabled{opacity:.42;cursor:default}
</style>
<ha-card><main><header><b></b>${key('power')}</header>
<section><div id="station"></div><h2></h2><div id="next"></div><label>Quelle<select aria-label="Eingangsquelle"></select></label></section>
<label class="unlock">Tasten freigeben<input type="checkbox" role="switch" disabled></label>
<details><summary><span>123</span> Ziffern &amp; Funktionen</summary>
${row('1 2 3')+row('4 5 6')+row('7 8 9')+row('text 0 pip')+row('f1 f2 f3')+row('portal help')}</details>
${row('av home menu epg')}
<div class="deck"><div class="rocker">${key('vol_up')}VOL${key('vol_down')}</div>
<div class="pad">${['up','left','ok','right','down'].map(key).join('')}</div>
<div class="rocker">${key('ch_up')}PROG${key('ch_down')}</div></div>
${row('back mute exit')}<div class="colors">${row('red green yellow blue')}</div>
${row('rewind play pause stop forward record')}

<output role="status"></output></main></ha-card>`;

// Match only entities registered by Metz on the same HA device.
function televisions(hass) {
  const entries = Object.values(hass?.entities || {}).filter(e => e?.platform === 'metz' && e.device_id && typeof e.entity_id === 'string');
  return entries.filter(e => e.entity_id.startsWith('media_player.')).map(e => ({
    entity:e.entity_id,
    name:hass?.states?.[e.entity_id]?.attributes?.friendly_name || e.entity_id,
    remote:entries.find(r => r.device_id === e.device_id && r.entity_id.startsWith('remote.'))?.entity_id
  }));
}

class MetzRemoteEditor extends HTMLElement {
  constructor() {
    super();
    const root = this.attachShadow({mode:'open'});
    root.innerHTML = `<style>
      label{display:block;margin:14px 0}
      select,input{display:block;box-sizing:border-box;width:100%;margin-top:6px;padding:12px;
        border:1px solid var(--divider-color,#aaa);border-radius:8px;font:inherit;
        color:var(--primary-text-color);background:var(--card-background-color)}
      p{color:var(--secondary-text-color)}
    </style>
    <label>Fernseher<select></select></label>
    <p role="status"></p>
    <label>Beschriftung (optional)<input placeholder="Metz Classic"></label>`;
    this.tv = root.querySelector('select');
    this.nameInput = root.querySelector('input');
    this.tv.onchange = () => {
      const match = televisions(this.ha).find(t => t.entity === this.tv.value);
      this.update({entity:this.tv.value,remote:match?.remote});
    };
    this.nameInput.oninput = () => this.update({name:this.nameInput.value});
  }
  update(fields) {
    const config = {...this.config,...fields};
    for (const key of ['name','entity','remote']) if (!config[key]) delete config[key];
    this.setConfig(config);
    this.dispatchEvent(new CustomEvent('config-changed',{detail:{config},bubbles:true,composed:true}));
  }
  setConfig(config) {
    this.config = config;
    if (this.nameInput.value !== (config.name || '')) this.nameInput.value = config.name || '';
    this.render();
  }
  set hass(value) { this.ha = value; this.render(); }
  render() {
    if (!this.config || !this.ha) return;
    const list = televisions(this.ha);
    const signature = JSON.stringify(list);
    if (signature !== this.signature) {
      this.signature = signature;
      this.tv.replaceChildren(new Option('Fernseher auswählen',''));
      for (const t of list) this.tv.add(new Option(t.name+' · '+t.entity,t.entity));
    }
    const selected = list.find(t => t.entity === this.config.entity);
    this.tv.value = selected?.entity || '';
    this.shadowRoot.querySelector('p').textContent = !list.length ? 'Kein Metz-Fernseher gefunden.'
      : selected && !this.ha?.states?.[selected.remote] ? 'Unter Geräte & Dienste die Entität „Fernsteuerung“ am Metz-Gerät aktivieren.' : '';
  }
}


class MetzRemoteCard extends HTMLElement {
  static getConfigElement() { return document.createElement('metz-remote-editor'); }
  static getStubConfig(hass) {
    const list = televisions(hass);
    return list.length === 1 ? {entity:list[0].entity} : {};
  }
  get remoteId() {
    return this.config?.remote || televisions(this.ha).find(t => t.entity === this.config?.entity)?.remote;
  }
  get player() { return this.ha?.states?.[this.config?.entity]; }
  get remote() { return this.ha?.states?.[this.remoteId]; }
  get powerState() {
    const player=this.player, phase=player?.attributes?.power_phase;
    if (['on','playing'].includes(player?.state) && (phase==null||phase==='on')) return 'on';
    if (player?.state==='off' && (phase==null||phase==='off')) return 'off';
    return 'unknown';
  }
  get remoteReady() {
    return this.powerState==='on' && ['on','off'].includes(this.remote?.state);
  }
  get canPower() {
    return this.powerState==='on' ||
      (this.powerState==='off' && !!(this.player?.attributes?.supported_features & 128));
  }
  get sources() {
    const list=this.player?.attributes?.source_list;
    return this.powerState==='on' && Array.isArray(list) ? list.filter(s=>typeof s==='string' && s.length) : [];
  }
  constructor() {
    super();
    this.attachShadow({mode:'open'}).innerHTML = layout;
    this.unlock = this.shadowRoot.querySelector('.unlock input');
    this.unlock.onchange = async () => {
      if (!this.remoteReady || this.unlocking || typeof this.ha?.callService !== 'function') { this.render(); return; }
      const remoteId=this.remoteId;
      const service = this.unlock.checked ? 'turn_on' : 'turn_off';
      this.error = '';
      this.unlocking = true;
      this.render();
      try {
        await this.ha.callService('remote', service, {entity_id: remoteId});
      } catch (e) {
        this.error = e?.message || 'Tastensperre konnte nicht geändert werden.';
      } finally {
        this.unlocking = false;
        this.render();
      }
    };
    this.sourcePicker = this.shadowRoot.querySelector('select');
    this.sourcePicker.onchange = () => this.chooseSource(this.sourcePicker.value);
    this.shadowRoot.addEventListener('click', event => {
      const button = event.target.closest('button');
      if (button && !button.disabled) this.send(button.dataset.key);
    });
    this.render();
  }
  setConfig(config) {
    if ((config?.entity && (typeof config.entity !== 'string' || !config.entity.startsWith('media_player.'))) || (config?.remote && (typeof config.remote !== 'string' || !config.remote.startsWith('remote.'))))
      throw Error('Bitte entity (Media Player) und remote (Fernsteuerung) angeben.');
    this.config = config;
    this.render();
  }
  set hass(value) { this.ha = value; this.render(); }
  getCardSize() { return 11; }
  render() {
    const player = this.player, remote = this.remote, canCall = typeof this.ha?.callService === 'function';
    const a = player?.attributes || {};
    const on = this.powerState==='on', off = this.powerState==='off';
    const ready = this.remoteReady && canCall;
    this.unlock.disabled = !ready || !!this.unlocking;
    this.unlock.checked = ready && remote.state === 'on';
    const show = (selector, value) => {
      const el = this.shadowRoot.querySelector(selector);
      if (el.textContent !== value) el.textContent = value;
    };
    show('header b', (typeof this.config?.name === 'string' && this.config.name.trim()) || 'Metz Classic');
    const power = this.shadowRoot.querySelector('[data-key=power]');
    power.dataset.state = on ? 'on' : off ? 'off' : 'unknown';
    power.title = on ? 'TV eingeschaltet – Ausschalten' : off ? 'TV im Standby – Einschalten' : 'TV-Status unbekannt';
    power.setAttribute('aria-label', power.title);
    const picker = this.sourcePicker;
    const sources = this.sources;
    const current = on ? a.source : null;
    const signature = JSON.stringify([sources, current, off]);
    if (signature !== this.sourceSignature) {
      this.sourceSignature = signature;
      picker.replaceChildren();
      if (!sources.includes(current)) {
        const placeholder = new Option(current || (sources.length ? 'Quelle wählen' : '–'), '');
        placeholder.disabled = true;
        picker.add(placeholder);
      }
      for (const name of sources) picker.add(new Option(name, name));
    }
    const selected = current || '';
    if (!this.selecting && picker.value !== selected) picker.value = selected;
    picker.disabled = !canCall || !sources.length || !!this.selecting;
    show('#station', on ? a.media_channel || (current === 'Metz-TV' ? 'Metz-TV' : 'Externer Eingang') : 'Metz Classic');
    show('h2', on ? a.media_title || (current === 'Metz-TV' ? 'TV-Programm' : current || 'Quelle wählen')
      : off ? 'Standby' : player ? 'Status unbekannt' : 'Media Player fehlt');
    show('#next', on && a.next_title ? 'Danach · '+a.next_title : '');
    show('output', this.error || (!this.config?.entity ? 'Bitte im Editor einen Fernseher auswählen.' : !remote ? 'Fernsteuerung aktivieren und Entitäts-ID prüfen.'
      : on && !ready ? 'Fernsteuerung nicht verfügbar.' : ''));
    for (const b of this.shadowRoot.querySelectorAll('button')) {
      b.disabled = b.dataset.key === 'power'
        ? !canCall || !this.canPower : this.unlock.disabled || !this.unlock.checked;
    }
  }
  async chooseSource(source) {
    if (!this.sources.includes(source) || this.selecting || typeof this.ha?.callService !== 'function') return;
    this.error = '';
    this.selecting = true;
    this.render();
    try {
      await this.ha.callService('media_player', 'select_source', {entity_id:this.config.entity, source});
    } catch (e) {
      this.error = e?.message || 'Quellenwechsel fehlgeschlagen';
    } finally {
      this.selecting = false;
      this.render();
    }
  }
  async send(id) {
    if (typeof id!=='string' || typeof this.ha?.callService !== 'function') return;
    if (id==='power') { if(!this.canPower)return; }
    else if ((!Object.hasOwn(keys,id) && !/^[0-9]$/.test(id)) ||
        !this.remoteReady || this.remote?.state!=='on' || this.unlocking) return;
    this.error = '';
    try {
      if (id === 'power') {
        const entity_id = this.config.entity;
        const off = this.powerState === 'off';
        await this.ha.callService('media_player', off ? 'turn_on' : 'turn_off', {entity_id});
      } else {
        await this.ha.callService('remote','send_command',{entity_id:this.remoteId,command:[id]});
      }
    } catch (e) {
      this.error = e?.message || 'Befehl fehlgeschlagen';
    }
    this.render();
  }
}
if (!customElements.get('metz-remote-card')) customElements.define('metz-remote-card', MetzRemoteCard);

if (!customElements.get('metz-remote-editor')) customElements.define('metz-remote-editor', MetzRemoteEditor);
window.customCards = window.customCards || [];
if (!window.customCards.some(card => card.type === 'metz-remote-card')) {
  window.customCards.push({type:'metz-remote-card',name:'Metz Fernbedienung',
    description:'Fernbedienung für Metz Classic mit Senderanzeige und Quellenwahl.'});
}
