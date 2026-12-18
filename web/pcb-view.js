// Board inspection has a wider scope than the six parts with verification rules.
let pcbModel,plot,probe=null,hover=null,frame=0
const visibility={fill:true,refs:true,pins:true,grid:true}
const surface=$('#pcbstage')
const boardPart=ref=>pcbModel.parts.find(p=>p.ref===ref)
const namesOf={pad:'패드',via:'비아',segment:'배선',arc:'원호',zone:'구리 영역',footprint:'부품',module:'부품'}
const mm=n=>Number(n.toFixed(4))+' mm'
function boardNet(){
 if(probe)return probe.net||''
 if(!highlight||sel==='U6')return ''
 const ref=sel==='R5'?sel:focusNet()
 return boardPart(ref)?.pads.find(p=>p.pin==='2')?.net||''
}
function pcbHome(whole=false){
 if(!plot)return
 const part=boardPart(probe?.ref||sel)
 const b=whole?pcbModel.box:part
 const w=b.right-b.left,h=b.bottom-b.top
 const size=whole?[w+9,h+11]:[Math.max(17,w+6),Math.max(21,h+6)]
 Object.assign(pos.pcb,{x:(b.left+b.right)/2,y:(b.top+b.bottom)/2,w:size[0],h:size[1],whole,z:1})
 draw('pcb')
}
function describe(o){
 if(!o)return ''
 if(o.kind==='pad')return o.ref+'.'+(o.pin||'–')+' · '+mm(o.w)+' × '+mm(o.h)
 if(o.kind==='via')return '비아 Ø'+mm(o.size)+' · 홀 '+mm(o.drill)
 if(o.w)return namesOf[o.kind]+' '+mm(o.w)
 return o.ref?o.ref+' · '+o.value:namesOf[o.kind]
}
function paintBoard(){
 if(!plot)return
 const p=pos.pcb,net=boardNet(),ref=probe?probe.ref:sel
 const active=pcbModel.parts.find(o=>o.ref===ref)
 const overlay=surface.querySelector('.cad')
 overlay.setAttribute('viewBox',[p.x-surface.clientWidth/(2*p.scale),p.y-surface.clientHeight/(2*p.scale),surface.clientWidth/p.scale,surface.clientHeight/p.scale].join(' '))
 const key=silk&&['F.Cu','B.Cu'].includes(layer)?layer[0]+'_Silkscreen':''
 if(overlay.dataset.key!==key){
  overlay.dataset.key=key
  overlay.innerHTML=key?'<image href="'+images[key]+'" width="297.0022" height="210.0072" opacity=".82"/>':''
 }
 surface.querySelector('.level').textContent=p.scale.toFixed(p.scale<10?1:0)+' px/mm'
 const badge=$('#netBadge')
 badge.textContent=net||layer
 badge.title=(net||layer)+' · 연결 패드와 원문 확인'
 $('#boardInfo').textContent=probe?describe(probe):p.whole?'기판 전체':active?.layer!==layer?sel+' · '+active?.layer:sel
 $('#boardInfo').title=probe?'선택 해제':'부품 중심으로'
 $('#pcb .paneFoot code').textContent=p.x.toFixed(2)+' / '+p.y.toFixed(2)+' mm'
 updateDock()
 if(!frame)frame=requestAnimationFrame(()=>{
  frame=0
  plot.paint(pos.pcb,layer,boardNet(),probe?probe.ref:sel,{...visibility,refs:visibility.refs&&!silk,off:res.filter(isOff)})
 })
}
function boardHit(e){
 const rect=surface.getBoundingClientRect()
 return plot?.locate(e.clientX-rect.left,e.clientY-rect.top)
}
function pointerInfo(e){
 const box=surface.getBoundingClientRect(),tip=$('#pcbTip')
 const x=e.clientX-box.left,y=e.clientY-box.top,p=pos.pcb
 const X=p.x+(x-box.width/2)/p.scale,Y=p.y+(y-box.height/2)/p.scale
 $('#pcb .paneFoot code').textContent=X.toFixed(3)+' / '+Y.toFixed(3)+' mm'
 hover=boardHit(e)
 tip.hidden=!hover||!!e.target.closest('button,.zoomTools')
 if(tip.hidden)return
 tip.textContent=[describe(hover),hover.net,'L'+hover.line].filter(Boolean).join('  ·  ')
 tip.style.left=Math.max(3,Math.min(x+13,box.width-tip.offsetWidth-4))+'px'
 tip.style.top=(y+44<box.height?y+15:y-tip.offsetHeight-12)+'px'
}
function clearProbe(){
 sheetSelection=null;probe=null;hover=null;draw('sch')
 $('#pcbTip').hidden=true
 draw('pcb')
}
function inspectCopper(item,move=false,fromSheet=false){
 if(!item){clearProbe();return}
 const id=item.ref
 $('#pcbTip').hidden=true
 if(['U5','UEXT1'].includes(id)&&item.net){
  const branch=res.find(r=>boardPart(r).pads.some(p=>p.pin==='2'&&p.net===item.net))
  if(branch&&branch!==sub){sub=branch;inspector()}
 }
 if(refs.includes(id)&&sel!==id){
  const camera={...pos.pcb},oldLayer=layer
  pick(id)
  if(!move){Object.assign(pos.pcb,camera);switchLayer(oldLayer)}
 }
 probe=item
 if(!fromSheet)linkFromBoard(item)
 if(move){
  const next=item.layer||item.sides?.find(s=>pcbModel.layers.includes(s))||layer
  if(next!==layer)switchLayer(next)
  if(item.kind==='footprint'||item.kind==='module')pcbHome()
  else{
   const x=item.x??(item.left+item.right)/2,y=item.y??(item.top+item.bottom)/2
   Object.assign(pos.pcb,{x,y,w:10,h:10,whole:false,z:1})
  }
 }
 draw('pcb')
}
function boardDetails(){
 const net=boardNet(),o=probe||boardPart(sel)
 const contacts=net?pcbModel.pads.filter(p=>p.net===net):o.kind==='pad'?[o]:o.pads||[]
 const trace=net?pcbModel.tracks.filter(p=>p.net===net):[]
 const via=net?pcbModel.vias.filter(p=>p.net===net):[]
 const link=line=>src('gateAkicad_pcb','L'+line,'L'+line)
 showBox('PCB 검사　/　'+(net||o.ref||namesOf[o.kind]),`
  <p><b>${safe(describe(o))}</b>　${link(o.line)}</p>
  <p>${net?'패드 '+contacts.length+'개 · 배선 '+trace.length+'개 · 비아 '+via.length+'개':'선택한 부품의 패드 또는 연결망 없는 형상입니다.'}</p>
  ${net?'<p>'+pcbModel.layers.map(l=>l+'　'+trace.filter(t=>t.layer===l).length).join('　 /　')+'</p>':''}
  <div class=pcbContacts>${contacts.map((p,i)=>'<div><button data-pin="'+i+'">'+safe(p.ref+'.'+p.pin)+'</button><span>'+safe(p.net||'미연결')+'</span><code>'+p.x.toFixed(3)+', '+p.y.toFixed(3)+'</code>'+link(p.line)+'</div>').join('')}</div>
  <p class=tiny>표시는 CAD에 기록된 연결망 기준입니다. 미실장 가정은 기판 동박을 제거하지 않습니다. 원본 좌표 단위는 mm입니다.</p>`)
 for(const b of all('[data-pin]'))b.onclick=()=>{closeBox();inspectCopper(contacts[+b.dataset.pin],true)}
}
function findOnBoard(query='',onChosen){
 const b=pcbModel
 showBox('PCB 검색　/　GateMate Rev A',`<input id=pcbFind type=search aria-label="PCB 부품 또는 신호" placeholder="참조 · 부품값 · 패키지 · 신호" autocomplete=off>
 <p class=tiny>풋프린트 ${b.parts.length}개 · 패드 ${b.pads.length}개 · 배선 ${b.tracks.length}개 · 비아 ${b.vias.length}개<br>PCB 단독 검사와 설계 검증 6개 위치를 구분합니다.</p><div id=pcbMatches></div>`)
 const input=$('#pcbFind'),list=$('#pcbMatches')
 const nets=new Map()
 for(const o of [...b.pads,...b.tracks,...b.vias])if(o.net&&!nets.has(o.net))nets.set(o.net,o)
 const items=[...b.parts.map(o=>[o.ref,o.value+' · '+o.pkg,o]),...[...nets].map(([n,o])=>[n,'연결망',o])]
 input.oninput=()=>{
  const q=input.value.toUpperCase().trim()
  const score=a=>a[0].toUpperCase()===q?0:a[0].toUpperCase().includes(q)?1:2
  const matches=items.filter(a=>(a[0]+' '+a[1]).toUpperCase().includes(q)).sort((a,b)=>score(a)-score(b))
  list.replaceChildren()
  if(!matches.length)list.textContent='일치하는 항목이 없습니다.'
  for(const [label,detail,item] of matches.slice(0,80)){
   const el=document.createElement('button')
   el.innerHTML='<b>'+safe(label)+'</b><small>'+safe(detail)+'</small>'
   el.onclick=()=>{
    closeBox()
    if(onChosen)return onChosen(item)
    if(refs.includes(label)&&detail!=='연결망')pick(label)
    else inspectCopper(item,true)
   }
   list.append(el)
  }
 }
 input.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();e.stopPropagation();list.firstElementChild?.click()}}
 input.value=query;input.oninput();input.focus()
}
async function mountBoard(){
 const [{copper},{createPlot}]=await Promise.all([import('./copper.mjs'),import('./plot.mjs')])
 const bytes=await unpack(fixture.pcb.gzip)
 delete fixture.pcb.gzip
 if(crypto.subtle){
  const hash=new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))
  if(Array.from(hash,v=>v.toString(16).padStart(2,'0')).join('')!==fixture.pcb.sha256)throw Error('PCB 원본 해시 불일치')
 }
 pcbModel=copper(new TextDecoder().decode(bytes))
 for(const ref of refs)if(!boardPart(ref))throw Error('PCB 참조 누락 '+ref)
 const canvas=document.createElement('canvas')
 canvas.id='copper';canvas.setAttribute('aria-label','KiCad 구리층 도면')
 surface.prepend(canvas)
 surface.insertAdjacentHTML('afterend','<div id=boardDock></div>')
 plot=createPlot(canvas,pcbModel)
 put('#pcbstage .hud','<button id="netBadge" onclick="boardDetails()"></button><button id="boardInfo" onclick="probe?clearProbe():pcbHome()"></button>')
 surface.insertAdjacentHTML('beforeend','<span hidden id="pcbTip"></span>')
 surface.onpointerleave=()=>{$('#pcbTip').hidden=true}
 $('#layer').replaceChildren(...pcbModel.layers.map(l=>new Option(l,l)))
 $('#layer').before(Object.assign(document.createElement('button'),{innerHTML:ic('search'),title:'PCB 부품·신호 검색',onclick:()=>findOnBoard()}))
 put('#pcb .paneFoot','<code></code><div class="row pcbOptions"></div>')
 for(const [id,name] of Object.entries({fill:'영역',grid:'격자',pins:'핀',refs:'참조',silk:'실크'})){
  const el=document.createElement('button')
  el.textContent=name;el.dataset.option=id
  const update=()=>el.setAttribute('aria-pressed',id==='silk'?silk:visibility[id])
  el.onclick=()=>{
   if(id==='silk')silk=!silk
   else {visibility[id]=!visibility[id];if(id==='refs'&&visibility.refs)silk=false}
   if(id==='silk')visibility.refs=!silk
   for(const b of all('.pcbOptions button'))b.setAttribute('aria-pressed',b.dataset.option==='silk'?silk:visibility[b.dataset.option])
   draw('pcb')
  }
  update();$('#pcb .pcbOptions').append(el)
 }
 pcbHome();filterTree()
}

