// Cross-document verification. Scenarios are separate from the active GateMate review.
const bench=(()=>{
 const modes={channel:'조건부 경로',signal:'신호 추적',dc:'전원 한계',release:'생산 판본',fields:'BOM 표기'}
 const stateByMode={
  channel:{index:0,enabled:'unknown',mounted:'yes'},
  signal:{board:'f11',signal:'D13'},
  dc:{index:0,volts:'1.8',tolerance:'5',io:'1.82',io_tolerance:'0',ripple_mv:'50'},
  release:{variant:'base',bom_rev:'95c6056',pos_rev:'7378ea3'},
  fields:{notation:'R_2k2_0402',dnp:'NO',other:'yes',include:'yes'}
 }
 let kind='channel',runId=0,d,engine,record,loading
 const esc=x=>safe(String(x)).replaceAll('"','&quot;').replaceAll("'",'&#39;')
 const option=(v,name,value)=>'<option value="'+esc(v)+'" '+(String(v)===String(value)?'selected':'')+'>'+esc(name)+'</option>'
 const pickField=(key,name,items)=>'<label>'+name+'<select name="'+key+'">'+Object.entries(items).map(([v,n])=>option(v,n,stateByMode[kind][key])).join('')+'</select></label>'
 const edit=(k,name,numeric=false)=>'<label>'+name+'<input autocomplete=off name="'+k+'" '+(numeric?'inputmode=decimal':'')+' maxlength=128 value="'+esc(stateByMode[kind][k])+'"></label>'
 const source=(s,label,line)=>'<a class="src" target="_blank" rel="noreferrer" href="'+esc(line?s.url.replace(/raw\.githubusercontent\.com\/([^/]+\/[^/]+)\//,'github.com/$1/blob/')+'#L'+line:s.url)+'">'+esc(label)+(line?' · L'+line:'')+' ↗</a>'
 const path=xs=>'<div class=signalPath>'+xs.map(x=>'<code>'+esc(x)+'</code>').join('<i>→</i>')+'</div>'
 const meta=(k,v)=>'<div class=benchPair><span>'+esc(k)+'</span><b>'+esc(v)+'</b></div>'
 const jump=(key,name)=>'<button class="flat blue" data-net="'+esc(key)+'">'+esc(name)+' ↗</button>'
 function controls(){
  const a=stateByMode[kind]
  if(kind==='channel'){
   const [k,start,end,r,x,y,p]=d.channels[a.index]
   return pickField('index','보드와 구간',d.channels.map(([board,a,b])=>d.boards[board].name+' · '+a+' → '+b))+
    pickField('enabled',r+' 채널 '+x+' ↔ '+y,{unknown:'미확인',yes:'도통 · 전기가 통함',no:'차단 · 전기가 통하지 않음'})+
    pickField('mounted',(p||r)+' 실장 상태',{yes:'실장 · 부품 장착',no:'미실장 · 장착 안 함',unknown:'미확인'})+
    '<small>선택한 두 핀 사이의 연결을 가정합니다. 나머지 부품은 장착한 상태이며 실제 동작 전압은 따로 확인하세요.</small>'
  }
  if(kind==='signal'){
   const b=d.boards[a.board]
   return pickField('board','보드 · 개정 고정',Object.fromEntries(Object.entries(d.boards).map(([k,v])=>[k,v.name])))+
    '<label>신호명 검색<input id=netFilter type=search placeholder="신호명 일부 입력" autocomplete=off aria-controls=signalChoices maxlength=256></label>'+
    '<small id=netCount role=status></small>'+
    pickField('signal','신호명',Object.fromEntries(Object.keys(b.nets).sort().map(n=>[n,n])))+
    meta('부품 / 신호',Object.keys(b.parts).length+' / '+Object.keys(b.nets).length)+meta('커밋',b.pcb.url.split('/')[5].slice(0,10))+
    '<small>같은 설계에서 파생된 PCB와 회로도입니다. 참조번호와 값, 같은 부품의 다른 신호를 추적합니다.</small>'
  }
  if(kind==='dc'){
   const spec=d.specs[a.index]
   return pickField('index','데이터시트',d.specs.map(s=>s.name))+
   edit('volts','주전원 V',true)+edit('tolerance','주전원 공차 ±%',true)+
   (spec.params.io_rule?edit('io','입출력 전원 (I/O) V',true)+edit('io_tolerance','입출력 공차 (I/O) ±%',true):edit('ripple_mv','리플 mVpp',true))+
   '<small>공차는 기준 전압에서 달라질 수 있는 범위입니다. 각 전원이 독립적으로 변할 때의 최악 조건을 계산합니다.</small>'
  }
  if(kind==='release'){
   const revisions=Object.fromEntries(Object.keys(d.releases[a.variant]).map((r,i)=>[r,(i?'수정':'이전')+' · '+r]))
   return pickField('variant','MicroDuck Head · 조립 사양',{base:'Base',full:'Full'})+pickField('bom_rev','부품 목록 (BOM)',revisions)+pickField('pos_rev','부품 배치',revisions)+
   '<small>같은 설계의 공개 출력물입니다. 다른 판본 조합은 오류 재현에만 사용합니다.</small>'
  }
  return edit('notation','저항 표기')+edit('dnp','DNP')+edit('other','Do not place')+edit('include','In BOM')+
   '<small>빈 열은 무시합니다. 서로 다른 지시가 있으면 판정을 보류합니다. BOM 제외만으로 미실장을 단정하지 않습니다.</small>'
 }
 function query(){
  const a=stateByMode[kind],index=Number(a.index)
  const tri=v=>v==='unknown'?null:v==='yes'
  if(kind==='channel')return {kind,index,mounted:tri(a.mounted),enabled:tri(a.enabled)}
  if(kind==='dc'){
   function read(k,max=100){
    const text=a[k].trim()
    if(!text)return null
    if(!/^(?:\d+\.?\d{0,5}|\.\d{1,5})$/.test(text)||Number(text)>max)throw Error('입력 범위를 확인하세요. 0~100, 리플은 0~10000, 소수 다섯 자리까지 지원합니다.')
    return Number(text)
   }
   const tol=read('tolerance'),ioTol=read('io_tolerance')
   if(tol==null||(d.specs[index].params.io_rule&&ioTol==null))throw Error('공차를 입력하세요. 공차가 없는 경우 0을 입력하세요.')
   return {kind,index,volts:read('volts'),tolerance:shiftDecimal(tol,-2),io:read('io'),io_tolerance:shiftDecimal(ioTol||0,-2),ripple_mv:read('ripple_mv',10000)}
  }
  if(kind==='fields')return {kind,notation:a.notation,flags:{DNP:a.dnp,'Do not place':a.other,'In BOM':a.include}}
  return {kind,...a}
 }
 function explain(q,r){
  let title,desc,body='',proof='',warning=true
  if(kind==='channel'){
   const [k,a,b,ref,x,y,pull]=d.channels[q.index],board=d.boards[k]
   const net=(ref,pin)=>board.pads[ref].find(p=>p.pin===pin).net
   const start=net(...a.split('.')),end=net(...b.split('.'))
   warning=r.status!=='reachable'
   title=({review:'도통 여부 미확인',blocked:'경로 차단',reachable:pull?'풀업 분기 연결':'신호 경로 연결'})[r.status]
   desc=board.name+' · '+a+' → '+b
   const blocked=[]
   if(q.mounted===false)blocked.push((pull||ref)+' 미실장 · '+(pull||ref)+' 부품이 장착되지 않아 이 경로가 끊깁니다.')
   if(q.enabled===false)blocked.push(ref+' '+x+'번과 '+y+'번 핀 사이 차단 · 두 핀 사이에 전기가 통하지 않습니다.')
   const reason=r.status==='blocked'&&blocked.length?blocked.join(' · '):'연결을 확정할 수 없습니다. 실장 상태와 채널 조건을 확인하세요.'
   body=(r.path.length?path([a,...r.path,b]):'<p>'+esc(reason)+'</p>')+
    meta('입력 신호',start)+meta('채널',ref+'.'+x+' ↔ '+ref+'.'+y)+meta('목표 신호',end)+jump(start,'연결 저항과 다른 신호 추적')
   proof=source(board.pcb,'PCB · '+start,board.netLines[start])+source(board.sch,'회로도 · '+ref,board.partLines[ref])+source(board.pcb,'PCB · '+end,board.netLines[end])
   if(pull)proof+=source(board.sch,pull+' · '+board.parts[pull],board.partLines[pull])
  }else if(kind==='signal'){
   const b=d.boards[q.board],rows=r.rows
   title=rows?.length?'연결 저항 '+rows.length+'개':rows?'직접 연결 저항 없음':'문서 연결 보류'
   const held=Object.values(r.audit).some(v=>v.status==='review')
   warning=!rows||rows.some(([,value])=>!value.trim())||held
   if(held)title=q.swap_ref?'교환 가정 · 채널 추적 보류':'핀 확인 필요 · 채널 추적 보류'
   desc=q.signal+' · '+b.name
   body=(rows||[]).map(([ref,value,nets])=>{
    const pairs=r.channels[ref],audit=r.audit[ref]
    const opposite=new Set((pairs||[]).map(p=>p.net))
    const rest=nets.filter(n=>!opposite.has(n))
    const reasons={conflict:'PCB와 회로도의 신호가 다릅니다.',mapping:'패드와 논리 핀의 대응이 유일하지 않습니다.',ambiguous:'한 핀에 여러 신호가 기록됐습니다.',missing:'PCB 또는 회로도의 연결 기록이 없습니다.'}
    const conflicts=audit.evidence.filter(p=>p.pcb!==p.schematic)
    const mapped=pairs===null?'<p>'+esc(reasons[audit.reason])+' 이 부품의 채널 추적을 보류합니다.</p>'+
     conflicts.map(p=>meta(p.gate+' 핀 '+p.logical+' · 패드 '+p.pad,'회로도 '+p.schematic+' / PCB '+p.pcb)+
      '<div class="row wrap">'+source(b.sch,'회로도 핀',p.pin_line)+source(b.pcb,'PCB 신호',b.netLines[p.pcb])+'</div>').join(''):
     pairs.map(p=>'<small>같은 채널의 반대편 신호</small><div class="row wrap">'+path([q.signal,ref+'.'+p.start,p.gate,ref+'.'+p.end])+jump(p.net,p.net)+'</div>'+
      '<div class="row wrap">'+source(b.sch,'입력 핀',p.line)+source(b.sch,'반대 핀',p.other_line)+'</div>').join('')
    const loops=audit.same_net.map(p=>'<small>같은 신호로 돌아오는 경로 · 다른 신호 수에서 제외</small>'+
     path([q.signal,ref+'.'+p.start,p.gate,ref+'.'+p.end,q.signal])).join('')
    const test=audit.swap&&(!q.swap_ref||audit.simulated)?
     '<div class="row wrap"><button class=flat data-swap="'+(audit.simulated?'':esc(ref))+'">'+
     (audit.simulated?'원본으로 재검증':'핀 교환 실험 · '+esc(audit.swap.join(' ↔ ')))+'</button><small>가정만 변경하며 원본은 보존합니다.</small></div>':''
    return '<section class=netBlock><b>'+esc(ref)+' · '+esc(value.trim()||'값 미확인 · 전기 판정 보류')+'</b>'+
     (audit.simulated?'<p>실험 중 · 라이브러리 패드 '+esc(audit.swap.join(' ↔ '))+' 교환 가정</p>':'')+mapped+loops+
     '<small>부품 전체의 다른 신호 '+nets.length+'개'+(nets.length>rest.length?' · 위 반대편 신호 포함':'')+'</small>'+
     (rest.length?'<div class="row wrap"><small>'+(rest.length<nets.length?'나머지 연결':'부품의 연결')+' '+rest.length+'개</small>'+rest.map(n=>jump(n,n)).join('')+'</div>':'')+test+'</section>'
   }).join('')+'<small>같은 설계의 라이브러리 매핑과 PCB 패드, 회로도 핀을 대조합니다. 실제 실장 여부와 전류는 별도 확인하세요.</small>'
   proof=source(b.pcb,'PCB · '+q.signal,b.netLines[q.signal])+
    (rows||[]).map(([ref])=>source(b.sch,'회로도 · '+ref,b.partLines[ref])+
      '<div class=pinFacts><small>실제 패드별 신호</small><div class="row wrap">'+b.pads[ref].map(p=>source(b.pcb,ref+'.'+p.pin+' · '+p.net,b.netLines[p.net])).join('')+'</div></div>'+
      '<details><summary>회로도 핀 대조 · '+esc(ref)+'</summary>'+r.audit[ref].evidence.map(p=>
       '<div class="row wrap">'+source(b.sch,p.gate+' 핀 '+p.logical+' · '+p.schematic,p.pin_line)+source(b.sch,'원본 매핑',p.line)+source(b.pcb,'패드 '+p.pad+' · '+p.pcb,b.netLines[p.pcb])+'</div>').join('')+'</details>').join('')
  }else if(kind==='dc'){
   const spec=d.specs[q.index],row=spec.source
   warning=r.status!=='within'
   title=({within:'입력한 범위 내',violated:'전기 조건 위반',review:'측정값 확인 필요'})[r.status]
   desc=spec.name+' · 정상 동작 '+row.low+' ~ '+row.high+' V'
   const units={operating:'주전원 여유',io_min_v:'I/O 하한 여유',io_relative_v:'I/O 상한 여유',ripple_mvpp:'리플 여유'}
   const span=q.volts==null?null:portable.voltageSpan(q.volts,q.tolerance)
   const rule=spec.params.io_rule
   const formula=rule?'I/O 상한 = 주전원 최솟값 + '+rule.offset_v+' V'+(span?' = '+Number((span[0]+rule.offset_v).toFixed(12))+' V':''):'리플 상한 '+spec.params.ripple_max_mv+' mVpp'
   body=(span?meta('주전원 범위',span[0]+' ~ '+span[1]+' V'):'')+
    Object.entries(r.margins).map(([k,v])=>{
     const unit=k==='ripple_mvpp'?' mVpp':' V'
     let note=''
     if(k==='io_relative_v'||k==='io_min_v'||k==='ripple_mvpp'){
      const edge=k==='io_min_v'?'하한':'상한'
      note=v===0?' · '+edge+'과 일치':v>0?' · '+edge+'까지 '+v+unit+' 남음':' · '+edge+'보다 '+Math.abs(v)+unit+(k==='io_min_v'?' 낮음':' 높음')
     }
     return meta(units[k],(v>0?'+':'')+v+unit+note)
    }).join('')+
    '<p>'+esc(formula)+'</p><small>추가 제약식은 원문을 보고 등록했습니다. 온도와 부하, 주석 확인 후 적용하세요.</small>'
   const io=row.interface
   const coords=cell=>cell.map(v=>v.toFixed(1)).join(', ')
   proof=source({url:spec.doc.url+'#page='+row.page},'데이터시트 · p.'+row.page)+
    '<small>'+esc(row.section)+' · '+esc(row.header)+'</small>'+
    '<b>주전원</b><code>'+esc(row.quote)+'</code>'+meta('주전원 MAX 좌표 · pt',coords(row.cell))
   if(io)proof+='<b>입출력 전원 (I/O)</b><code>'+esc(io.quote)+'</code>'+
    meta('I/O 허용 범위',io.low+' V ~ '+io.limit+' V')+meta('I/O MAX 좌표 · pt',coords(io.cell))
  }else if(kind==='release'){
   const variant=d.releases[q.variant],bom=variant[q.bom_rev].bom,pos=variant[q.pos_rev].pos
   warning=r.mixed||!!r.issues.length
   title=r.mixed?'판본 혼합 · 출하 보류':r.issues.length?'자료 불일치':'선택 판본 일치'
   desc='MicroDuck · '+q.variant+' / 검토 항목 '+r.issues.length+'개'
   const [old,now]=Object.values(variant)
   for(const [ref,item] of Object.entries(now.bom.rows)){
    const before=old.bom.rows[ref]
    if(!before||before.value===item.value&&before.mpn===item.mpn)continue
    body+=path([ref,before.value,item.value])+meta('선택한 BOM',bom.rows[ref].value)+meta('선택한 배치',pos.rows[ref]?.value||'없음')+meta('BOM 부품번호',bom.rows[ref].mpn)
    proof+=source(bom.source,'BOM · '+ref,bom.rows[ref].line)+source(pos.source,'배치 · '+ref,pos.rows[ref]?.line)
   }
   body+='<small>'+(r.mixed?'서로 다른 버전의 자료가 섞였습니다. 같은 설계 버전과 조립 사양으로 BOM과 배치 파일을 다시 생성해 대조하세요.':'선택한 출력물 기준입니다. 출하 승인을 대신하지 않습니다.')+'</small>'
  }else{
   warning=r.fitted==null||r.ohms==null
   title=warning?'표기 검토 필요':'표기 해석 완료'
   desc='가져오기 전 확인'
   body=meta('실장용 BOM',r.fitted==null?'보류':r.fitted?'포함':'제외')+meta('저항값',r.ohms==null?'보류':r.ohms+' Ω')
   proof=Object.entries(q.flags).map(([k,v])=>meta(k,v||'미기재')).join('')+meta('원래 표기',q.notation)
  }
  return '<div class="benchVerdict '+(warning?'warn':'ok')+'"><small>'+esc(desc)+'</small><h2>'+esc(title)+'</h2></div><div class=benchBody>'+body+'</div><div class=bar>원문 근거</div><div class="benchBody proof">'+proof+'</div>'
 }
 async function calculate(){
  const id=++runId,area=$('#benchResult')
  record=null
  area.textContent='검증 중…'
  try{
   const q=query()
   let r
   if(server){
    const resp=await fetch('/api/workbench',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(q)})
    if(!resp.ok)throw Error('검증 서버에서 입력을 확인할 수 없습니다.')
    r=await resp.json()
   }else r=engine.evaluate(d,q)
   if(id!==runId||!area.isConnected)return
   area.innerHTML=explain(q,r)
   record={input:q,result:r,evidence:area.innerText,links:[...area.querySelectorAll('a')].map(a=>a.href)}
  }catch(e){if(id===runId)area.textContent=e.message||'입력을 확인하세요.'}
 }
 let requested=null
 function openSignal(board,signal){
  requested={board,signal}
  go('deep')
 }
 async function render(){
  const id=++runId
  record=null
  put('#other','<section>설계 자료 준비 중…</section>')
  try{
   loading??=Promise.all([fetch('./workbench.json').then(r=>r.json()),import('./workbench.mjs')])
   ;[d,engine]=await loading
  }catch{loading=null;if(page==='deep')put('#other','<section>자료를 열지 못했습니다. <button onclick="bench.render()">다시 시도</button></section>');return}
  if(page!=='deep'||id!==runId)return
  if(requested){
   const {board,signal}=requested
   requested=null
   if(!Object.hasOwn(d.boards,board)||!Object.hasOwn(d.boards[board].nets,signal)){
    put('#other','<section>해당 보드나 신호가 없습니다. <button onclick="bench.render()">검증 화면 열기</button></section>')
    return
   }
   kind='signal'
   stateByMode.signal={board,signal}
  }
  put('#other','<section id=bench><div class="wideTitle spread wrap"><h1>설계 조건 검증</h1><div class="subtabs wrap">'+Object.entries(modes).map(([k,n])=>'<button data-mode="'+k+'" class="'+(kind===k?'on':'')+'">'+n+'</button>').join('')+'</div></div>'+
   '<div class=benchGrid><div class=stack><div class=box><div class=bar>입력 조건</div><form id=benchForm class="stack benchBody">'+controls()+'<button class=primary>다시 검증</button></form></div><div class="row wrap"><button onclick="openRatings()">PDF 대조</button><button onclick="openImpact()">KiCad 개정 비교</button><button onclick="revisionSeries()">연속 개정 추적</button></div></div>'+
   '<div class=box id=benchResult aria-live=polite></div></div></section>')
  $('#bench').onclick=e=>{
   const el=e.target.closest('button')
   if(!el)return
   if(el.hasAttribute('data-swap')){
    if(el.dataset.swap)stateByMode.signal.swap_ref=el.dataset.swap
    else delete stateByMode.signal.swap_ref
    calculate()
    return
   }
   if(el.dataset.mode||el.dataset.net)delete stateByMode.signal.swap_ref
   if(el.dataset.mode){kind=el.dataset.mode;render()}
   if(el.dataset.net){
    if(kind==='channel')stateByMode.signal.board=d.channels[stateByMode.channel.index][0]
    kind='signal';stateByMode.signal.signal=el.dataset.net;render()
   }
  }
  const form=$('#benchForm')
  if(kind==='signal'){
   const input=form.querySelector('#netFilter'),select=form.elements.signal
   select.id='signalChoices'
   const nets=Object.keys(d.boards[stateByMode.signal.board].nets).sort()
   const count=form.querySelector('#netCount')
   count.textContent='전체 '+nets.length+'개'
   input.onkeydown=e=>{
    if(e.key==='Escape'&&input.value){
     e.preventDefault();e.stopPropagation()
     input.value=''
     input.dispatchEvent(new Event('input',{bubbles:true}))
    }
   }
   input.oninput=e=>{
    e.stopPropagation()
    delete stateByMode.signal.swap_ref
    const term=input.value.trim(),lower=term.toLowerCase()
    const hits=nets.filter(n=>n.toLowerCase().includes(lower))
    const exact=hits.filter(n=>n.toLowerCase()===lower)
    const next=!term?stateByMode.signal.signal:
     hits.includes(term)?term:exact.length===1?exact[0]:hits.length===1?hits[0]:null
    select.replaceChildren(...hits.map(n=>new Option(n,n)))
    select.disabled=!hits.length
    count.textContent=term?'검색 결과 '+hits.length+'개 / 전체 '+nets.length+'개':'전체 '+nets.length+'개'
    if(next!=null){
     select.value=next
     stateByMode.signal.signal=next
     calculate()
    }else{
     select.add(new Option(hits.length?'신호 선택':'검색 결과 없음',''),0)
     select.options[0].disabled=true
     select.selectedIndex=0
     runId++
     record=null
     const status=document.createElement('p')
     status.className='benchBody'
     status.textContent=hits.length?'일치하는 신호가 여러 개입니다. 목록에서 선택하세요.':'일치하는 신호가 없습니다. 검색어를 지우거나 바꿔 주세요.'
     $('#benchResult').replaceChildren(status)
    }
   }
  }
  form.onsubmit=e=>{
   e.preventDefault()
   if(kind==='signal'&&!form.elements.signal.value){form.querySelector('#netFilter').focus();return}
   calculate()
  }
  form.oninput=e=>{
   const {name,value}=e.target
   if(kind==='signal')delete stateByMode.signal.swap_ref
   stateByMode[kind][name]=value
   if(name==='board')stateByMode.signal.signal=Object.keys(d.boards[value].nets).sort()[0]
   if(['board','index','variant'].includes(name)){render().then(()=>$('#benchForm [name='+name+']')?.focus({preventScroll:true}));return}
   calculate()
  }
  calculate()
 }
 function download(name,obj){
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob([JSON.stringify(obj,null,2)],{type:'application/json'}))
  a.download=name+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)
 }
 function save(){if(record)download('BuildSet-'+kind,record);else flash('먼저 검증을 완료하세요.')}
 function study(){openFinalTrial(download)}
 function trialInput(task){
  // Only numeric or predefined options for the assigned engineering task.
  return page==='deep'&&record?.input.kind===task?{...record.input}:null
 }
 return {render,save,study,trialInput,openSignal}
})()

