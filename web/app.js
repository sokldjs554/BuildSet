let portable,fixture,data,engine,state,last,result,initial,server=false,cache=new Map()
const statusText={conflict:'조건 충돌',excluded:'검사 제외',within:'범위 내',unknown:'미확인'}
const channel=()=>result.conflicts
const pending=()=>result.todo
const isOff=id=>state.mount[id]==='off'
const mountText=(id,s=state)=>({on:'실장',off:'미실장',unknown:'미상'}[s.mount[id]||'unknown'])
const mode=(s=state)=>({'open-drain':'오픈드레인','push-pull':'푸시풀',unknown:'방식 미상'})[s.drive]
const label=(s=state)=>res.map(id=>id+' '+mountText(id,s)).join(' · ')+' / '+mode(s)
const branch=id=>result.results['pull/'+id]
const heldModel=()=>result.applicability?.status==='review'
const driveText=()=>heldModel()?'모델명과 문서 판본을 확인하세요.':({discouraged:'오픈드레인 사용 비권장',unknown:'구동 방식이 확인되지 않았습니다.',excluded:'푸시풀 가정 · 오픈드레인 경고 제외'})[result.results.mode.status]
const fmt=v=>v==null?'값 미상':v>=1000?v/1000+' kΩ':v+' Ω'
const valueText=id=>fmt(branch(id).value)
function reading(id=sel){
 const d=parts[id]
 if(id===data.scope.filter)return ['이력 확인','출하 범위를 확인하세요',d.mpn,'Rev A 설계값','제조사 수정 공지 '+fmt(data.shipping.fix),'개별 보드의 실장 기록 필요']
 if(id===data.scope.sibling)return ['다른 경로','선택한 신호의 검사 범위 밖입니다','별도 넷',d.mpn,'동일 품번만으로 판정하지 않습니다.','구동 조건 확인 필요']
 const items=(res.includes(id)?[id]:res).map(branch)
 const bad=items.filter(r=>r.status==='conflict'),active=items.filter(r=>r.status!=='excluded')
 const r=bad[0]||active[0]||items[0],status=bad.length?'conflict':!active.length?'excluded':active.some(a=>a.status==='unknown')?'unknown':'within'
 if(heldModel()&&active.length)return ['미확인','규격 인용 보류',valueText(r.ref),r.ref+' · '+parts[r.ref].net,'모델명·풋프린트·문서 판본 확인 필요',driveText()]
 const title={conflict:bad.map(x=>parts[x.ref].kind).join(' · ')+' 풀업이 허용 조건을 벗어납니다',excluded:(items.length>1?'두 저항':id)+' 미실장으로 검사를 제외했습니다',within:r.operator==='>='?'저항값이 하한 이상입니다':'저항값이 하한을 초과합니다',unknown:'연결 또는 값 확인 필요'}[status]
 const message=status==='excluded'?(channel().length?channel().join(' · ')+' 충돌은 남아 있습니다.':'외부 모듈의 풀업은 별도 확인합니다.'):'데이터시트 기준 '+fmt(r.threshold)+(r.operator==='>='?' 이상 · ':' 초과 · ')+(r.fitted==='unknown'?'실장 미확인':'입력 가정')
 return [statusText[status],title,status==='excluded'?'미실장':valueText(r.ref),r.ref+' · '+parts[r.ref].net+(state.ohms[r.ref]!==undefined?' 수정값':' 설계값'),message,driveText()]
}
function modelReview(){
 const ref=data.scope.driver,design=data.parts[ref].board.value
 showBox('모델명 대조 · '+ref,`<form id=modelForm class=stack>
  <p>PCB 모델명만 바꿔 같은 규격을 인용할 수 있는지 확인합니다. 원본과 현재 조립 조건은 유지됩니다.</p>
  <label>시험 모델명　<input name=model maxlength=128 autocomplete=off spellcheck=false></label>
  <div class=row><button type=button id=modelExample>미등록 예시</button><button type=button id=modelRestore>원본 표기</button></div>
  <button class=primary>인용 조건 확인</button></form>
  <div class=paper id=modelResult aria-live=polite></div>
  <small>표기 양끝의 공백만 무시합니다. 규격 인용 여부와 부품 사용 승인은 별도로 판단합니다.</small>`)
 const form=$('#modelForm'),input=form.elements.model,out=$('#modelResult')
 const compare=()=>{
  const copy=structuredClone(data)
  copy.parts[ref].board.value=input.value
  const trial=engine.resolveDevice(copy)
  const reasons={unregistered_pcb_label:'등록된 PCB 표기와 일치하지 않습니다.',unregistered_schematic_label:'회로도 표기를 확인하세요.',unregistered_document:'검토된 문서 판본과 페이지를 확인하세요.',ambiguous_document:'같은 문서에 적용 후보가 여러 개입니다.',unverified_footprint:'검토된 풋프린트와 일치하지 않습니다.'}
  const matched=trial.status==='matched'
  const title=document.createElement('h3'),msg=document.createElement('p')
  title.textContent=matched?'등록 표기 일치':'규격 인용 보류'
  msg.textContent=matched?[trial.manufacturer,trial.revision,trial.page+'쪽',trial.device].join(' · '):reasons[trial.reason]||'모델과 문서의 적용 범위를 확인하세요.'
  out.replaceChildren(title,msg)
  if(matched){
   const p=document.createElement('small')
   p.textContent='적용 전 신호 경로와 실장 여부를 확인하세요.'
   out.append(p)
  }
 }
 form.onsubmit=e=>{e.preventDefault();compare()}
 input.oninput=()=>{out.textContent='입력 변경 · 다시 확인하세요.'}
 $('#modelExample').onclick=()=>{input.value=data.scope.device+'0';compare()}
 $('#modelRestore').onclick=()=>{input.value=design;compare()}
 $('#modelRestore').click()
}
function sourceScreen(){
 const {symbol:s,board:b}=data.parts[sel]
 const r=branch(sel),detail=r?.paths[0],quote=r?.quote??data.scope.source.rows[0]?.quote
 const checkModel=btn('모델명 대조','modelReview()')
 return `<div class="spread title"><b>원문 대조 · ${sel}</b>${btn('도면 복귀',"setView('dual')")}</div>
 <div class="split compact"><div class=paper><label>OLIMEX　 /　 REV A</label><h3>${sel} · ${b.value}</h3>
 ${info('표기 → 인스턴스',s.ref+' → '+sel)}${info('심볼 UUID',s.uuid.slice(0,12)+'…')}
 ${info('신호',detail?.net||parts[sel].net)}${detail?info('핀','U5.'+detail.driver.pin+' ↔ UEXT1.'+detail.connector.pin):''}
 <p>${sourceRef(sel,true)}　${sourceRef()}</p></div><div class=paper>${sel===data.scope.filter?`<label>OLIMEX / 생산 공지</label><h3>${data.shipping.before} 이전 출하분</h3><p>수정값 ${fmt(data.shipping.fix)}</p>${src('gateAtxt','공지 원문')}`:heldModel()?`<h3>규격 인용 보류</h3><p>모델 표기와 데이터시트 판본을 확인하세요.</p>${checkModel}`:`<label>TI　/　SCES643L　·　P.17</label><h3>TXB0108 · §7.3.5</h3><p class=quote><mark>${quote}</mark></p><p>${reading()[1]} · ${reading()[2]}</p><p>${reading()[5]}</p>${src('g3','제조사 PDF · 17쪽','page=17')} ${r?btn('저항 조건 대조','openResistance()'):''} ${sel===data.scope.sibling?'':checkModel}`}</div></div>`
}
async function compute(s,before){
 if(!server)return portable.evaluate(data,s,before===null?new Map():cache)
 const resp=await fetch('/api/check',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({state:s,before})})
 if(!resp.ok)throw Error('검증 요청 실패 · 입력값 확인')
 return resp.json()
}
function conditions(){
 draft=structuredClone(state)
 const opt=(v,n,c)=>`<option value="${v}" ${v===c?'selected':''}>${n}</option>`
 showBox('조립 조건 검토',`<form id="edit"><p>저항값은 Ω 단위입니다. 실장 미상일 때는 설계 위험을 표시합니다.</p>
 ${res.map(id=>`<div class="line spread"><b>${id} · ${parts[id].kind}</b><div class=row><input aria-label="${id} Ω" type=number min=0 max=1000000000 step=any required value="${branch(id).value}" name="${id}"><select aria-label="${id} 실장" name=m${id}>${['unknown','on','off'].map(k=>opt(k,({on:'실장 · 장착',off:'미실장 · 장착 안 함',unknown:'미상 · 확인 필요'})[k],state.mount[id]||'unknown')).join('')}</select></div></div>`).join('')}
 <div class="line spread">구동 방식<select name=drive>${['unknown','open-drain','push-pull'].map(k=>opt(k,mode({drive:k}),state.drive)).join('')}</select></div>
 <details class=helpFold><summary>풀업 저항과 구동 방식 알아보기</summary>${busTerms()}</details><div class="paper" id=delta></div>${server?reviewFields():''}<div class="actions"><button type=button onclick="closeBox()">취소</button><button class=primary>적용 및 재검증</button></div></form>`)
 const form=$('#edit')
 form.oninput=()=>{
  const f=new FormData(form);draft.drive=f.get('drive')
  for(const id of res){
   draft.mount[id]=f.get('m'+id)
   const v=Number(f.get(id))
   if(v===engine.resistance(data.parts[id].board.value))delete draft.ohms[id]
   else draft.ohms[id]=v
  }
  if(server){
   const fields=$('#assumption')
   fields.hidden=fields.disabled=!reviewEvents().length
  }
  // Local preview reads only pull-up results. applyState retains the full draft.
  const check=engine.validate(data,{...draft,tolerance:0})
  const diff=pullComparison(check,true).map(({id,a,b,outcome})=>info(id+' · '+outcome,statusText[a.status]+' → '+statusText[b.status])).join('')
  put('#delta',diff+info('저항 충돌',channel().length+'건 → '+check.conflicts.length+'건')+info('남은 경고',check.conflicts.join(' · ')||'없음')+info('구동',mode(draft))+'<p>'+check.todo.join(' / ')+'</p>')
 }
 if(server&&activeReview){
  form.elements.variant.value=activeReview.request.variant
  form.elements.variant.readOnly=true
  form.elements.expiry.value=activeReview.request.expires_on||''
 }
 form.oninput()
 form.onsubmit=e=>{e.preventDefault();submitConditions(form)}
}
let busy=false
// Move the decimal point without introducing a second binary rounding at a limit.
function shiftDecimal(value,places){
 const [digits,exp=0]=String(value).split('e')
 return Number(digits+'e'+(Number(exp)+places))
}
function applyPower(form){
 const supply=form.elements.volts.valueAsNumber
 const tolerance=shiftDecimal(form.elements.percent.valueAsNumber,-2)
 return applyState({...state,supply,tolerance},'전압 변경 · '+supply+' V ±'+shiftDecimal(tolerance,2)+'%')
}
async function applyState(s,reason='검토 조건 변경',action=null){
 if(busy)return
 busy=true
 try{
  const response=action?await reviewCall(action):null
  const record=response?.record
  if(record)s=record.snapshot
  const computed=response?.result??await compute(s,state)
  if(record)activeReview=record
  else if(reason==='기준 복원'||reason==='조건 복원')activeReview=null
  else if(activeReview&&!activeReview.request.events.some(e=>s.mount[e.key]===activeReview.snapshot.mount[e.key]))activeReview=null
  rememberPulls(result,computed)
  last=state;state=s;result=computed;revision++
  log.unshift({title:reason,txt:label()+' · '+result.ran.join(', '),record,snapshot:activeReview?null:structuredClone(state)})
  audit=[];reviewed='';closeBox();refresh()
  if(innerWidth<=940&&page==='main'&&!focus)layout.classList.add('rightOpen')
  const powerChanged=state.supply!==last.supply||(state.tolerance??0)!==(last.tolerance??0)
  const summary=powerChanged?'전압 충돌 '+supplyRows().filter(x=>x.status==='conflict').length+'곳':'저항 충돌 '+channel().length+'건'
  flash(action?.endpoint==='replay'?'판정 및 근거 일치 · 실장 가정 재현':'재계산 '+result.ran.length+'건 · '+summary)
 }catch(e){
  if(modal.open&&$('#reviewError'))$('#reviewError').textContent=e.message
  else flash(e.message)
 }finally{busy=false}
}
let activeReview=null
function reviewFields(){
 return `<fieldset id=assumption hidden disabled><legend>실장 가정 · 생산 변경 없음</legend>
  <div class="row wrap"><label>적용 사양<input name=variant maxlength=120 placeholder="생산 사양 또는 로트" required></label>
  <label>유효 기한 · UTC (선택)<input type=date name=expiry></label></div>
  <label>검토 근거<input name=evidence maxlength=1000 required placeholder="요청 번호 또는 변경을 가정한 이유"></label>
  <small>저항값과 구동 방식은 검토 기준에 포함됩니다. 원본 설계와 생산 지시는 유지됩니다.</small>
 </fieldset><div id=reviewError role=alert></div>`
}
function reviewEvents(){
 return res.filter(id=>draft.mount[id]!== (state.mount[id]??'unknown')).map(key=>({kind:'assumption',field:'mount',key,value:draft.mount[key]}))
}
function submitConditions(form){
 const events=reviewEvents()
 if(!server||!events.length)return applyState(draft)
 const before=structuredClone(draft)
 for(const id of res)before.mount[id]=state.mount[id]??'unknown'
 const request={project:data.project,variant:form.elements.variant.value.trim(),evidence:form.elements.evidence.value.trim(),expires_on:form.elements.expiry.value||null,before,events}
 return applyState(null,'실장 가정',{endpoint:'apply',request})
}

