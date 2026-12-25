if(location.hash === "#test"){
 (async()=>{
 const page=window, root=page.document.querySelector('metz-remote-card').shadowRoot;
 const result=document.querySelector('p');
 const check=(ok,msg)=>{if(!ok){result.textContent=msg;throw Error(msg)}};
 const find=id=>root.querySelector('[data-key="'+id+'"]');
 for(const [id,label,tip] of [
   ['text','Text','Videotext'],['pip','PiP','Bild in Bild'],['portal','Portal','Internetdienste'],
   ['epg','EPG','Programmübersicht'],['av','AV','externe Anschlüsse'],
   ...[1,2,3].map(n=>['f'+n,'F'+n,'Funktionstaste '+n]),
   ['back','','zurück'],['mute','','Mute/Stumm']
 ]){
   const b=find(id);
   check(b.textContent===label && b.title===tip && b.getAttribute('aria-label')===tip,'Tooltip '+id);
 }
 check(find('back').querySelector('ha-icon').getAttribute('icon')==='mdi:arrow-u-left-top','Zurück-Symbol');
 check(find('mute').querySelector('ha-icon').getAttribute('icon')==='mdi:volume-off','Mute-Symbol');
 const original=root.host.config, heading=()=>root.querySelector('header b').textContent;
 check(heading()==='Metz Classic','Standardname');
 root.host.setConfig({...original,name:' Metz Topas '});
 check(heading()==='Metz Topas','Eigener Name');
 root.host.setConfig({...original,name:'  '});
 check(heading()==='Metz Classic','Leerer Name');
 root.host.setConfig(original);
 check(root.querySelector('#station').textContent.startsWith('1 ·'),'Sender');
 const powerColor=()=>getComputedStyle(find('power')).color;
 check(!root.querySelector('header span') && powerColor()==='rgb(21, 148, 81)','Grün');
 const unlock=root.querySelector('.unlock input');
 check(!unlock.disabled && !unlock.checked && find('ok').disabled,'Tastensperre');
 unlock.click();
 await Promise.resolve();
 check(unlock.checked && !find('ok').disabled && calls.at(-1).domain==='remote','Freigabe');
 const buttons=root.querySelectorAll('button:not([data-key=power])');
 const panel=root.querySelector('details'), picker=root.querySelector('select');
 check(!panel.open && picker.options.length===7,'Start');
 panel.querySelector('summary').click();
 for(const b of buttons){
   b.click();
   const c=page.calls.at(-1);
   check(c.domain==='remote' && c.action==='send_command' && c.data.entity_id==='remote.demo' && c.data.command[0]===b.dataset.key,b.dataset.key);
 }
 check(root.querySelector('main').scrollWidth<=root.querySelector('main').clientWidth,'Breite');
 check(panel.open,'Offen nach Update');
 panel.querySelector('summary').click();
 check(!panel.open,'Zuklappen');
 picker.selectedIndex=1;
 picker.dispatchEvent(new Event('change'));
 check(page.calls.at(-1).data.source==='HDMI 1 (Chromeplayer)','Quellenwahl');
 check(root.querySelector('h2').textContent.includes('HDMI')&&!root.querySelector('#next').textContent,'HDMI');
 find('power').click();
 check(powerColor()==='rgb(220, 53, 69)','Rot');
 check(page.calls.at(-1).action==='turn_off' && find('ok').disabled,'Standby');
 find('power').click();
 check(page.calls.at(-1).action==='turn_on' && find('ok').disabled && !unlock.checked,'Ein mit Tastensperre');
 unlock.click();
 await Promise.resolve();
 card.hass={states:{}};
 check(powerColor()==='rgb(131, 139, 147)' && find('power').disabled,'Grau');
 refresh();
 check(powerColor()==='rgb(21, 148, 81)','Wieder ein');
 const Card=customElements.get('metz-remote-card');
 const editor=Card.getConfigElement();
 const ha={...card.ha,entities:{}};
 for(const id of ['media_player.demo','remote.demo']) ha.entities[id]={entity_id:id,platform:'metz',device_id:'A'};
 check(Card.getStubConfig(ha).entity==='media_player.demo','Einzelgerät');
 ha.entities.b={entity_id:'media_player.b',platform:'metz',device_id:'B'};
 check(!Card.getStubConfig(ha).entity,'Mehrere Geräte');
 editor.hass=ha;
 editor.setConfig({type:'custom:metz-remote-card'});
 editor.addEventListener('config-changed',e=>card.setConfig(e.detail.config));
 card.hass=ha;
 editor.tv.value='media_player.b';
 editor.tv.onchange();
 check(find('ok').disabled && editor.shadowRoot.querySelector('p').textContent.includes('aktivieren'),'Fehlende Remote');
 editor.tv.value='media_player.demo';
 editor.tv.onchange();
 editor.nameInput.value='Wohnzimmer';
 editor.nameInput.oninput();
 check(heading()==='Wohnzimmer' && card.remoteId==='remote.demo' && !find('ok').disabled,'Editor');
 card.setConfig(Card.getStubConfig({...ha,entities:{a:ha.entities['media_player.demo'],r:ha.entities['remote.demo']}}));
 check(card.remoteId==='remote.demo','Automatische Zuordnung');
 result.textContent='OK · Editor, '+buttons.length+' Tasten, HDMI und Standby';
 })();
};