// The dock is outside the canvas so it never obscures pads or shifts hit tests.
let dockSignature=''
function updateDock(){
 const dock=$('#boardDock')
 if(!dock)return
 const selected=probe||boardPart(sel),net=boardNet()
 const key=[selected.line,net,layer,sel,probe?.kind,focus,view].join('|')
 if(key===dockSignature)return
 dockSignature=key
 const target=probe&&!refs.includes(probe.ref)&&!focus&&page==='main'&&['dual','pcb'].includes(view)
 if(!target&&$('#inspector .probeSide'))inspector()
 const part=selected.ref&&boardPart(selected.ref)
 const colors=['#df5c57','#ae7ede','#58cab2','#639ef8']
 const wires=net?pcbModel.tracks.filter(t=>t.net===net):[]
 const pins=net?pcbModel.pads.filter(p=>p.net===net):part?.pads||[]
 const holes=net?pcbModel.vias.filter(v=>v.net===net):[]
 const label=part?part.ref:namesOf[selected.kind]
 const id=selected.kind==='pad'?label+'.'+selected.pin:label
 const panel=`<div class="probeSide">
  <div class="spread"><label>PCB　/　${safe(id)}</label>${probe?'<button onclick="clearProbe()" class="flat">선택 해제</button>':''}</div>
  <h3>${safe(net||part?.value||'연결망 없음')}</h3>
  <p>${safe(describe(selected))}<br>${part?safe(part.pkg)+'<br>':''}${src('gateAkicad_pcb','PCB L'+selected.line,'L'+selected.line)}</p>
  ${target?'<p class="probeScope">도면 검사 · BOM과 전기 판정은 '+sel+' 기준</p>':''}
  <div class="spread"><label>구리층</label><small>상면 투영</small></div>
  <div class="stackLayers">${pcbModel.layers.map((l,i)=>'<button data-side="'+i+'" aria-pressed="'+(l===layer)+'"><i style="background:'+colors[i]+'"></i>'+safe(l)+'<small>'+wires.filter(t=>t.layer===l).length+'개 배선</small></button>').join('')}</div>
  <div class="spread"><label>패드 ${pins.length} · 비아 ${holes.length}</label><button class="flat" onclick="boardDetails()">원문 대조 ↗</button></div>
  <div class=pinRows>${pins.slice(0,48).map((p,i)=>'<button data-target="'+i+'"><b>'+safe(p.ref+'.'+p.pin)+'</b><small>'+safe(net?p.sides.filter(s=>s.endsWith('.Cu')).join(' '):p.net||'–')+'</small></button>').join('')}${pins.length>48?'<button onclick="boardDetails()">전체 패드 보기</button>':''}</div>
 </div>`
 for(const root of target?[dock,$('#inspector')]:[dock]){
  root.innerHTML=panel
  for(const b of root.querySelectorAll('[data-side]'))b.onclick=()=>switchLayer(pcbModel.layers[+b.dataset.side])
  for(const b of root.querySelectorAll('[data-target]'))b.onclick=()=>inspectCopper(pins[+b.dataset.target],true)
 }
}

function openBoardLink(){
 const [,id]=location.hash.split('/')
 if(!/^#pcb(?:\/|$)/.test(location.hash)||!plot)return
 if(page!=='main')go('main')
 if(focus!=='pcb')maximize('pcb')
 if(!id){pcbHome(true);return}
 const pad=pcbModel.pads.find(p=>p.ref+'.'+p.pin===id)
 const part=boardPart(id)
 if(pad)inspectCopper(pad,true)
 else if(part&&refs.includes(id))pick(id)
 else if(part)inspectCopper(part,true)
 else pcbHome(true)
}
window.addEventListener('hashchange',openBoardLink)