function revisionSeries(){
 showBox('연속 개정 추적',`<form id=seriesForm class=stack>
 <p>동일한 보드와 조립 사양의 KiCad PCB를 오래된 순서로 추가하세요. 2~5개, 각 50 MiB까지 브라우저 안에서 처리합니다.</p>
 <div id=seriesFiles class=stack></div>
 <div class=row><button type=button id=addRevision>판본 추가</button><button class=primary>이력 계산</button></div>
 </form><div id=seriesResult aria-live=polite></div>`)
 const form=$('#seriesForm'),dest=$('#seriesResult'),add=$('#addRevision')
 function insert(){
  const n=form.querySelectorAll('input').length+1
  $('#seriesFiles').insertAdjacentHTML('beforeend','<label>판본 '+n+' <input type=file required accept=".kicad_pcb"></label>')
  add.disabled=n===5;dest.textContent=''
 }
 add.onclick=insert;insert();insert()
 form.onchange=()=>{dest.textContent='판본 변경 · 다시 계산하세요.'}
 form.onsubmit=e=>{
  e.preventDefault()
  const files=[...form.querySelectorAll('input')].map(i=>i.files[0])
  if(files.some(f=>!f||f.size>50*1024*1024)){dest.textContent='파일 크기를 확인하세요.';return}
  const w=new Worker('./series-worker.mjs',{type:'module'})
  for(const el of form.elements)el.disabled=true
  const stop=()=>{
   clearTimeout(timer);w.terminate()
   for(const el of form.elements)el.disabled=false
   add.disabled=files.length===5
   modal.removeEventListener('close',stop)
  }
  const timer=setTimeout(()=>{stop();dest.textContent='시간 초과 · 파일 수를 줄여 주세요.'},120000)
  modal.addEventListener('close',stop)
  dest.textContent='판본별 입력과 연결 경로 비교 중…'
  w.onerror=()=>{stop();dest.textContent='파일 형식을 확인하세요.'}
  w.onmessage=({data:r})=>{
   stop()
   if(r.error){dest.textContent=r.error;return}
   dest.innerHTML='<h3>누적 미결 '+r.pending.length+'건</h3><p>부품별 검사 작업 수입니다. 사용자 DNP 속성은 별도 검토하며 경로 단절은 보류합니다.</p>'+
    r.steps.map(s=>'<div class="compact box"><b>판본 '+(s.revision-1)+' → '+s.revision+'</b><p>신규 변경 영향 '+s.changed+'건 · 경로 보류 '+s.unlinked+'개 · 누적 미결 '+s.pending+'건</p><small>사용자 DNP 변경 '+s.notes.length+'개　'+safe(s.notes.slice(0,20).join(', '))+'</small></div>').join('')+
    '<button id=downloadSeries>미결 목록과 판본 해시 저장</button>'
   $('#downloadSeries').onclick=()=>{const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(r,null,2)],{type:'application/json'}));a.download='BuildSet-series.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)}
  }
  w.postMessage(files)
 }
}