async function reviewCall(action){
 const resp=await fetch('/api/reviews/'+action.endpoint,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(action.request)})
 const payload=await resp.json()
 if(!resp.ok){
  const msg={expired:'기한이 만료되어 재검토가 필요합니다.',project_mismatch:'현재 설계 판본과 다릅니다.',variant_mismatch:'기록에 지정한 사양과 일치하지 않습니다.',record_mismatch:'기록 내용이 변경되었습니다.',basis_mismatch:'원본 또는 규칙 버전이 달라 재검토가 필요합니다.',verdict_mismatch:'기존 판정 또는 근거와 일치하지 않습니다.'}
  throw Error(msg[payload.detail]||'검토 기록 형식과 입력값을 확인하세요.')
 }
 return payload
}
function replayReview(record,variant){
 return applyState(null,'실장 가정 재현',{endpoint:'replay',request:{variant,record}})
}
function saveReview(i){
 const record=log[i].record
 const url=URL.createObjectURL(new Blob([JSON.stringify(record,null,2)],{type:'application/json'}))
 const a=document.createElement('a')
 a.href=url;a.download='BuildSet-review-'+record.checksum.slice(0,12)+'.json';a.click()
 setTimeout(()=>URL.revokeObjectURL(url),1000)
}
function historyEntry(item,i){
 const record=item.record
 let controls=item.snapshot?btn('이 조건 복원',`applyState(structuredClone(log[${i}].snapshot),'조건 복원')`):''
 if(record){
  const r=record.request
  const cursor=structuredClone(r.before)
  const steps=r.events.map(e=>{
   const previous=mountText(e.key,cursor)
   cursor.mount[e.key]=e.value
   return e.key+' '+previous+' → '+mountText(e.key,cursor)
  }).join(' · ')
  controls=`<p>실장 가정 · ${safe(r.variant)} · ${safe(r.expires_on||'기한 없음')}</p>
   <p>${safe(steps)}<br>근거　${safe(r.evidence)}</p>
   <small>원본 ${record.basis.facts.slice(0,10)} · 규칙 ${record.basis.rules.slice(0,10)} · 판정 ${record.verdict.slice(0,10)}</small>
   <div class="row wrap">${btn('기록 재실행',`replayReview(log[${i}].record,log[${i}].record.request.variant)`,'primary')}${btn('JSON 저장',`saveReview(${i})`)}</div>`
 }
 return `<div class=timeline><b>${safe(item.title)}</b><p>${safe(item.txt)}</p>${controls}</div>`
}
function historyBox(){
 const io=server?`<form id=replayForm class=stack>
  <small>실장 가정 기록을 불러오면 저장한 조건으로 다시 계산합니다. 재현에 성공할 때만 작업 화면에 반영됩니다.</small>
  <input name=file type=file required accept=".json" aria-label="검토 기록 파일">
  <div class="row wrap"><input name=variant required maxlength=120 placeholder="기록의 적용 사양" aria-label="재현할 사양"><button class=primary>파일 재실행</button></div>
  </form><div id=reviewError role=alert></div>`:''
 showBox('검토 이력',io+'<p>이 탭의 기록입니다. 새로고침하면 초기화됩니다.</p>'+log.map(historyEntry).join('')+btn('설계 기준 복원',"applyState(structuredClone(initial),'기준 복원')"))
 if(server)$('#replayForm').onsubmit=async e=>{
  e.preventDefault()
  const f=e.target.elements,file=f.file.files[0],variant=f.variant.value.trim()
  try{
   if(file.size>256*1024)throw Error()
   const record=JSON.parse(await file.text())
   if(e.target.isConnected)await replayReview(record,variant)
  }catch{$('#reviewError').textContent='256 KiB 이하의 검토 기록 JSON을 선택하세요.'}
 }
}
function resetAll(){location.reload()}
function citation(k,name,line=''){
 let u=data.sources[k].url
 if(line)u=u.replace(/raw\.githubusercontent\.com\/([^/]+\/[^/]+)\//,'github.com/$1/blob/')+'#'+line
 return `<a class=src target=_blank rel=noreferrer href="${u}">${name} ↗</a>`
}
function supplyRows(){
 return Object.keys(data.voltage.pins).sort().map(id=>result.results['supply/'+id])
}
function otherPage(){
 tools()
 if(page==='deep')return bench.render()
 if(page==='review'){put('#other',reviewPage());countTasks();return}
 const v=data.voltage,r=result.results
 const tabs={variant:'UEXT 조립 조건',power:'Artix 전압',lot:'R5 출하 이력',pcb:'C26 기판 개정',production:'생산 대조'}
 const table=(heads,rows)=>`<table class=changes><thead><tr>${heads.map(x=>'<th>'+x+'</th>').join('')}</tr></thead><tbody>${rows.map(row=>'<tr>'+row.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')}</tbody></table>`
 let body='',tasks=[],links='',actions=''
 if(changeCase==='variant'){
  body=pullTable()
  tasks=pending()
  links=res.map(k=>sourceRef(k)).join('　')
  actions=btn('조건 변경','conditions()','primary')+btn('검토서 열기',"go('review')")
 }else if(changeCase==='power'){
  const rows=supplyRows()
  body=`<div class=compact><b>${v.previous} → ${v.mpn}</b><p>${v.rail} · 설계 주석 ${v.nominal} V · 개별 측정값 미확인</p></div>`+table(['참조','공급 넷','동작 여유','절대최대 여유'],rows.map(x=>[citation('z2',x.ref,'L'+x.pin.line),x.pin.net,...['operating','absolute'].map(k=>{const t=x.margins.find(a=>a.kind===k);return Number.isFinite(t?.margin)?pill(t.margin+' V',t.margin<0?'':'ok'):'미상'})]))+`<div class=compact>${v.source.rows.map(l=>'<p>'+l.quote+'</p>').join('')}</div>`
  const exceeded=k=>rows.some(x=>x.margins.some(m=>m.kind===k&&m.margin<0))
  const verdict=exceeded('absolute')?'절대최대 정격 위반 · 대체 보류':exceeded('operating')?'정상 동작 범위 이탈 · 대체 보류':rows.some(x=>x.status==='unknown')?'정격 근거 부족':'전압 범위 충족 · 추가 조건 확인 필요'
  body=voltagePanel(rows,verdict)+body
  const event=result.voltage_event
  const summary=event?`전압 충돌 사건 ${event.events}건 · 영향 ${event.conflicts.length}/${event.sites}곳${event.unknown.length?' · 미확인 '+event.unknown.length+'곳':''}`:'충돌 '+rows.filter(x=>x.status==='conflict').length+'개 위치'
  tasks=[summary,'동작 주파수와 정격 적용 조건 확인','발주 BOM과 실장값 확인','I/O 뱅크와 과도 전압 별도 확인']
  actions=`<form class="row wrap" oninput="document.getElementById('voltagePending').hidden=false" onsubmit="event.preventDefault();applyPower(this)"><label>VCC <input aria-label="VCC" required name=volts step=any type=number min=0 max=30 value="${state.supply}"> V</label>
   <label>공차 ± <input aria-label="공차 %" required name=percent step=any type=number min=0 max=100 value="${shiftDecimal(state.tolerance??0,2)}"> %</label>
   <button class=primary>전압 재검증</button></form>`
  actions+='<span id=voltagePending role=status hidden>입력이 변경됐습니다. 아래 판정은 재검증 전 값입니다.</span><small>예시　공급 전압 1.8 V · 공차 5%는 1.710 ~ 1.890 V입니다. 백분율은 5로 입력하세요.</small>'+voltageEvidence()
  body='<div class="compact row wrap voltageInputs">'+actions+'</div>'+body
  actions=''
  links=[citation('z7','전원 주석','L'+v.annotation),citation('z7','출력 라벨','L'+v.label),citation('z8','변경 패치')].join('　')
 }else if(changeCase==='lot'){
  const sh=data.shipping
  body=table(['판본','설계값','적용 범위'],[['A',data.parts[sh.target].board.value,sh.before+' 이전 출하 · 수정 '+fmt(sh.fix)],['B',sh.B.value,'공지 범위 외'],['C',sh.C.value,'공지 범위 외']])
  tasks=[{affected:'공지 범위에 해당',later:'수정 이후 출하',unknown:'출하일 미상',outside:'판본 범위 외'}[r.lot.status],'일련번호별 실제 장착값 확인']
  actions=`<label>Rev A 출하일　<input type=date value="${state.lot}" onchange="applyState({...state,lot:this.value},'출하일 변경')"></label>`
  links=[citation('gateAtxt','공지'),citation('gateBcsv','Rev B','L'+sh.B.line),citation('gateCkicad_pcb','Rev C','L'+sh.C.start)].join('　')
 }else if(changeCase==='pcb'){
  const [a,b]=data.revision
  body=table(['bonanzaDisplay · '+a.ref,'이전','현재'],['package','at','mpn','layer','value'].map(k=>[k,a[k]||'미기재',b[k]||'미기재']))
  tasks=r.fab.outputs.map(t=>t+' 검토')
  links=citation('gg2pcb','이전 PCB','L'+a.start)+'　'+citation('gfixpcb','수정 PCB','L'+b.start)
  actions='좌표 단위 mm · 회전 ° · 제조 파일 재발행 증빙 필요'
  {
   const report=r.fab.impact,change=report.rows[0]
   body+=`<div class=compact><b>재계산 ${change.ran.length} / ${report.counts.full}건 · ${impactList(change.ran)}</b>
    <p>재사용　${impactList(change.reused)}　 /　${report.matches_full?'전체 검사와 근거 일치':'불일치 · 검토 필요'}</p>
    <p>전기 검사는 부품값, 핀별 넷 연결, 미실장 표시를 비교합니다. 정격과 대체 적합성은 별도 검토가 필요합니다.</p></div>`
   if(change.checks.bom.missing.includes('mpn'))tasks.unshift('수정 판본의 제조사 부품번호 미기재')
   actions=btn('기판 파일 두 개 비교','openImpact()','primary')+' '+actions
  }
 }else{
  const rows=data.production_pairs.map(({bom,placement,origin})=>{
   const a=r['production/'+bom]
   const count=a.source_count
   const delta=a.issues?.filter(i=>['value','package'].includes(i.reason)).length||0
   return [safe(origin)+'<br>'+citation(bom,'BOM')+' · '+citation(placement,'배치'),a.count+' / '+a.placed,'누락 '+a.missing.length+' · 초과 '+a.extra.length+(delta?' · 표기 차이 '+delta:''),count==null?'원천 미확인':'원천 '+count+'건']
  })
  body=table(['MicroDuck','실장 대상 / 배치','차이','계보'],rows)+table(['ESP32-PoE','원본 행','실장 규칙'],data.variants.map((a,i)=>[citation(a.doc,['WROOM','WROVER'][i],'page='+a.page),a.row,r.options[i]==='excluded'?'NA · 제외':'실장']))+table(['Libelle','설계값','BOM 비교'],data.identity.slice(0,2).map((a,i)=>[citation(a.doc,a.ref,'L'+a.line),a.value,{outside:'다른 보드',match:'일치',disagree:'불일치'}[r.scope[i]]]))
  tasks=['MicroDuck 파생 파일의 독립성 확인','NA 표기는 이 BOM에만 적용','Libelle 보드 범위 분리']
  links=citation('dexport','공통 실장 조건 · 생성기 37–58행','L37-L58')+'　'+citation('flLibelle_BOM','Libelle BOM')
  {
   actions=btn('BOM·배치 CSV 대조','openProduction()','primary')+'<small>원천 수와 파일 간 차이를 별도로 검사합니다.</small>'
   const examples=`<details id=examples ${lastProduction?'':'open'}><summary>기본 사례 · 공개 설계 자료</summary>
    <p>아래 사례는 내 CSV 결과와 별개입니다. 파일을 대조해도 이 표는 바뀌지 않습니다.</p>${body}<div class=compact>${links}</div></details>`
   const title=lastProduction?(practiceFiles?'연습용 CSV 결과 · 합성 자료':'업로드한 CSV 결과'):'내 파일 대조'
   body=`<section class=ownCsv><div class="compact row wrap"><b>${title}</b>${actions}</div>
    <details class=helpFold><summary>DNP와 파일 원천 알아보기</summary>${productionTerms()}</details>
    ${productionSummary()}</section>${examples}`
   links=''
   if(lastProduction)tasks=lastProduction.status==='review'?['사양서와 실제 실장 지시 확인','원문 대조 후 재발행할 자료 결정']:['비교하지 않은 좌표와 회전 별도 확인']
   actions=''
   if(lastProduction?.status==='review')tasks.unshift('별도 CSV 대조 · 미결 항목 확인')
  }
 }
 put('.project',({power:'Antmicro · Artix DC-SCM',pcb:'bonanzaDisplay',production:'생산 자료'})[changeCase]||'GateMateA1-EVB')
 $('#overall').textContent=changeCase==='variant'?'저항 충돌 '+channel().length:'생산 확인 보류'
 put('#other',`<section><div class="wideTitle spread"><h1>변경 영향 분석</h1><div class="subtabs wrap">${Object.entries(tabs).map(([k,n])=>btn(n,`changeCase='${k}';otherPage()`,k===changeCase?'on':'')).join('')}</div></div>
 <div class=casegrid><div class=stack><div class=box><div class=bar>${tabs[changeCase]}</div>${body}<div class=compact>${links}</div></div>${actions?'<div class="box compact row wrap">'+actions+'</div>':''}</div>
 <div class=stack><div class=box><div class=bar>검토 항목</div><div class=compact>${tasks.map(t=>`<div class=todo>${t}</div>`).join('')}</div></div><div class="box compact"><b>최근 실행 · 전체 프로젝트</b><p>${result.ran.length} / ${Object.keys(r).length}개 계산</p><p class=small>${result.ran.join(' · ')||'값 변경 없음'}</p>${btn('전체 재검증과 대조','compareFull()','primary full')}<p id=match></p></div></div></div></section>`)
}
async function compareFull(){
 const full=await compute(state,null)
 $('#match').textContent=JSON.stringify(full.results)===JSON.stringify(result.results)&&JSON.stringify(full.voltage_event)===JSON.stringify(result.voltage_event)?'전체 판정 및 근거 일치':'불일치 · 검토 필요'
}


const impactLabels={bom:'BOM',placement:'실장 좌표',stencil:'스텐실',electrical:'값·핀 연결'}
const impactList=keys=>keys.map(k=>impactLabels[k]).join(' · ')||'없음'
const impactFields={dnp_flag:'미실장 표시',exclude_from_bom:'BOM 내보내기 제외',exclude_from_pos_files:'배치 내보내기 제외',ref:'참조',at:'위치·각도',mpn:'제조사 부품번호',value:'부품값',package:'패키지',layer:'레이어',connections:'핀 연결',pad_positions:'패드 위치'}
function readBoardPair(files){
 return new Promise((resolve,reject)=>{
  const worker=new Worker('./board-worker.mjs',{type:'module'})
  const finish=(error,data)=>{
   clearTimeout(timer);worker.terminate()
   if(error)reject(Error(error))
   else resolve(data)
  }
  const timer=setTimeout(()=>finish('기판 분석 시간이 초과됐습니다.'),20000)
  worker.onerror=()=>finish('기판 분석기를 실행할 수 없습니다.')
  worker.onmessage=({data})=>finish(data.error,data)
  worker.postMessage([files.get('before'),files.get('after')])
 })
}
function hierarchyPanel(){
 const form=$('#multiSheet')
 if(!form)return
 const target=$('#sheetEvidence')
 form.oninput=()=>{target.textContent=''}
 form.onsubmit=async e=>{
  e.preventDefault()
  const files=new FormData(form)
  const inputs=[...form.elements]
  const boards=files.getAll('files').filter(f=>f.name.endsWith('.kicad_pcb'))
  if(boards.length!==1){target.textContent='기판 파일을 하나만 선택하세요.';return}
  files.set('project',boards[0].name.replace(/\.kicad_pcb$/,''))
  inputs.forEach(el=>el.disabled=true)
  target.textContent='하위 시트의 인스턴스와 기판 경로를 확인하고 있습니다.'
  try{
   const res=await fetch('/api/hierarchy',{method:'POST',body:files})
   if(!res.ok)throw Error()
   const report=await res.json(),{sheets,parts,answer}=report
   const count=parts.filter(p=>p.source).length
   const lines=['시트 인스턴스 '+sheets+'개 · 연결 '+count+' / '+parts.length+'곳 · 보류 '+(parts.length-count)+'곳']
   if(answer){
    const a=answer.anchor
    if(!a)lines.push('참조를 하나만 지정하고 기판 식별자를 확인하세요.')
    else{
     lines.push(a.ref+' · PCB '+a.pcb_line+'행 · '+(answer.decision==='review'?'문서 연결 보류':'문서 연결 확인'))
     if(a.source)lines.push(a.source.file+' '+a.source.line+'행')
     lines.push('공통 넷을 가진 PCB 부품 '+answer.board_observation.length+'개 · 전원과 접지 포함')
     for(const x of answer.links)lines.push(x.net+' → '+x.ref+' · PCB '+x.line+'행 · '+(x.source?x.source.file+' '+x.source.line+'행':'회로도 보류'))
    }
   }
   target.textContent=lines.join('\n')
   const btn=document.createElement('button')
   btn.type='button';btn.textContent='전체 근거 JSON 저장'
   btn.onclick=()=>{
    const a=document.createElement('a')
    a.href=URL.createObjectURL(new Blob([JSON.stringify({sheets,parts,answer,sources:report.sources,project:report.project},null,2)],{type:'application/json'}))
    a.download='hierarchy.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)
   }
   target.append(document.createElement('br'),btn)
  }catch{target.textContent='기판과 루트 시트 이름, 누락된 하위 파일, 크기 제한을 확인하세요.'}
  finally{inputs.forEach(el=>el.disabled=false)}
 }
}
function openImpact(){
 showBox('KiCad 기판 개정 비교',`<form id="pcbPair" class=stack>
 <p>같은 설계의 .kicad_pcb 파일 두 개를 선택하세요. UUID 또는 기존 tstamp와 심볼 경로로 연결합니다. ${server?'파일당 50 MiB':'두 파일 합계 12 MiB'}까지 지원합니다. ${server?'':'브라우저 안에서만 처리합니다.'} 심볼 경로 없는 항목은 보류합니다.</p>
 <label>이전 기판　<input type=file name=before accept=".kicad_pcb" required></label>
 <label>수정 기판　<input type=file name=after accept=".kicad_pcb" required></label>
 <button class=primary>영향 분석 실행</button></form><div id=impactResult aria-live=polite></div>
 ${server?`<details class=compact id=hierarchy><summary>다중 시트 연결 확인</summary>
 <form id=multiSheet class=stack><p>같은 폴더의 기판 하나와 전체 회로도 파일을 함께 선택하세요. 합계 50 MiB까지 지원합니다.</p>
 <label>KiCad 원본　<input type=file name=files accept=".kicad_sch,.kicad_pcb" multiple required></label>
 <label>연결 조회　<input name=query maxlength=180 placeholder="예시 R1"></label>
 <button class=primary>경로 대조</button></form><div id=sheetEvidence style="white-space:pre-wrap;overflow-wrap:anywhere" aria-live=polite></div></details>`:''}`)
 hierarchyPanel()
 const form=$('#pcbPair'),target=$('#impactResult')
 form.onchange=()=>{target.textContent='입력 변경 · 영향 분석을 다시 실행하세요.'}
 form.onsubmit=async e=>{
  e.preventDefault()
  const files=new FormData(form)
  for(const el of form.elements)el.disabled=true
  target.textContent='기판 비교 중…'
  try{
   let report
   if(server){
    const response=await fetch('/api/impact',{method:'POST',body:files})
    if(!response.ok)throw Error(response.status===413?'기판 파일당 50 MiB까지 지원합니다.':'파일 형식, 중복 UUID와 두 판본의 공통 심볼 경로를 확인하세요.')
    report=await response.json()
   }else{
    if(files.get('before').size+files.get('after').size>12*1024*1024)throw Error('두 파일 합계가 12 MiB를 초과합니다.')
    report=await readBoardPair(files)
   }
   const {counts:c,rows,matches_full,unlinked,sha256}=report
   const labels={modified:'변경',removed:'삭제',added:'추가'}
   target.innerHTML=`<p><b>${matches_full?'전체 검사와 근거 일치':'불일치 · 검토 필요'}</b></p>
    <p>공통 ${c.matched}개 · 추가 ${c.added}개 · 삭제 ${c.removed}개<br>재계산 ${c.ran} / ${c.full}건 · 재사용 ${c.reused}건 · 폐기 ${c.retired}건</p>
    <p>미실장 표시는 BOM·배치·스텐실·전기 검토를 다시 요청합니다. 내보내기 제외는 해당 자료만 재검토합니다. 실제 제조 파일과 전기적 적합성은 별도 확인하세요.</p>`
   const evidence=document.createElement('details')
   const label=document.createElement('summary')
   label.textContent='판본별 SHA-256'
   evidence.append(label)
   for(const hash of sha256){
    const digest=document.createElement('p')
    digest.textContent=hash;digest.style.overflowWrap='anywhere';evidence.append(digest)
   }
   if(unlinked.length){
    const warning=document.createElement('p')
    warning.textContent='부분 비교 · 경로 미확인 '+unlinked.length+'개 원문 위치 제외. 연결된 부품에만 검사 결과가 적용됩니다.'
    target.prepend(warning)
    const lines=document.createElement('p')
    lines.textContent=unlinked.map(u=>(u.side==='before'?'이전':'수정')+' '+u.ref+' L'+u.line).join(' / ')
    target.append(lines)
   }
   const changed=rows.filter(r=>r.change!=='unchanged')
   if(changed.some(r=>r.change==='added'||r.change==='removed')){
    const warning=document.createElement('p')
    warning.textContent='추가·삭제는 ID 기준입니다. 같은 참조의 ID가 재발급된 경우도 있으니 재연결 여부를 확인하세요.'
    target.append(warning)
   }
   for(const row of changed.slice(0,500)){
    const detail=document.createElement('details'),title=document.createElement('summary')
    title.textContent=row.ref+' · '+labels[row.change]+' · '+impactList([...row.ran,...row.retired])
    detail.append(title)
    const notes=document.createElement('p')
    const missing=Object.values(row.checks).flatMap(check=>check.missing)
    notes.textContent='원문 행 '+(row.before_line??'—')+' → '+(row.after_line??'—')+' / 재사용 '+impactList(row.reused)+(missing.length?' / 미기재 '+[...new Set(missing)].map(k=>impactFields[k]).join(', '):'')
    detail.append(notes)
    for(const [field,pair] of Object.entries(row.changes)){
     const line=document.createElement('div')
     line.style.overflowWrap='anywhere'
     line.textContent=impactFields[field]+'　'+pair.map(x=>x===null?'—':typeof x==='boolean'?(x?'있음':'없음'):x===''?'미기재':Array.isArray(x)?JSON.stringify(x):x).join(' → ')
     detail.append(line)
    }
    target.append(detail)
   }
   if(changed.length>500)target.append('변경 내역 중 500개만 표시합니다.')
   target.append(evidence)
  }catch(error){target.textContent=error.message}
  finally{for(const el of form.elements)el.disabled=false}
 }
}

function readingPanel(a){
 if(!a)return ''
 const agree=a.decision==='accept'
 const names={native:'PDF 텍스트',ocr:'OCR',vlm:'로컬 VLM'}
 const evidence=Object.entries(a.values).map(([k,v])=>{
  const label=a.errors[k]==='timeout'?'시간 초과':a.errors[k]?'실행 불가':v?.trim()||'판독 없음'
  return `<div><small>${names[k]}</small><strong>${safe(label)}</strong></div>`
 }).join('')
 const box=a.source.box.map(x=>x.toFixed(1)).join(', ')
 return `<section id=cellReview class="paper ${agree?'':'needsReview'}">
  <b>VCC · MAX　${agree?'판독 일치':'판독 보류 · 원문 재확인'}</b>
  <div class=readerValues>${a.preview?'<img alt="PDF의 VCC MAX 원문 셀" src="data:image/png;base64,'+a.preview+'">':''}${evidence}</div>
  <small>원문 1건 · 숫자만 대조 · 표 단위 ${safe(a.source.unit)} · 좌상단 기준 [${box}] pt</small>
  ${agree?'':`<p>${a.errors.vlm?'로컬 VLM 설치와 설정을 확인하세요.':a.errors.ocr?'OCR 실행 환경을 확인하세요.':'소수점과 부호, 누락된 판독을 확인하세요.'} 전압 여유 계산을 보류했습니다.</p>`}
 </section>`
}

function boundPanel(label,a){
 if(!a)return ''
 const values=Object.entries(a.values).map(([k,v])=>{
  const title={native:'PDF 텍스트',ocr:'OCR',vlm:'로컬 VLM'}[k]
  const text=a.errors?.[k]==='timeout'?'시간 초과':a.errors?.[k]?'실행 불가':v||'판독 없음'
  return '<div><small>'+title+'</small><strong>'+safe(text)+'</strong></div>'
 }).join('')
 const image=a.preview?'<img alt="'+label+' 원문 셀" src="data:image/png;base64,'+a.preview+'">':''
 return '<section class="box compact"><b>'+label+' · '+(a.decision==='accept'?'일치':'원문 재확인')+'</b><div class=readerValues>'+image+values+'</div></section>'
}

function openRatings(){
 const supply=state.supply,tolerance=state.tolerance??0
 showBox('새 PDF 불러와 대조 · VCC 정격',`<form class=stack id=ratingsForm>
  <p>현재 전압 ${supply} V ±${shiftDecimal(tolerance,2)}%와 대조합니다. 원본 설계와 기존 판정은 유지됩니다.</p>
  <label>텍스트 PDF · 최대 ${server?50:10} MiB　<input type=file name=pdf required accept=".pdf,application/pdf"></label>
  <label>PDF 페이지　<input name=page type=number min=1 required value="${data.voltage.source.page}"></label>
  ${server?'<label class=row><input type=checkbox name=vlm>로컬 VLM 추가 대조 · 모델 설정 필요</label>':'<small>브라우저에서 PDF 텍스트와 숫자 셀 OCR을 대조합니다. 첫 판독 때 약 7 MB를 받습니다. 파일은 전송되지 않습니다. VLM은 로컬판에서 선택할 수 있습니다.</small>'}
  <button class=primary>표와 동작 여유 확인</button></form><div id=ratingEvidence class=stack aria-live=polite></div>`)
 const form=$('#ratingsForm'),dest=$('#ratingEvidence')
 form.oninput=()=>{dest.textContent=''}
 form.onsubmit=async e=>{
  e.preventDefault()
  const file=form.elements.pdf.files[0],page=form.elements.page.value
  if(file.size>(server?50:10)*1024*1024){dest.textContent='PDF 크기 한도를 초과했습니다.';return}
  dest.textContent='표 제목과 적용 행을 찾고 숫자 셀을 대조하고 있습니다.'
  const fields=[...form.elements]
  fields.forEach(el=>el.disabled=true)
  try{
   let report
   if(server){
    const qs=new URLSearchParams({page,supply,tolerance,vlm:form.elements.vlm.checked,rails:true})
    const resp=await fetch('/api/documents/pdf?'+qs,{method:'POST',body:file})
    if(!resp.ok)throw Error()
    report=await resp.json()
   }else report=await (await import('./ratings.mjs')).readPDF(file,page,supply,tolerance)
   const {digest,observations:o}=report
   if(o.rail_evidence?.length && !o.vcc_table?.rows?.length && !o.supply_candidate?.quote && !o.supply_candidate?.alternatives?.length){
    dest.innerHTML='<div class=compact><b>전원별 동작 범위 후보 · 판정 보류</b><p>PDF p.'+o.page+' · SHA-256 '+digest.slice(0,12)+'</p></div>'+
     o.rail_evidence.map(r=>'<div class="box compact"><b>'+safe(r.section)+'</b><p>'+safe(r.quote)+'</p><p>'+safe(r.low)+' ~ '+safe(r.high)+' V · MAX 셀 OCR '+safe(r.ocr||'없음')+' · '+(r.reading==='match'?'판독 일치':'원문 재확인')+'</p><small>MAX · '+r.box.map(x=>x.toFixed(1)).join(', ')+' pt</small></div>').join('')+
     '<p>전원 간 조건과 각주를 확인하세요. 대체 승인에 사용하지 않습니다.</p>'
    return
   }
   const candidate=o.supply_candidate
   if(candidate?.quote||candidate?.alternatives?.length){
    const rows=candidate.alternatives||[candidate]
    const warning=candidate.status==='reading_review'?'판독 충돌 또는 누락 · 원문 확인':rows.length>1?'적용 조건이 다른 행 · 검토 필요':'전원 범위 후보 · 적용 조건 확인'
    dest.innerHTML='<div class=compact><b>'+warning+'</b><p>PDF p.'+o.page+' · SHA-256 '+digest.slice(0,12)+'</p></div>'+
     rows.map(r=>'<div class="box compact"><b>'+safe(r.section)+'</b><p>'+safe(r.quote)+'</p><p>'+safe(r.low)+' ~ '+safe(r.high)+' V</p><small>'+(r.low_cell?'MIN · '+r.low_cell.map(n=>n.toFixed(1)).join(', ')+' pt<br>':'')+'MAX · '+r.cell.map(n=>n.toFixed(1)).join(', ')+' pt</small></div>').join('')+
     boundPanel('하한 판독',candidate.low_readings)+boundPanel('상한 판독',candidate.readings)+
     '<p>조건부 후보입니다. 자동 승인에 사용하지 않습니다.</p>'
    return
   }
   const v=o.vcc_table
   const message={reading_review:'MAX 셀 판독 불일치 또는 누락',missing_guard:'동작 조건 미확인',unbound_row:'행과 표 머리글 연결 불확실',no_anchors:'지원하는 VCC 표를 찾지 못함',no_unique_operating_row:'정상 동작 행을 한 개로 특정할 수 없음'}
   const summary=v.comparison?`동작 상한 후보 ${v.operating_max_v} V · 동작 여유 ${v.comparison.margins.operating} V`:'판정 보류 · '+message[v.status]
   dest.innerHTML=`<div class=compact><b>${summary}</b><p>PDF p.${o.page} · SHA-256 ${digest.slice(0,12)} · 주파수 및 주석은 별도 확인</p></div>`+readingPanel(v.readings)+
    v.rows.map(row=>`<div class="box compact"><b>${safe(row.header)}</b>
    <p>${safe(row.quote)}</p><small>제목 y ${row.header_box[1].toFixed(1)} → 행 y ${row.box[1].toFixed(1)} pt · 좌상단 기준${row.max_box?' · MAX ['+row.max_box.map(x=>x.toFixed(1)).join(', ')+'] pt':''}</small></div>`).join('')
  }catch{dest.textContent='PDF 형식과 페이지 번호를 확인하세요.'}
  finally{fields.forEach(el=>el.disabled=false)}
 }
}

async function compareResistance(quote,notation){
 if(!server)return portable.assess(quote,notation)
 const response=await fetch('/api/resistance',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({quote,notation})})
 if(!response.ok)throw Error('저항 입력 길이와 연결 상태를 확인하세요.')
 return response.json()
}

