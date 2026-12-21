const $=q=>document.querySelector(q),all=q=>Array.from(document.querySelectorAll(q)),put=(id,v)=>$(id).innerHTML=v
const signs={cube:'M12 2l9 5v10l-9 5-9-5V7zM3 7l9 5 9-5M12 12v10',history:'M3 12a9 9 0 1 0 3-6L3 9M3 4v5h5M12 7v5l3 2',search:'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0M15 15l6 6',left:'M14 5l-7 7 7 7',right:'M10 5l7 7-7 7',panel:'M3 4h18v16H3zM9 4v16',info:'M3 4h18v16H3zM15 4v16',pin:'M2 12h4l2-5 3 10 3-10 3 10 2-5h3',ic:'M6 6h12v12H6zM9 3v3m6-3v3m-6 12v3m6-3v3M3 9h3m-3 6h3m12-6h3m-3 6h3',doc:'M5 3h10l4 4v14H5zM14 3v5h5M9 12h6M9 16h6',expand:'M4 9V4h5m6 0h5v5m0 6v5h-5M9 20H4v-5',restore:'M9 4v5H4m11-5v5h5M9 20v-5H4m11 5v-5h5',target:'M19 12a7 7 0 1 0-14 0 7 7 0 0 0 14 0M12 2v6m0 8v6M2 12h6m8 0h6',graph:'M3 10h5v5H3zM16 3h5v5h-5zM16 16h5v5h-5zM8 12h4V5h4m-4 7v6h4',board:'M3 4h18v16H3zM3 9h7l3 3h8M8 20v-5h4',table:'M3 4h18v16H3zM3 9h18M3 14h18M10 9v11',fit:'M3 5h18v14H3zM6 9V8h3m6 8h3v-2',route:'M4 8h8l4 4h5M4 14h6l4 4h7M4 4h12l4 4',gear:'M3 7h6m4 0h8M3 17h10m4 0h4M9 4h4v6H9zm4 10h4v6h-4z'}
function ic(name){return `<i><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${signs[name]}"/></svg></i>`}
all('[data-i]').forEach(i=>i.outerHTML=ic(i.dataset.i))
const btn=(name,fn,cl='',t='')=>`<button class="${cl}" onclick="${fn}" title="${t||name.replace(/<.*?>/g,'')}">${name}</button>`
const pill=(name,cl='')=>`<span class="pill ${cl}">${name}</span>`
const info=(k,v)=>`<div class="prop"><span class=muted>${k}</span><b>${v}</b></div>`
const pickButton=(id,txt=id,style='')=>btn(txt,`pick('${id}')`,style)
const src=(k,txt,line='')=>{let u=fixture.sources[k];if(line.startsWith('L'))u=u.replace('raw.githubusercontent.com/OLIMEX/GateMateA1-EVB/','github.com/OLIMEX/GateMateA1-EVB/blob/').replace('raw.githubusercontent.com/bitaxeorg/bonanzaDisplay/','github.com/bitaxeorg/bonanzaDisplay/blob/');return `<a class="src" target="_blank" rel="noreferrer" href="${u}${line?'#'+line:''}">${txt} ↗</a>`}
const parts={
U5:{kind:'변환기',mpn:'TXB0108PWR',pkg:'TSSOP-20',net:'SCL · SDA',desc:'B3 · B4　/　17 · 16'},
R26:{kind:'SCL',mpn:'2.2 kΩ',pkg:'0402',net:'UEXT_SCL',desc:'R26.2 → U5.17 → UEXT1.5',n:258,pin:17,ext:5,port:'B3'},
R27:{kind:'SDA',mpn:'2.2 kΩ',pkg:'0402',net:'UEXT_SDA',desc:'R27.2 → U5.16 → UEXT1.6',n:259,pin:16,ext:6,port:'B4'},
UEXT1:{kind:'커넥터',mpn:'P-B-V-10-LF',pkg:'2 × 5',net:'SCL · SDA',desc:'5 · 6　/　SCL · SDA'},
U6:{kind:'변환기',mpn:'TXB0108PWR',pkg:'TSSOP-20',net:'다른 경로',desc:'U5와 동일 품번 · 별도 위치'},
R5:{kind:'PLL',mpn:'1.3 Ω',pkg:'0402',net:'VDD_PLL',desc:'VDD_CORE → R5 → VDD_PLL',n:192}}
const refs=Object.keys(parts),res=['R26','R27'],layout=$('#layout'),modal=$('#modal')
let sel='R26',page='main',view='dual',single='',layer='F.Cu',silk=false,highlight=true,sub='R26',revision=0,reviewed='',log=[],focus='',bomClosed=false,changeCase='variant',lot='unknown',note='',owner='전기 설계',changeSeen={},audit=[],draft=0,small=innerWidth<=700,images={},loaded=false
const focusNet=()=>res.includes(sel)?sel:sub
function sourceRef(id=sel,sch=false){let key=sch?'sch':'pcb',s=parts[id][key];return src('gateAkicad_'+key,id+' '+(sch?'회로도':'PCB')+' L'+s.split('-')[0],'L'+s)}
function desc(id=sel){const d=parts[id];return d.pin?`${d.net} · U5.${d.pin} / UEXT1.${d.ext}`:d.desc}
function iconsheet(id){
 const board=id=='pcb'
 return `<div class="paneTop"><div class="row"><label>${board?'02':'01'}</label>${board?'PCB':'회로도'}</div><div class="row">${board?'<select id="layer" title="구리층 선택" aria-label="구리층 선택" onchange="switchLayer(this.value)"><option>F.Cu</option><option>In1.Cu</option><option>In2.Cu</option><option>B.Cu</option></select>':'<small class="tiny">Sheet 1 / 1</small>'}<button title="패널 전체 화면" data-max="${id}" onclick="maximize('${id}')">${ic('expand')}</button></div></div>
 <div class="stage" id="${id}stage"><svg class="cad" xmlns="http://www.w3.org/2000/svg"></svg><svg class="marks" xmlns="http://www.w3.org/2000/svg"></svg><div class=hud></div><div class=stageMsg hidden></div>
 <div class=zoomTools>${btn('−',`zoom('${id}',.8)`,'','축소')}<span class=level></span>${btn('+',`zoom('${id}',1.25)`,'','확대')}${btn(ic('target'),`center('${id}')`,'','선택 부품으로 이동')}${btn(ic('fit'),`center('${id}',true)`,'','전체 보기')}</div><div class="loading">KiCad 도면 여는 중…</div></div><div class="paneFoot"></div>`
}
const pos={sch:{},pcb:{}}
for(const k in pos){put('#'+k,iconsheet(k))}
async function unpack(b){
 const data=Uint8Array.from(atob(b),i=>i.charCodeAt(0))
 return new Response(new Blob([data]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer()
}
async function loadDrawings(){
 await Promise.all([mountBoard(),mountSheet(),...Object.entries(fixture.assets).map(async([k,b])=>{
  images[k]=URL.createObjectURL(new Blob([await unpack(b)],{type:'image/svg+xml'}))
 })])
 linkSheet()
 for(const id of refs)if(!symById(id)?.board)throw Error('회로도와 기판 연결 실패 '+id)
 sheetHome()
 loaded=true
 const entry=$('#tools [title="3D"]')
 if(entry)entry.disabled=false
 all('.loading').forEach(l=>l.hidden=true)
 redraw()
}
function switchLayer(l){
 layer=l;$('#layer').value=l
 if(plot)draw('pcb')
}
function center(k,whole=false){
 if(k==='pcb')pcbHome(whole)
 else sheetHome(whole)
}
function draw(k){
 const elem=$('#'+k+'stage'),p=pos[k],a=elem.clientWidth,b=elem.clientHeight
 if(!a||!b||!p.w)return
 p.scale=Math.min(a/p.w,b/p.h)*p.z
 if(k==='pcb')paintBoard()
 else drawSheet()
}
function redraw(){draw('sch');draw('pcb')}
function zoom(k,f,x=0,y=0){const p=pos[k],z=p.z;p.z=Math.max(.32,Math.min(48,z*f));p.x+=x*(1-z/p.z)/p.scale;p.y+=y*(1-z/p.z)/p.scale;draw(k)}
for(const k in pos){
 const el=$('#'+k+'stage');let start
 el.addEventListener('wheel',e=>{e.preventDefault();const b=el.getBoundingClientRect();zoom(k,e.deltaY<0?1.2:1/1.2,e.clientX-b.x-b.width/2,e.clientY-b.y-b.height/2)},{passive:false})
 el.onpointerdown=e=>{if(!loaded||e.target.closest('button'))return
 start={x:e.clientX,y:e.clientY,ox:pos[k].x,oy:pos[k].y};el.setPointerCapture(e.pointerId)}
 el.onpointermove=e=>{if(!start){if(k==='pcb'&&plot)pointerInfo(e);else if(k==='sch')sheetPointer(e);return}$('#'+k+'Tip').hidden=true;pos[k].x=start.ox+(start.x-e.clientX)/pos[k].scale;pos[k].y=start.oy+(start.y-e.clientY)/pos[k].scale;draw(k)}
 el.onpointerup=e=>{const a=start;start=null;if(a&&Math.hypot(a.x-e.clientX,a.y-e.clientY)<5){if(k==='pcb')inspectCopper(boardHit(e));else selectOnSheet(sheetHit(e))}}
 el.onpointercancel=()=>start=null
 new ResizeObserver(()=>draw(k)).observe(el)
}
function hideFloat(){layout.classList.remove('leftOpen','rightOpen')}
function toggleSide(k){
 const fl=k=='left'?innerWidth<=1100:innerWidth<=940
 if(focus)maximize(focus)
 if(fl){const open=layout.classList.contains(k+'Open');hideFloat();layout.classList.toggle(k+'Open',!open)}
 else layout.classList.toggle(k+'Closed')
 redraw()
}
function searchTree(){if(focus==='assembly')return searchAssembly();if(page!='main')go('main');if(focus)maximize(focus);layout.classList.remove('leftClosed');hideFloat();if(innerWidth<=1100)layout.classList.add('leftOpen');$('#q').focus();$('#q').select()}
function filterTree(){
 const q=$('#q').value.trim().toUpperCase(),matches=refs.filter(k=>(k+' '+Object.values(parts[k]).join(' ')+' '+desc(k)).toUpperCase().includes(q))
 put('#treeList',`<div class="folder">⌄　GateMate A1 <small>· ${matches.length}</small></div>`+matches.map(id=>btn(`${ic(id.startsWith('R')?'pin':id=='UEXT1'?'board':'ic')}<span><b class=mono>${id}</b><b class=nm>${parts[id].kind}</b><small>${isOff(id)?'미실장 가정':parts[id].mpn+' · '+parts[id].pkg}</small></span>`,`pick('${id}')`,'treeItem '+(sel==id?'chosen ':'')+(isOff(id)?'dnp':''))).join('')+(matches.length?'':'<p class="tiny">검증 대상 6개 중 일치하는 부품이 없습니다.</p>'))
 if(q&&pcbModel){
  const find=document.createElement('button')
  find.className='treeItem blue';find.textContent='PCB 전체에서 검색 ↗'
  find.onclick=()=>{hideFloat();if(!['dual','pcb'].includes(view))setView('pcb');findOnBoard(q)}
  const schFind=find.cloneNode()
  schFind.textContent='회로도 전체에서 검색 ↗'
  schFind.onclick=()=>{hideFloat();if(!['dual','sch'].includes(view))setView('sch');searchSheet(q)}
  $('#treeList').append(schFind,find)
 }
}
function trees(){
 filterTree()
 put('#sources',btn(ic('table')+'BOM 불러오기','importBom()','treeItem')+btn(ic('search')+'근거 검색','searchEvidence()','treeItem')+btn(ic('doc')+`<span>${sel} · 원본 대조<small>회로도 / PCB</small></span>`,"setView('source')","treeItem")+btn(ic('doc')+(sel=='R5'?'<span>생산 공지<small>OLIMEX · R5</small></span>':'<span>TI · SCES643L<small>§7.3.5　/　p.17</small></span>'),"setView('source')","treeItem"))
}
function tools(){
 const ext=false
 put('.project',ext&&changeCase=='pcb'?'bonanzaDisplay <span> / </span> C26':'GateMateA1-EVB <span> / </span> Rev A')
 const v=focus||view
 let t=btn(ic('panel'),"toggleSide('left')",'panelToggle','부품 목록 열기 / 접기')+btn(ic('search'),'searchTree()','mobileonly','부품 검색')
 const ctrl=[['dual','분할 보기','panel'],['sch','회로도','pin'],['pcb','PCB','board'],['assembly','3D','cube'],['bom','BOM','table'],['source','원문 대조','doc'],['graph','관계 그래프','graph']]
 if(page=='main'){
 if(v==='assembly')t=''
 t+='<div class=toolGroup>'+ctrl.filter(([k])=>k!='dual'||!small).map(([k,name,i])=>btn(ic(i)+name,`setView('${k}')`,v==k?'on':'')).join('')+'</div>'
 if(v!=='assembly')t+=`<div class=context><strong>${sel}</strong>　/　${parts[sel].net}　</div>`
 else t+='<span class=spacer></span>'
 t+=btn(ic('gear')+'조건 검토','conditions()','auto','조건 검토')+(v==='assembly'?'':btn(ic('info')+'<span class=mobileonly>판정</span>',"toggleSide('right')",'panelToggle','판정 보기 / 접기'))
 }else t=btn(ic('left')+'설계 검토',"go('main')",'flat')+`<div class=sep></div><b>${page=='review'?'검토·인계':'변경 분석'}</b><span class=spacer></span><small class=hideSmall>${label()}</small>`+btn('조건 검토','conditions()')
 if(innerWidth<=940&&v!=='assembly')t+=firstStep()
 $('footer .meta').textContent=page==='deep'?'원문 기반':'KiCad · Rev A'
 if(page==='deep'){
  put('.project','Engineering <span>/</span> Validation')
  t=btn(ic('left')+'설계 검토',"go('main')",'flat')+'<div class=sep></div><b>심층 검증</b><span class=spacer></span>'+btn(finalStudy.started!==null?'답변 기록':'평가 참여','bench.study()','flat')+btn(ic('doc')+'결과 저장','bench.save()')
 }
 put('#tools',t)
 const entry=$('#tools [title="3D"]')
 if(entry)entry.disabled=!loaded
 if(ext){$('#tools small').textContent=changeCase=='pcb'?'C26 · 기판 개정':'R5 · 출하 이력';$('#tools button:last-child').hidden=true}
 all('nav button').forEach(b=>b.classList.toggle('current',b.dataset.nav==page))
 $('#overall').textContent=ext?'생산 확인 보류':channel().length?`충돌 ${channel().length} · 보류`:'검토 보류'
 $('#hnum').textContent=log.length||''
 if(page==='deep')$('#overall').textContent='검토용 가정'
 $('#status').textContent=page==='deep'?'심층 검증　·　원본 유지　/　세션 내 계산':page=='main'?`${sel}　·　${label()}　 /　${desc()}`:page=='change'?'변경 분석　·　변경된 입력 기준 재계산':'검토·인계　·　세션 내 기록'
}
function tableBody(){
 const old=$('#bomScroll')?.scrollTop||0
 put('#bom',`<div class=bar><div class=row><label>03</label> BOM 대조 <span class=small>Rev A 설계 기준 · 6개 위치</span></div><div class=row>${btn('실장 조건','conditions()')}${focus=='bom'?'':btn(bomClosed?'열기 ＋':'접기 −','collapseBom()')}${btn(ic(focus=='bom'?'restore':'expand'),"maximize('bom')",'','BOM 전체 화면')}</div></div>
 <div id=bomScroll><table class=bomTable><thead><tr><th>Ref.</th><th>Value / MPN</th><th class=hidable>패키지</th><th class=hidable>신호</th><th>실장 가정</th><th>판정</th><th class=hideSmall>원문</th></tr></thead><tbody>${refs.map(id=>{
 const p=parts[id],r=reading(id)
 return `<tr data-pick="${id}" tabindex=0 onkeydown="if(event.target==this&&event.key=='Enter')pick('${id}')" class="${sel==id?'chosen':''}" onclick="pick('${id}')"><td>${id}</td><td>${res.includes(id)?valueText(id):p.mpn}</td><td class=hidable>${p.pkg}</td><td class=hidable>${p.net}</td><td>${res.includes(id)?btn((mountText(id))+' ▾',`event.stopPropagation();pick('${id}');conditions()`,isOff(id)?'off':'switch'):'설계'}</td><td>${pill(r[0],r[0]=='조건 충돌'?'':r[0]=='이력 확인'?'info':'quiet')}</td><td class=hideSmall>${btn('대조 ↗',`event.stopPropagation();pick('${id}');setView('source')`,'flat blue')}</td></tr>`
 }).join('')}</tbody></table></div>`)
 const scroll=$('#bomScroll');scroll.scrollTop=old
 const row=scroll.querySelector('tr.chosen')
 if(row&&scroll.clientHeight){const a=scroll.getBoundingClientRect(),b=row.getBoundingClientRect();if(b.bottom>a.bottom)scroll.scrollTop+=b.bottom-a.bottom+1;if(b.top<a.top+31)scroll.scrollTop-=a.top+31-b.top}
}
function inspector(){
 let [verdict,title,value,detail,explain,extra]=reading()
 const isBus=!['R5','U6'].includes(sel),off=verdict=='검사 제외',d=parts[sel]
 const ref=d.pin?sel:sub,branch=parts[ref]
 const todo=isBus?pending():[extra]
 const anchors=off?'미실장 가정 #'+revision+' · '+sourceRef(sel,true):sel=='R5'?src('gateAtxt','OLIMEX 생산 공지'):isBus&&!heldModel()?src('g3','TI §7.3.5 · 17쪽','page=17'):sourceRef(sel,true)
 put('#inspector',`<div class=inspectBody>${innerWidth>940?firstStep():''}<div class=spread><label>INSPECTOR　/　${sel}</label>${btn(ic('right'),"toggleSide('right')",'flat','판정 접기')}</div>
 <div class=group><div class=spread>${pill(verdict,verdict=='조건 충돌'?'':off?'quiet':'info')}<small>${d.pin?'NET '+d.n:sel=='R5'?'NET 192':d.net}</small></div><h2>${title}</h2><p class=muted>${detail}</p><div class=num>${value}</div>
 <p>${explain}</p><p>${anchors}</p></div>
 <div class=group><div class=spread><b>근거 경로</b>${btn('원문 대조 ↗',"setView('source')",'flat blue')}</div>
 ${isBus?`<div class=path>${pickButton('U5','U5.'+branch.pin)} ↔ ${pickButton('UEXT1','UEXT1.'+branch.ext)} · ${pickButton(ref,ref+(isOff(ref)?' ×':''))}</div><small>${branch.net} · ${branch.port}　/　${isOff(ref)?'풀업 제외':'풀업 분기'}</small>`:`<p>${d.desc}</p>`}
 <p>${sourceRef()}</p>
 ${isBus?`<div class="call ${state.drive==='push-pull'?'neutral':''}">${extra}</div><div class="spread"><b>미결 검토 · ${todo.length}</b>${btn('인계 →',"go('review')",'flat blue')}</div>`:''}
 ${todo.map(t=>`<div class=todo>${t}</div>`).join('')}</div></div>
 <div class=inspectActions>${btn(ic('graph')+'경로 추적',"setView('graph')") }${isBus?btn('조건 검토 →','conditions()','primary'):btn('변경 분석 →',"go('change')",'primary')}</div>`)
}
function refresh(resetCam=false){
 const base=page=='main',actual=focus||view
 $('#work').hidden=!base;$('#other').hidden=base;for(const el of ['#tree','#leftGrip','#inspector','#rightGrip'])$(el).hidden=!base
 layout.classList.toggle('focus',!!focus);layout.classList.toggle('onlyBom',actual=='bom');layout.classList.toggle('bomClosed',bomClosed&&actual!='bom')
 tools()
 if(!base){otherPage();return}
 $('#views').hidden=['source','graph','assembly'].includes(actual)
 $('#extra').hidden=!['source','graph'].includes(actual)
 $('#assembly').hidden=actual!=='assembly'
 if(actual==='assembly')refreshAssembly()
 const one=actual=='sch'||actual=='pcb'?actual:small?'pcb':''
 $('#views').classList.toggle('single',!!one)
 for(const k of ['sch','pcb']){
  $('#'+k).hidden=!!one&&k!=one
  const m=$('[data-max='+k+']');m.innerHTML=ic(focus?'restore':'expand');m.title=focus?'작업공간 복귀':'패널 전체 화면'
 }
 if(!$('#extra').hidden){put('#extra',actual=='source'?sourceScreen():graphScreen());$('#extra').scrollTop=0}
 trees();tableBody();inspector();dockSignature=''
 if(resetCam){center('sch');center('pcb')}else redraw()
}
function pick(id){
 sheetSelection=null;probe=null
 sel=id;if(res.includes(id))sub=id
 if(page!='main'){page='main';view=small?'pcb':'dual';focus=''}
 if(layer!='F.Cu')switchLayer('F.Cu')
 $('#q').value='';hideFloat();refresh(true)
}
function go(v,tab){page=v;focus='';hideFloat();if(page=='main')view=small?'pcb':'dual';if(page=='change')changeCase=tab||(sel=='R5'?'lot':'variant');refresh();$('#other').scrollTop=0}
function setView(k){if(k==='assembly')return openAssembly();if(!['pcb','dual','sch'].includes(k)){probe=null;sheetSelection=null}hideFloat();page='main';focus='';view=k=='dual'&&small?'pcb':k;refresh();if(k==='pcb')pcbHome(!probe);if(k==='sch')sheetHome()}
function maximize(k){hideFloat();if(focus==k||(!focus&&k=='bom'&&view=='bom')){focus='';view=small?(k=='sch'?'sch':'pcb'):'dual'}else focus=k;refresh();if(focus==='pcb')pcbHome(!probe);if(focus==='sch')sheetHome()}
function collapseBom(){if(view=='bom'){view=small?'pcb':'dual';bomClosed=true}else bomClosed=!bomClosed;refresh()}
function showBox(title,html){$('#modalTitle').textContent=title;put('#modalBody',html);if(!modal.open)modal.showModal();modal.scrollTop=0}
function closeBox(){modal.close()}
modal.onclick=e=>{if(e.target==modal)closeBox()}
function flash(t){$('#notice').textContent=t;$('#notice').classList.add('visible');clearTimeout(window.timer);window.timer=setTimeout(()=>$('#notice').classList.remove('visible'),2400)}
function about(){
 showBox('BuildSet　 /　 Workstation',`<p>원본에서 추출한 설계값을 기준으로 계산합니다. 실물 측정과 출하 승인은 별도입니다. 새로고침 시 입력 내용이 지워집니다.</p>
 <p><b>OLIMEX GateMateA1-EVB Rev A</b> · a2b3e41</p>
 <p>기판은 KiCad 원본의 좌표, 패드, 배선, 비아, 저장된 채움 영역을 상면에서 표시합니다. 회로도는 KiCad 원본의 심볼 정의, 프로젝트별 인스턴스와 배선을 직접 해석합니다. PCB 실크는 KiCad CLI 9.0.2의 SVG입니다. PCB 검색은 전체 풋프린트와 연결망을 지원합니다. 회로도·BOM 검증 연동은 U5, R26, R27, UEXT1, U6, R5에 적용됩니다.</p>
 <p>${src('gateAkicad_sch','KiCad 회로도')}　${src('gateAkicad_pcb','PCB')}　${src('gateApdf','발행 도면')}</p>
 <p class=tiny>© OLIMEX Ltd. · <a class=src href="https://github.com/OLIMEX/GateMateA1-EVB" target="_blank" rel="noreferrer">설계 원본 및 고지</a> · CERN-OHL-S v2 / 문서 CC BY-SA 3.0. 시각화용 색상·강조 수정. 제조용 출력에 사용하지 마세요. <a href='./NOTICE.txt' target='_blank' class='src'>출처</a></p>
 <p>휠로 확대·축소, 드래그로 이동, / 키로 부품 검색, Esc로 복귀합니다. 패널 경계선을 끌면 크기가 바뀝니다.</p><div class=actions>${btn('닫기','closeBox()','primary')}</div>`)
}
function graphScreen(){
 const id=focusNet(),d=parts[id],absent=isOff(id),off=absent?'disabled':channel().includes(id)?'warn':'live'
 const node=(a,b,fn,cl='')=>btn(`<b>${a}</b><small>${b}</small>`,fn,cl)
 const line='<i class=edge></i>',empty='<span></span>'
 let g=''
 if(sel=='R5')g=`${node('VDD_CORE','pad 1',"setView('source')")}${line}${node('R5','1.3 Ω',"pick('R5')",'live')}${line}${node('VDD_PLL','pad 2 · 192',"setView('pcb')")}${empty}${empty}<div class=down>↓ 생산 공지</div>${empty}${empty}${empty}${empty}${node(fmt(data.shipping.fix),'출하 이력 확인',"go('change')",'warn')}`
 else if(sel=='U6')g=`${node('U6','별도 검토 대상',"setView('source')",'live')}${line}${node('TXB0108PWR','같은 품번',"setView('source')")}${line}${node('U5','UEXT1 검토로 전환',"pick('U5')")}`
 else g=`${node('U5.'+d.pin,'TXB0108 · '+d.port,"pick('U5')",sel=='U5'?'live':'')}${line}${node(d.net,'Net '+d.n,"setView('pcb')",'live')}${line}${node('UEXT1.'+d.ext,'커넥터',"pick('UEXT1')",sel=='UEXT1'?'live':'')}
 <div class=down>↓ 제조사 규격</div>${empty}<div class=down>${absent?'× 미실장':'↑ 풀업'}</div>${empty}${empty}
 ${heldModel()?node('규격 인용 보류','모델명 대조','modelReview()'):node('TI §7.3.5',(branch(id).operator==='>='?'≥ ':'> ')+fmt(branch(id).threshold),"setView('source')")}<div class="edge off"></div>${node(id,reading(id)[2]+' · '+reading(id)[0],`pick('${id}')`,off)}<div class="edge ${absent?'off':''}"></div>${node('+3V3','저항의 1번 패드',"setView('source')",absent?'disabled':'')}`
 return `<div class="spread title"><div class=row><label>04</label><b>관계 그래프</b></div>${btn('도면으로 돌아가기',"setView('dual')",'flat blue')}</div>
 <div class="spread branch"><div class=row>${res.map(r=>pickButton(r,r+' · '+parts[r].kind,sel!='R5'&&sel!='U6'&&r==id?'on':'')).join('')}</div><span class=small>노드를 눌러 부품이나 근거로 이동</span></div>
 <div class=graph>${g}</div><div class="spread compact"><small>${sel=='R5'?'생산 공지의 해결값은 개별 보드의 측정값과 구분합니다.':sel=='U6'?'품번 관계만 표시합니다. 두 소자 사이의 전기 연결을 뜻하지 않습니다.':absent?'풀업 분기만 제외합니다. U5와 UEXT1 사이의 배선은 유지됩니다.':'위쪽 실선은 신호 배선입니다. 규격은 점선으로 연결했습니다.'}</small>${btn('원문 대조',"setView('source')",'flat blue')}</div>`
}
function handoff(){
 const r=activeReview?.request
 const context=r?'실장 가정 · '+r.variant+' · '+(r.expires_on||'기한 없음')+'\n근거　'+r.evidence+'\n생산 변경 또는 승인 없음\n':''
 return context+`현재 가정　${label()}\n${changeText()}\n남은 저항 경고　${channel().join(', ')||'없음'}\n담당　${owner}\n인계 확인은 생산 승인이 아닙니다.\n${handoffList()}\n메모　${note||'없음'}`+productionHandoff()}
const safe=x=>x.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')
function saveNote(){reviewed=handoff();log.unshift({title:'인계 초안 기록',txt:owner+' · '+label()});tools();otherPage();flash('이 탭에만 기록했습니다. 외부 발송 없음')}
function reviewPage(){
 const tasks=pending()
 return `<section><div class="wideTitle spread"><div><label>REVIEW　/　UEXT1 · REV A</label><h1>조립 사양 검토 및 인계</h1></div>${pill('승인 보류')}</div>
 <div class=casegrid><div class=stack><div class=box><div class=bar>전기 조건 검토 <small>가정 #${revision}</small></div>
 <div class=compact>${pullSummary()}${res.map(id=>`<div class=task>${pill(reading(id)[0],isOff(id)?'quiet':'')}<div><strong>${id} · ${parts[id].net}</strong><small>${reading(id)[1]}</small></div>${btn('근거 확인',`pick('${id}');setView('source')`)}</div>`).join('')}
 <div class=task>${pill(driveText(),state.drive==='push-pull'?'quiet':'')}<div><strong>${mode()} 구동</strong><small>구동 방식은 저항 검토와 독립적입니다.</small></div>${heldModel()?btn('모델명 대조','modelReview()'):src('g3','TI 원문','page=17')}</div></div></div>
 <div class=box><div class=bar>인계 점검 · ${tasks.length}개 <span class=small>확인한 항목도 증빙이 필요합니다.</span></div><div class=compact>
 ${tasks.map((t,i)=>`<div class=task><input type=checkbox id="task${i}" ${audit[i]?'checked':''} onchange="audit[${i}]=this.checked;countTasks()"><div><label for="task${i}" style="font:600 14px inherit;letter-spacing:0;color:#172a40;font-size:14px;cursor:pointer">${t}</label><small>${taskOwner(t)==='생산'?'생산 담당 · 작업 기록 필요':'설계 담당 · 별도 증빙 필요'}</small></div></div>`).join('')}
 <div class="spread call neutral"><b id=counter aria-live=polite></b>　승인 보류</div><div id=handoffGroups></div></div></div></div>
 <div class=stack>${productionReview(lastProduction)}<div class=box><div class=bar>인계 초안</div><div class="compact stack"><small>담당</small><select aria-label="인계 담당" onchange="owner=this.value">${['전기 설계','생산 기술','품질 검토'].map(o=>`<option ${owner==o?'selected':''}>${o}</option>`).join('')}</select><small>검토 메모</small>
 <textarea aria-label="검토 메모" maxlength=500 placeholder="확인할 원문이나 필요한 증빙 입력" oninput="note=this.value">${safe(note)}</textarea>
 ${btn('인계 초안 기록','saveNote()','primary full')}${btn('변경 영향 확인',"go('change')",'full')}<small>현재 탭에서만 유지됩니다. 승인이나 외부 발송은 진행되지 않습니다.</small></div></div>
 ${reviewed?`<div class=box><div class=bar>기록한 인계 내용 · 저장 시점</div><div class="compact small" style="white-space:pre-wrap">${safe(reviewed)}</div></div>`:''}</div></div></section>`
}
function countTasks(){
 if(!$('#counter'))return
 const tasks=pending()
 $('#counter').textContent='인계 확인 '+audit.filter(Boolean).length+' / '+tasks.length
 const remaining=tasks.filter((_,i)=>!audit[i])
 const checked=tasks.filter((_,i)=>audit[i])
 put('#handoffGroups','<b>확인 전　'+remaining.length+'건</b><p>'+safe(remaining.join(' / ')||'인계 점검 완료 · 생산 승인과 별도')+'</p><b>인계 확인　'+checked.length+'건</b><p>'+safe(checked.join(' / ')||'없음')+'</p>')
}
const clamp=(a,x,b)=>Math.min(Math.max(x,a),Math.max(a,b))
for(const grip of all('[data-grip]')){
 let moving=false
 grip.onpointerdown=e=>{moving=true;grip.setPointerCapture(e.pointerId);grip.classList.add('drag');document.body.style.userSelect='none'}
 grip.onpointermove=e=>{
  if(!moving)return
  const r=$('#work').getBoundingClientRect(),v=$('#views').getBoundingClientRect(),t=grip.dataset.grip
  if(t=='left'||t=='right'){
   const room=innerWidth-(t=='left'?$('#inspector'):$('#tree')).offsetWidth-10-615
   layout.style.setProperty('--'+t,clamp(t=='left'?158:256,t=='left'?e.clientX:innerWidth-e.clientX,Math.min(t=='left'?350:480,room))+'px')
  }else if(t=='dual')layout.style.setProperty('--dual',100*clamp(Math.min(245,v.width*.4),e.clientX-v.x,v.width-Math.min(245,v.width*.4)-5)/v.width+'%')
  else $('#work').style.setProperty('--lower',clamp(110,r.bottom-e.clientY,r.height-216)+'px')
 }
 grip.onlostpointercapture=()=>{moving=false;grip.classList.remove('drag');document.body.style.userSelect=''}
}
window.addEventListener('resize',()=>{
 if(!result)return;small=innerWidth<=700
 if(small&&view=='dual')view='pcb'
 if(!small&&view=='pcb'&&innerWidth>700&&window.wasSmall)view='dual'
 window.wasSmall=small;hideFloat();layout.removeAttribute('style');$('#work').removeAttribute('style');refresh()
})
document.addEventListener('keydown',e=>{
 if(!result||modal.open)return
 if(e.key=='Escape'){hideFloat();if(focus)maximize(focus);else if(view!='dual'||page!='main')go('main');$('#q').blur()}
 if(e.target.matches('input,textarea,select'))return
 if(e.key=='/'){e.preventDefault();searchTree()}
})