// Keep voluntary answers in this tab until the participant downloads them.
const finalStudy={person:null,answers:[],started:null,clicks:0,draft:{},commit:null}
const tasks={
 channel:'SparkFun BME280의 U1.P$4 → SJ1.2 구간을 확인하세요. SJ1의 1·2번은 도통하고 해당 저항은 미실장입니다. 경로 판정과 원인이 되는 부품 번호를 적으세요.',
 signal:'Grand Central 보드에서 TXLED 신호를 선택하세요. 저항 번호, 같은 채널의 반대편 신호, 부품 전체의 다른 신호 수를 적으세요.',
 dc:'LIS3DH의 주전원은 1.8 V ±5%이고 I/O는 1.81 V ±0%입니다. 위반 여부와 I/O 상한 여유, 그 근거를 적으세요.',
 release:'MicroDuck Full의 이전 BOM과 수정 배치를 선택하세요. 값이 달라진 부품, 두 파일의 값과 출하 전 확인할 조치를 적으세요.'
}
document.addEventListener('pointerdown',e=>{
 if(finalStudy.started!==null&&!modal.open&&e.isTrusted)finalStudy.clicks++
},true)
async function studyVersion(){
 try{
  const r=await fetch(server?'/api/health':'./version.json',{cache:'no-store',signal:AbortSignal.timeout(5000)})
  const {commit}=await r.json()
  if(/^[a-f0-9]{40}$/.test(commit))return commit
 }catch{}
 return 'unverified'
}
function openFinalTrial(download){
 const s=finalStudy
 if(!s.person){
  s.version??=studyVersion()
  showBox('사용자 재검증',`<form class=stack id=finalTrial><p>새 과제 4개를 혼자 진행합니다. 시작부터 답변 저장까지의 시간, 검증 화면 클릭 수, 마지막으로 확인한 과제의 입력 조건, 버전, 답변, 도움 여부와 난이도를 기록합니다.</p>
  <p>이 탭에만 보관하며 전송하지 않습니다. 새로고침하거나 탭을 닫으면 기록이 사라집니다. 완료 후 JSON을 저장해 진행자에게 직접 전달하세요. 이름, 연락처, 회사 정보는 적지 마세요.</p>
  <label>참여자 코드<select required name=person><option value="">선택</option><option>P01</option><option>P02</option></select></label>
  <label>PCB 경험<select required name=experience><option value="">선택</option><option value="yes">있음</option><option value="no">없음</option></select></label>
  <button class=primary>동의하고 과제 보기</button></form>`)
  $('#finalTrial').onsubmit=async e=>{
   e.preventDefault()
   const form=e.target
   form.querySelector('button').disabled=true
   const commit=await s.version
   if(!modal.open||!form.isConnected)return
   Object.assign(s,Object.fromEntries(new FormData(form)),{commit})
   s.order=Object.keys(tasks)
   if(s.person==='P02')s.order.reverse()
   openFinalTrial(download)
  }
  return
 }
 if(s.answers.length===s.order.length){
  showBox('평가 완료','<div class=stack><p>4건을 기록했습니다. 파일을 저장해 진행자에게 전달하세요.</p><button class=primary id=saveFinal>평가 JSON 저장</button></div>')
  $('#saveFinal').onclick=()=>download('BuildSet-v2-'+s.person,{schema:'buildset-final-v2',commit:s.commit,participant:s.person,experience:s.experience,answers:s.answers})
  return
 }
 const key=s.order[s.answers.length]
 const text=tasks[key]
 if(s.started===null){
  showBox('과제 '+(s.answers.length+1)+' / 4','<div class=stack><p>'+text+'</p><p>상단 <b>답변 기록</b>에서 문제를 다시 읽고 답변할 수 있습니다. 답변 작성과 원문 확인도 시간에 포함됩니다.</p><small>버전 '+(s.commit==='unverified'?'미확인 · 판본 비교 제외':s.commit.slice(0,8))+'</small><button id=startFinal class=primary>과제 시작</button></div>')
  $('#startFinal').onclick=()=>{s.started=performance.now();s.clicks=0;closeBox();go('deep')}
  return
 }
 const input=bench.trialInput(key)
 showBox('답변 기록 · '+(s.answers.length+1)+' / 4',`<form class=stack id=finalTrial><p>${text}</p>
 <small>${input?'현재 화면의 입력 조건을 함께 저장합니다.':'현재 과제의 검증 결과가 없습니다. 해당 화면에서 다시 확인하거나 일부 완료로 기록하세요.'}</small>
 <label>수행 결과<select name=outcome required><option value="">선택</option><option value=done>완료</option><option value=partial>일부 완료</option><option value=failed>수행하지 못함</option></select></label>
 <label>판정과 원문 근거 또는 어려웠던 점<textarea name=answer required maxlength=600 rows=3></textarea></label>
 <label>수행 중 도움<select name=assisted required><option value="">선택</option><option value=no>혼자 수행</option><option value=yes>도움 받음</option></select></label>
 <label>난이도 · 1 쉬움, 5 어려움<select name=difficulty required><option value="">선택</option>${[1,2,3,4,5].map(x=>'<option>'+x+'</option>').join('')}</select></label>
 <small id=answerHint role=status>검토를 계속해도 초안은 이 탭에 남습니다.</small>
 <div class=row><button type=button onclick="closeBox()">검토 계속</button><button class=primary>답변 저장</button></div></form>`)
 const form=$('#finalTrial')
 for(const [k,v] of Object.entries(s.draft))form.elements.namedItem(k).value=v
 form.oninput=()=>{s.draft=Object.fromEntries(new FormData(form))}
 form.onsubmit=e=>{
  e.preventDefault()
  const values=Object.fromEntries(new FormData(form))
  if(!values.answer.trim()){$('#answerHint').textContent='공백 외에 답변을 작성하세요.';return}
  if(values.outcome==='done'&&!input){$('#answerHint').textContent='검토 계속을 누르고 해당 과제 화면에서 검증 결과를 확인하세요.';return}
  s.answers.push({...values,input,task:key,elapsed_ms:Math.round(performance.now()-s.started),clicks:s.clicks})
  s.started=null
  s.draft={}
  tools()
  openFinalTrial(download)
 }
}