function openResistance(){
 const row=branch(sel)
 showBox('저항 조건 대조 · '+sel,`<form id=guardForm class=stack>
  <p>원문　<mark>${safe(row.quote)}</mark> · 현재 ${valueText(sel)}</p>
  <label>비교 문구　<input name=quote maxlength=256 required></label>
  <label>시험 저항　<input name=notation maxlength=128 required></label>
  <small>예시　higher than 50 kΩ · at least 50 kΩ · 2k2 · 0.05 MΩ</small>
  <button class=primary>조건 판정</button></form>
  <div id=guardResult class=paper aria-live=polite></div>
  <p>단일 저항 조건만 대조합니다. 회로의 구동 방식, 실장 여부와 생산 사양은 그대로 유지됩니다.</p>`)
 const form=$('#guardForm'),out=$('#guardResult')
 form.elements.quote.value=row.quote
 form.elements.notation.value=row.value+' Ω'
 let version=0
 form.oninput=()=>{version++;out.textContent='입력 변경 · 재판정 필요'}
 form.onsubmit=async e=>{
  e.preventDefault()
  const seq=++version
  out.textContent='대조 중…'
  try{
   const {rule,ohms,meets,reusable}=await compareResistance(form.elements.quote.value,form.elements.notation.value)
   if(seq!==version)return
   if(meets==null){out.textContent='판정 보류 · 단위와 단일 비교 조건을 확인하세요.';return}
   const sign={'>=':'≥','<=':'≤'}[rule.op]||rule.op
   out.textContent=(meets?'조건 충족':'조건 미충족')+' · 입력 '+(reusable?ohms+' Ω':form.elements.notation.value)+' · 기준 '+sign+' '+rule.limit+' Ω'
  }catch(error){if(seq===version)out.textContent=error.message}
 }
 form.requestSubmit()
}

