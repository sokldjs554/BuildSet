// The sheet and board are independently parsed. Cross-probe only a unique
// path + reference pair, then match the pin within that footprint.
const paperStage=$('#schstage')
let sheet,schematicCanvas,sheetSelection=null,sheetFrame=0,panelKey=''
const sheetOptions={notes:true,grid:false,pinText:true}
const symById=ref=>sheet.parts.find(p=>p.ref===ref)
const sheetRef=o=>o?.part||(o?.lib?o:null)
const sheetSource=(n,title='L'+n)=>src('gateAkicad_sch',title,'L'+n)
function sheetGroup(){
 if(sheetSelection)return sheetSelection.group||null
 if(probe?.net)return sheet.groups.find(g=>g.boardNet===probe.net)||null
 if(probe||sel==='U6')return null
 return symById(sel==='R5'?sel:focusNet())?.pins.find(p=>p.pin==='2')?.group
}
function chosenSymbol(){
 if(sheetSelection)return sheetRef(sheetSelection)
 if(probe)return probe.ref?boardPart(probe.ref)?.symbol:null
 return symById(sel)
}
function linkSheet(){
 for(const p of sheet.parts){
  if(!p.ref||!p.uuid||p.power)continue
  const matches=pcbModel.parts.filter(b=>b.ref===p.ref&&b.path==='/'+p.uuid)
  if(matches.length!==1)continue
  const b=matches[0]
  p.board=b;b.symbol=p
  for(const pin of p.pins){
   const pads=b.pads.filter(q=>q.pin===pin.pin)
   if(pads.length===1){pin.pad=pads[0];pads[0].symbolPin=pin}
  }
 }
 for(const g of sheet.groups){
  const names=[...new Set(g.contacts.map(p=>p.pad?.net).filter(Boolean))]
  if(names.length===1)g.boardNet=names[0]
 }
}
function sheetHome(whole=false,fitNet=false){
 if(!sheet)return
 const p=chosenSymbol(),g=sheetGroup()
 const point=sheetSelection?.at||p?.origin
 let [x,y]=point||[0,0],w=49,h=39
 if(whole||(!point&&!fitNet)){
  const [a,b]=sheet.size;x=a/2;y=b/2;w=a+10;h=b+10;whole=true
 }else{
  const corners=[]
  function include(sym){
   const [a,b,c,d]=sym.bounds
   corners.push([a,b],[c,d])
  }
  if(p)include(p)
  if(g)for(const pin of g.contacts)if(fitNet||Math.hypot(pin.at[0]-x,pin.at[1]-y)<23)include(pin.part)
  if(g&&fitNet)for(const wire of g.wires)corners.push(...wire.points)
  if(corners.length){
   const xs=corners.map(q=>q[0]),ys=corners.map(q=>q[1])
   const a=Math.min(...xs),b=Math.min(...ys),u=Math.max(...xs),v=Math.max(...ys)
   x=(a+u)/2;y=(b+v)/2;w=Math.max(w,u-a+18);h=Math.max(h,v-b+19)
  }
 }
 Object.assign(pos.sch,{x,y,w,h,z:1,whole})
 draw('sch')
}
function sheetLabel(o){
 const p=sheetRef(o)
 if(p)return (p.ref||'?')+(o.pin?'.'+o.pin:'')+' · '+(o.name&&o.name!=='~'?o.name:p.value)
 return o?.text||'배선'
}
function linkFromBoard(o){
 if(!sheet)return
 const p=o.ref&&boardPart(o.ref)?.symbol
 const g=o.net&&sheet.groups.find(x=>x.boardNet===o.net)
 sheetSelection=o.symbolPin||p||g?.labels[0]||g?.wires[0]||null
 if(sheetSelection)sheetHome()
 else draw('sch')
}
function selectOnSheet(o,move=false){
 if(!o){clearProbe();return}
 const part=sheetRef(o),g=o.group
 const contacts=g?.contacts.filter(p=>p.pad)||[]
 const nearest=contacts.sort((a,b)=>Math.hypot(a.at[0]-o.at[0],a.at[1]-o.at[1])-Math.hypot(b.at[0]-o.at[0],b.at[1]-o.at[1]))[0]
 const counterpart=o.pad||part?.board||nearest?.pad
 const camera={...pos.sch}
 if(o.lib&&refs.includes(o.ref)){
  pick(o.ref)
  if(!move){Object.assign(pos.sch,camera);draw('sch')}
  return
 }
 if(counterpart){
  inspectCopper(counterpart,true,true)
 }else if(refs.includes(part?.ref))pick(part.ref)
 else {probe=null;draw('pcb')}
 sheetSelection=o
 if(move)sheetHome()
 else {Object.assign(pos.sch,camera);draw('sch')}
 $('#schTip').hidden=true
}
function sheetHit(e){
 const b=paperStage.getBoundingClientRect()
 return schematicCanvas?.locate(e.clientX-b.left,e.clientY-b.top)
}
function sheetPointer(e){
 if(!schematicCanvas)return
 const b=paperStage.getBoundingClientRect(),x=e.clientX-b.left,y=e.clientY-b.top
 const p=pos.sch,tip=$('#schTip'),item=sheetHit(e)
 $('#sch .paneFoot code').textContent=(p.x+(x-b.width/2)/p.scale).toFixed(2)+' / '+(p.y+(y-b.height/2)/p.scale).toFixed(2)+' mm'
 tip.hidden=!item||!!e.target.closest('button,.zoomTools')
 if(tip.hidden)return
 tip.textContent=[sheetLabel(item),item.group?.name,'L'+item.line].filter(Boolean).join('  ·  ')
 tip.style.left=Math.max(3,Math.min(x+12,b.width-tip.offsetWidth-6))+'px'
 tip.style.top=(y+40<b.height?y+14:y-tip.offsetHeight-12)+'px'
}
function sheetPanel(target,g,p,compact){
 const item=sheetSelection||p
 const pins=g?g.contacts:p?.pins||[]
 const title=g?.name||(g?'이름 없는 연결망':p?.value||'연결 보류')
 const fields=p?'<b>'+safe(p.ref||'?')+'</b> · '+safe(p.value)+'<br>'+safe(p.lib)+' · Unit '+p.unit+'<br>'+
  (p.raw!==p.ref?'기본 표기 '+safe(p.raw)+' → '+safe(p.ref||'미확정')+'<br>':'')+
  sheetSource(p.line,'심볼 L'+p.line)+'　'+sheetSource(p.definition,'정의 L'+p.definition):''
 target.innerHTML=`<div class="probeSide">
   <div class=spread><label>SCHEMATIC　/　${p?safe(p.ref||'?'):'NET'}</label><button class=flat data-find>검색</button></div>
   <h3>${safe(title)}</h3><p>${fields}</p>
   ${item&&item!==p?'<p>'+safe(sheetLabel(item))+'　'+sheetSource(item.line)+(item.definition?'　'+sheetSource(item.definition,'핀 정의'):'')+'</p>':''}
   ${p&&!refs.includes(p.ref)?'<p class=probeScope>도면 검사 · 전기 판정은 '+sel+' 기준</p>':''}
   <div class="spread"><label>핀 ${pins.length} · 배선 ${g?.wires.length||0}</label>${g?'<button class=flat data-fit>경로 맞춤</button>':''}</div>
   <div class=pinRows>${pins.map((pin,i)=>'<button data-contact="'+i+'"><b>'+safe(pin.ref||'?')+'.'+safe(pin.pin)+'</b><small>'+safe(g?(pin.name==='~'?pin.part.value:pin.name):pin.group.name||'–')+'</small></button>').join('')}</div>
   ${g?'<p>'+g.labels.map(o=>sheetSource(o.line,'라벨 L'+o.line)).join('　')+'</p>':''}
   <p class=tiny>현재 프로젝트의 단일 시트 기준 · 도체 연결을 따라 강조합니다. 부품 내부는 통과하지 않습니다.</p></div>`
 const run=fn=>{if(!compact)closeBox();fn()}
 target.querySelector('[data-find]').onclick=()=>run(()=>searchSheet())
 const fit=target.querySelector('[data-fit]')
 if(fit)fit.onclick=()=>run(()=>sheetHome(false,true))
 for(const b of target.querySelectorAll('[data-contact]'))b.onclick=()=>run(()=>selectOnSheet(pins[+b.dataset.contact],true))
}
function drawSheet(){
 if(!schematicCanvas)return
 const p=pos.sch,g=sheetGroup(),part=chosenSymbol()
 const sig=[part?.line,sheetSelection?.line,g?.id,sel,focus].join('/')
 if(sig!==panelKey){
  panelKey=sig
  sheetPanel($('#sheetDock'),g,part,true)
 }
 $('#sheetBadge').textContent=g?.name||(g?'연결망':part?.ref||'회로도')
 $('#sheetInfo').textContent=p.whole?'전체 보기':part?.ref||'경로 맞춤'
 $('#schstage .level').textContent=p.scale.toFixed(1)+' px/mm'
 $('#sch .paneFoot code').textContent=p.x.toFixed(2)+' / '+p.y.toFixed(2)+' mm'
 if(!sheetFrame)sheetFrame=requestAnimationFrame(()=>{
  sheetFrame=0
  schematicCanvas.paint(pos.sch,chosenSymbol(),highlight?sheetGroup():null,{...sheetOptions,off:res.filter(isOff)})
 })
}
function searchSheet(q=''){
 showBox('회로도 검색　/　'+sheet.project,'<input type=search id=schFind placeholder="부품 · 품번 · 핀 · 신호" aria-label="회로도 검색"><p class=tiny>심볼 '+sheet.parts.length+'개 · 배선 '+sheet.wires.length+'개 · 접합점 '+sheet.junctions.length+'개</p><div id=schMatches></div>')
 const list=$('#schMatches'),input=$('#schFind')
 const entries=[...sheet.parts.map(p=>[p.ref||'?',p.value+' · '+p.lib+' / '+p.unit,p]),
  ...sheet.groups.filter(g=>g.name).map(g=>[g.name,'연결 핀 '+g.contacts.length,g.labels[0]||g.contacts[0]||g.pins[0]]),
  ...sheet.pins.filter(p=>!p.part.power).map(p=>[p.ref+'.'+p.pin,(p.name==='~'?'':p.name)+' '+p.group.name,p])]
 input.oninput=()=>{
  const text=input.value.trim().toUpperCase()
  const rank=k=>k[0].toUpperCase()===text?0:k[0].toUpperCase().includes(text)?1:2
  const found=entries.filter(a=>(a[0]+' '+a[1]).toUpperCase().includes(text)).sort((a,b)=>rank(a)-rank(b))
  list.replaceChildren()
  if(!found.length)list.textContent='일치하는 항목이 없습니다.'
  for(const [title,detail,obj] of found.slice(0,80)){
   const b=document.createElement('button')
   b.innerHTML='<b>'+safe(title)+'</b><small>'+safe(detail)+'</small>'
   b.onclick=()=>{closeBox();selectOnSheet(obj,true)}
   list.append(b)
  }
 }
 input.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();list.firstElementChild?.click()}}
 input.value=q;input.oninput();input.focus()
}
async function mountSheet(){
 const [{schematic},{sheetPlot}]=await Promise.all([import('./schematic.mjs'),import('./schematic-plot.mjs')])
 const bytes=await unpack(fixture.sch.gzip)
 delete fixture.sch.gzip
 if(crypto.subtle){
  const hash=new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))
  if(Array.from(hash,v=>v.toString(16).padStart(2,'0')).join('')!==fixture.sch.sha256)throw Error('회로도 해시 불일치')
 }
 sheet=schematic(new TextDecoder().decode(bytes),fixture.sch.project)
 const canvas=document.createElement('canvas')
 canvas.id='sheetCanvas';canvas.setAttribute('aria-label','KiCad 원본 회로도')
 paperStage.prepend(canvas)
 schematicCanvas=await sheetPlot(canvas,sheet)
 paperStage.insertAdjacentHTML('afterend','<div id=sheetDock></div>')
 paperStage.insertAdjacentHTML('beforeend','<span hidden id=schTip></span>')
 paperStage.onpointerleave=()=>{$('#schTip').hidden=true}
 put('#schstage .hud','<button id=sheetBadge class=selected title="회로도 원문 및 연결 핀"></button><button id=sheetInfo title="선택 위치 복귀"></button>')
 $('#sheetBadge').onclick=()=>{showBox('회로도 연결 검사','');sheetPanel($('#modalBody'),sheetGroup(),chosenSymbol(),false)}
 $('#sheetInfo').onclick=()=>sheetHome()
 $('#sch .paneTop small').before(Object.assign(document.createElement('button'),{title:'회로도 부품·신호 검색',innerHTML:ic('search'),onclick:()=>searchSheet()}))
 put('#sch .paneFoot','<code></code><div class="row pcbOptions"></div>')
 for(const [id,name] of Object.entries({grid:'격자',notes:'주석',pinText:'핀',highlight:'신호 표시'})){
  const b=document.createElement('button')
  b.textContent=name;b.dataset.schOption=id
  const update=()=>b.setAttribute('aria-pressed',id==='highlight'?highlight:sheetOptions[id])
  b.onclick=()=>{if(id==='highlight')highlight=!highlight;else sheetOptions[id]=!sheetOptions[id];update();redraw()}
  update();$('#sch .pcbOptions').append(b)
 }
}
function openSheetLink(){
 if(!/^#sch(?:\/|$)/.test(location.hash)||!loaded)return
 const [,id,mode]=location.hash.split('/')
 if(page!=='main')go('main')
 if(focus!=='sch')maximize('sch')
 const pin=sheet.pins.find(p=>p.ref+'.'+p.pin===id)
 if(pin){selectOnSheet(pin,true);if(mode==='net')sheetHome(false,true)}
 else if(id&&symById(id))selectOnSheet(symById(id),true)
 else sheetHome(true)
}
window.addEventListener('hashchange',openSheetLink)
