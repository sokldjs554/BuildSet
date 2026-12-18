// Load geometry and allocate the WebGL context only on demand.
let assembly,assemblyReady,assemblyTarget,assemblyPreset
function openAssembly(ref=probe?.ref||sel,zoom=false){
 if(!loaded)return
 assemblyTarget=boardPart(ref)
 assemblyPreset=zoom&&assemblyTarget?'part':'iso'
 hideFloat();page='main';view='pcb';focus='assembly'
 refresh()
 if(assemblyTarget)inspectCopper(assemblyTarget,true)
 else clearProbe()
 refreshAssembly()
 if(!assemblyReady)assemblyReady=mountAssembly().catch(error=>{
  console.warn(error)
  put('#assembly','<div class="stack assemblyError"><b>3D를 불러오지 못했습니다.</b>WebGL 2 지원과 모델 파일 연결을 확인하세요.<div><button onclick="setView(\'pcb\')">2D PCB로 돌아가기</button></div></div>')
  assemblyReady=null
 })
}
function selectAssembly(ref,zoom=false){
 assemblyTarget=boardPart(ref)
 if(!assemblyTarget)return
 inspectCopper(assemblyTarget,true)
 if(zoom)assemblyPreset='part'
 refreshAssembly()
}
function searchAssembly(){
 findOnBoard('',item=>{
  if(item.ref&&item.kind!=='pad')selectAssembly(item.ref,true)
  else {setView('pcb');inspectCopper(item,true)}
 })
}
async function mountAssembly(){
 put('#assembly',`<div id=studio>
  <div class="row wrap camera">
   <button onclick="searchAssembly()" title="부품 검색">${ic('search')}검색</button>
   <button onclick="assembly.fit('iso')">${ic('cube')}전체</button>
   <button onclick="assembly.fit('front')">앞면</button><button onclick="assembly.fit('back')">뒷면</button>
   <button id=zoomPart onclick="assembly.fit('part')">선택 확대</button>
   <div class=spacer></div><button onclick="setView('pcb')">2D PCB ↗</button>
  </div>
  <div class=viewport><canvas id=orbit aria-label="GateMate 3D 조립 기판"></canvas>
   <div id=modelWait role=status>KiCad 조립 모델을 불러오는 중…</div>
  </div>
  <div class="row wrap studioFoot">
   <button id=showParts aria-pressed=true>부품 표시</button>
   <label for=lift>부품 띄우기</label><input type=range min=0 max=12 step=.5 value=0 id=lift>
   <output id=heightMM for=lift></output>
   <span class=spacer></span><small>드래그 회전　·　우클릭 이동　·　휠 확대</small>
  </div></div><div id=assemblyDock></div>`)
 for(const b of all('#studio button,#lift'))b.disabled=true
 const [{mount3D},raw]=await Promise.all([import('./assembly.mjs'),fetch('./assembly.json').then(r=>r.json())])
 const pack=JSON.parse(new TextDecoder().decode(await unpack(raw.gzip)))
 if(pack.hash!==fixture.pcb.sha256)throw Error('3D 모델 판본 불일치')
 assembly=await mount3D($('#orbit'),pcbModel,pack,images,selectAssembly)
 $('#modelWait').hidden=true
 for(const b of all('#studio button,#lift'))b.disabled=false
 $('#showParts').onclick=e=>{
  e.target.setAttribute('aria-pressed',e.target.getAttribute('aria-pressed')!=='true')
  refreshAssembly()
 }
 $('#lift').oninput=refreshAssembly
 refreshAssembly()
}
function refreshAssembly(){
 if(focus!=='assembly')return
 if(!assembly){
  $('#status').textContent='3D 조립 검사 · GateMate Rev A'
  return
 }
 const part=assemblyTarget,ref=part?.ref,model=assembly.models.get(ref)
 const lift=+$('#lift').value,show=$('#showParts').getAttribute('aria-pressed')==='true'
 const off=res.filter(isOff)
 assembly.update(part,show,lift,off)
 if(assemblyPreset){assembly.fit(assemblyPreset);assemblyPreset=null}
 $('#heightMM').textContent=mm(lift)
 $('#lift').disabled=!show
 $('#zoomPart').disabled=!part
 const b=pcbModel.box
 const status=off.includes(ref)?'미실장 가정':!model?'3D 모델 미지정':!show?'부품 숨김':lift?'분리 보기':'모델 표시'
 const count=[...assembly.models.values()].filter(o=>o.visible).length
 $('#status').textContent=part?`3D · ${ref} · ${status}　/　${part.layer}　·　패드 ${part.pads.length}개`:
  `3D · GateMate Rev A　/　모델 ${count}개 표시`
 put('#assemblyDock',`
  <div class=overview><label>ASSEMBLY　/　REV A</label><h3>GateMateA1-EVB</h3>
  <p class=mono>${b.right-b.left} × ${b.bottom-b.top} × ${pcbModel.thickness} mm</p>
  <div class=spread><small>표시 중인 모델</small><b>${count} / ${assembly.models.size}</b></div>
  <div class=spread><small>모델 미지정 위치</small><b>${pcbModel.parts.length-assembly.models.size}</b></div></div>
  ${part?`<div class=component><div class=spread><strong>${safe(ref)}</strong><small>${status}</small></div>
   <p>${safe(part.value)} · ${safe(part.layer)}</p>
   <small class=mono>X ${part.x}　Y ${part.y} mm</small>
   <div class="row wrap">${part.symbol?btn('회로도',"setView('sch')"):''}${src('gateAkicad_pcb','PCB L'+part.line,'L'+part.line)}</div></div>
   <div class=geometry><label>원본 모델</label><p>${safe(model?.userData.src||'지정 없음')}</p>
   <label>패드　/　${part.pads.length}</label><div class=pinRows>${part.pads.map((p,i)=>'<button data-asm-pad="'+i+'"><b>'+safe(ref+'.'+p.pin)+'</b><small>'+safe(p.net||'–')+'</small></button>').join('')}</div></div>`:
   '<div class=component><label>부품 탐색</label>부품을 클릭하면 좌표와 연결된 패드가 표시됩니다.<div class="row wrap">'+refs.map(r=>btn(r,"selectAssembly(\'"+r+"\',true)")).join('')+'</div></div>'}
  <div class=assemblyNote>KiCad · OLIMEX 3D<br>색상과 조명은 시각화용입니다. 모델이 없는 위치는 기판 형상만 표시합니다.</div>`)
 for(const b of all('[data-asm-pad]'))b.onclick=()=>{
  setView('pcb');inspectCopper(part.pads[+b.dataset.asmPad],true)
 }
}
function openAssemblyLink(){
 if(/^#3d(?:\/|$)/.test(location.hash))openAssembly(location.hash.split('/')[1]||null,true)
}
window.addEventListener('hashchange',openAssemblyLink)