let lastProduction=null
const productionDocs={bom:'현재 BOM',placement:'배치',previous:'이전 BOM',pcb:'현재 PCB'}
let practiceFiles=false
function setProduction(report,files=null,practice=false){
 practiceFiles=practice
 checkedIssues.clear()
 lastProduction=report
 productionFiles=files
 issuePage=0
 if(!report)put('#modalBody','')
 reviewed=''
 otherPage()
}
function productionReview(report){
 if(!report||report.status!=='review')return ''
 const scope=[report.scope.project,report.scope.revision,report.scope.variant].join(' / ')
 return '<div class="box quantityReview"><div class=bar>생산 자료 · 별도 확인</div><div class=compact><b>'+
  safe(scope)+'</b><small>'+fileTitle('bom')+' / '+fileTitle('placement')+'</small>'+
  productionTasks(report).map(t=>'<p>'+safe(t)+'</p>').join('')+
  report.reviews.map(r=>'<p><b>'+safe(r.document)+'</b> · '+safe(r.owner)+'<br>'+safe(r.action)+
    '<br><small>BOM '+r.bom_lines.slice(0,20).join(', ')+'행'+(r.bom_lines.length>20?' 외 '+(r.bom_lines.length-20)+'개':'')+'</small></p>').join('')+
  '<small>적용 사양을 확인한 뒤 수정할 문서를 결정하세요.</small>'+
  (page==='review'?btn('생산 대조로 이동',"go('change','production')"):'')+'</div></div>'
}
function productionHandoff(){
 const r=lastProduction
 if(!r||r.status!=='review')return ''
 return ['','별도 생산 검토 · '+[r.scope.project,r.scope.revision,r.scope.variant].join(' / '),
  'BOM SHA-256 '+r.sha256.bom,'배치 SHA-256 '+r.sha256.placement,
  ...productionTasks(r),
  ...r.issues.slice(0,20).map(i=>i.ref+' · '+issueTypes[i.reason][0]+' · BOM '+issueLine(i.bom_line)+(i.reason==='quantity'?'':' / 배치 '+issueLine(i.placement_line))),
  ...r.traces.slice(0,20).map(t=>'BOM '+t.line+'행 · '+t.title+' · 원인 미확정'),
  ...r.reviews.map(x=>x.owner+' / '+x.document+' · '+x.action),
  '전체 차이 '+r.issues.length+'건 · 상세 근거와 전체 행은 생산 대조 JSON 참조'].join('\n')
}
function quantityPanel(a){
 if(!a.traces.length)return ''
 const show=v=>v===null?'없음':v+'행'
 const rev=k=>safe(a.sources[k].revision)
 const rows=a.traces.slice(0,40).map((t,index)=>{
  const diff=t.delta===null?'유효한 수량 없음':(t.delta>0?'+':'')+t.delta+'개'
  const before=t.before
  const old=before?'이전 '+rev('previous')+' · '+before.line+'행 · 수량 '+safe(before.declared??'미기재')+' / 참조 '+before.count:'이전 행 연결 보류'
  const lines=t.evidence.slice(0,40).map(e=>{
   const status=(line,dnp)=>show(line)+(dnp?' (DNP)':'')
   const pcb=e.pcb_lines===null?'미입력':e.pcb_lines.length?e.pcb_lines.slice(0,8).join(', ')+'행'+(e.pcb_lines.length>1?' · 중복':''):'찾지 못함'
   return '<tr><td>'+safe(e.ref)+'</td><td>'+(a.sources.previous?status(e.previous_line,e.previous_dnp):'미입력')+'</td><td>'+status(e.bom_line,e.current_dnp)+'</td><td>'+show(e.placement_line)+'</td><td>'+pcb+'</td></tr>'
  }).join('')
  return '<details class=qtyTrace '+(index===0?'open':'')+'><summary>BOM '+t.line+'행 · '+safe(t.title)+' · '+diff+'</summary>'+
   '<p>'+old+'<br>현재 '+rev('bom')+' · '+t.line+'행 · 수량 '+safe(t.declared||'빈칸')+' / 참조 '+t.count+'</p>'+
   '<div class=qtyTable><table><thead><tr><th>참조</th><th>이전 BOM</th><th>현재 BOM</th><th>배치</th><th>PCB</th></tr></thead><tbody>'+lines+'</tbody></table></div>'+
   '<p><b>관찰한 사실</b>　'+safe(t.observations.join(' ')||'행에 기재된 수량과 참조 수가 다릅니다.')+'</p>'+
   '<p class=qtyWhy><b>원인 미확정</b>　'+safe(t.hypotheses.join(' '))+'</p></details>'
 }).join('')
 const lineage=a.source_count===1?'BOM과 배치가 같은 원천이므로 두 파일을 별도 증거로 중복 집계하지 않습니다.':'원천 수는 BOM·배치에 입력한 ID 기준입니다.'
 return '<section class=qtyBlock><b>수량 불일치 추적 · '+a.traces.length+'건</b><p>'+lineage+' 수량은 DNP를 포함한 설계 참조 수입니다.</p>'+rows+
  '<small>화면에는 최대 40건, 건별 참조 40개를 표시합니다. 모든 위치는 JSON에서 확인할 수 있습니다.</small>'+
  productionReview(a)+'</section>'
}

function productionSummary(){
 const a=lastProduction
 if(!a)return ''
 const group=a.source_count==null?'원천 미확인':'선언된 원천 '+a.source_count+'건'
 return `<div class="compact prodResult" id=productionResult>
  <div class="spread wrap"><b>CSV 대조 · ${safe([a.scope.project,a.scope.revision,a.scope.variant].join(' / '))}</b>
   ${pill(a.status==='review'?'검토 필요':'비교 항목 일치',a.status==='review'?'':'ok')}</div>
  <div class=filePair><span>${fileTitle("bom")}</span><span>${fileTitle("placement")}</span></div>
  <p>${group} · CSV 기준 실장 대상 ${a.count} · DNP 표시 ${a.dnp.length} · 배치 ${a.placed}</p>
  <b>누락 ${a.missing.length} · 초과 ${a.extra.length} · 전체 차이 ${a.issues.length}건</b>
  <p>값 대조 ${a.coverage.value}곳 · 패키지 대조 ${a.coverage.package}곳</p>
  <small>원천 ID는 입력한 선언을 사용합니다. DNP 열만 미실장 지시로 읽습니다. Value의 DNP, Placed 열, 수동 장착 여부는 별도로 확인하세요. 양쪽에 있는 값과 패키지의 문자열을 비교하며 좌표와 회전은 검사하지 않습니다.</small>
  <div id=issues>${issueList(a)}</div>
  ${quantityPanel(a)}
  ${a.status==='review'?btn('검토·인계에서 보기',"go('review')"):''}
  <details><summary>파일별 원천과 SHA-256</summary>${Object.keys(a.sha256).map(k=>'<p>'+productionDocs[k]+' · '+safe(a.sources[k].revision)+' · '+safe(a.sources[k].origin||'미확인')+'<br>'+a.sha256[k]+'</p>').join('')}</details>
  <div class="row wrap">${btn('전체 결과 JSON 저장','saveProduction()')}${btn('대조 기록 지우기','setProduction(null)','flat')}</div>
 </div>`
}
function saveProduction(){
 const url=URL.createObjectURL(new Blob([JSON.stringify(lastProduction,null,2)],{type:'application/json'}))
 const link=document.createElement('a')
 link.href=url;link.download='BuildSet-production-'+lastProduction.sha256.bom.slice(0,10)+'.json'
 link.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
}
function openProduction(){
 const fields=[['project','기판 ID'],['revision','판본'],['variant','조립 사양'],['origin','원천 ID (선택)']]
 const kinds=Object.entries(productionDocs)
 const column=([key,name],idx)=>`<fieldset class=stack><legend>${name}</legend>
  <input type=file name="${key}" aria-label="${name} 파일" ${idx<2?'required':''} accept="${key==='pcb'?'.kicad_pcb':'.csv,text/csv'}">
  ${fields.map(([field,title])=>`<label>${title}<input name="${key}_${field}" maxlength=160 ${idx<2&&field!=='origin'?'required':''}></label>`).join('')}
  </fieldset>`
 const columns=kinds.map(column)
 showBox('생산 자료 · BOM과 배치 대조',`<form id=productionForm class=stack>
  <p>같은 기판·판본·사양의 CSV 두 개를 선택하세요. 같은 설계 내보내기에서 왔다면 양쪽에 같은 원천 ID를 입력하세요. 모르면 비워 두세요.</p>
  <div class="row wrap"><button type=button id=examplePair>연습용 CSV 채우기</button><button type=button id=traceExample>수량 불일치 예제</button></div><div><small>수량 예제는 두 판본의 BOM, 배치와 PCB를 만든 합성 실습입니다. 기존 연습용 CSV는 MicroDuck에서 배치 수를 유지한 채 한 부품을 미실장 부품으로 바꾼 예제입니다. 원본은 유지됩니다.</small></div>
  <div class=prodColumns>${columns.slice(0,2).join('')}</div>
  <div class="row wrap"><button type=button id=copyScope>기판·판본·사양을 배치에 복사</button><small>파일 원천은 각각 확인하세요.</small></div>
  <details id=traceInputs><summary>수량 원인 추적 · 이전 BOM 및 현재 PCB 추가 (선택)</summary>
   <p>동일 기판·사양의 자료만 입력하세요. 이전 BOM은 다른 판본, PCB는 현재 판본입니다. 파일마다 적용 범위를 확인하세요.</p>
   <div class=prodColumns>${columns.slice(2).join('')}</div>
  </details>
  <small>${server?'합계 50 MiB 이하':'CSV 합계 2 MiB · PCB 포함 12 MiB 이하 · CSV당 20,000개 참조 · 브라우저에서만 처리'} · UTF-8 CSV는 Ref 또는 References 열 필수. 수량 열(Qty, Quantity, Qnty, Count)은 행별 참조 수로 해석합니다. DNP는 배치 대상에서 제외합니다. 새 결과는 이 탭의 이전 CSV 대조를 교체합니다.</small>
  <div role=alert id=productionError></div><button class=primary>파일 대조 실행</button>
 </form>`)
 const form=$('#productionForm'),error=$('#productionError')
 const practice=new Map()
 $('#copyScope').onclick=()=>{
  for(const key of ['project','revision','variant'])form.elements['placement_'+key].value=form.elements['bom_'+key].value
  error.textContent=''
 }
 const setFile=(key,text,ext='csv')=>{
  const dt=new DataTransfer()
  dt.items.add(new File([text],'training-'+key+'.'+ext,{type:ext==='csv'?'text/csv':'application/octet-stream'}))
  form.elements[key].files=dt.files
  practice.set(key,form.elements[key].files[0])
 }
 function fillSource(key,values){
  for(const [field] of fields)form.elements[key+'_'+field].value=values[field]
 }
 $('#examplePair').onclick=async()=>{
  const {trainingPair}=await import('./production.mjs')
  form.reset()
  const example=trainingPair(data)
  for(const key of ['bom','placement']){
   setFile(key,example[key])
   fillSource(key,{project:'MicroDuck · 합성 실습',revision:'예제',variant:example.origin,origin:example.origin})
  }
  $('#traceInputs').open=false
  error.textContent=''
 }
 $('#traceExample').onclick=()=>{
  form.reset()
  const head='Qty,References,Value,Package,DNP\n'
  setFile('previous',head+'3,R26 R27 R28,2.2k,0402,\n')
  setFile('bom',head+'3,R26 R27,2.2k,0402,\n')
  setFile('placement','Ref,Value,Package\nR26,2.2k,0402\nR27,2.2k,0402\nR28,2.2k,0402\n')
  setFile('pcb','(kicad_pcb\n'+['R26','R27','R28'].map(r=>'(footprint "0402" (property "Reference" "'+r+'"))').join('\n')+'\n)','kicad_pcb')
  for(const [key] of kinds){
   const revision=key==='previous'?'A':'B'
   fillSource(key,{project:'수량 추적 · 합성 실습',revision,variant:'Pilot',origin:'export-'+revision})
  }
  $('#traceInputs').open=true
  error.textContent=''
 }
 form.oninput=()=>{error.textContent=''}
 form.onsubmit=async e=>{
  e.preventDefault()
  const binding={},body=new FormData()
  for(const [key] of kinds){
   if(!form.elements[key].files.length)continue
   body.set(key,form.elements[key].files[0])
   binding[key]=Object.fromEntries(fields.map(([f])=>[f,form.elements[key+'_'+f].value.trim()||null]))
  }
  if(Object.values(binding).some(src=>!src.project||!src.revision||!src.variant)){
   error.textContent='선택한 파일마다 기판 ID, 판본, 조립 사양을 입력하세요.';return
  }
  body.set('binding',JSON.stringify(binding))
  const controls=Array.from(form.elements)
  controls.forEach(c=>c.disabled=true)
  error.textContent='비교 중…'
  try{
   let result
   if(server){
    const resp=await fetch('/api/production',{method:'POST',body})
    if(!resp.ok)throw Error(resp.status===409?'기판·판본·조립 사양 또는 PCB 참조가 일치하지 않아 비교를 보류했습니다. 이전 BOM만 다른 판본을 지정하세요.':resp.status===503?'수량 추적기를 실행하지 못해 검증을 보류했습니다.':resp.status===413?'파일 크기 합계가 50 MiB를 초과했습니다.':'입력 범위와 CSV 열, 중복 참조, DNP 표기를 확인하세요.')
    result=await resp.json()
   }else result=await portable.compareFiles(binding,body)
   if(!form.isConnected||!modal.open)return
   closeBox()
   setProduction(result,{bom:body.get('bom'),placement:body.get('placement')},
    Object.keys(binding).some(key=>practice.get(key)===form.elements[key].files[0]))
   put('#modalBody','')
   $('#other').scrollTop=0
  }catch(exc){error.textContent=exc.message}
  finally{controls.forEach(c=>c.disabled=false)}
 }
}
