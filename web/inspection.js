// This screen reads completed checks. A passing rail check never approves a part.
const displayV=n=>Number(n.toFixed(3))===n?n.toFixed(3):String(n)
function voltagePanel(rows,verdict){
 const [lo,hi]=portable.voltageSpan(state.supply,state.tolerance)
 const limits=rows.flatMap(row=>row.margins.filter(m=>m.kind==='operating'&&Number.isFinite(m.margin)))
 const worst=limits.reduce((a,b)=>!a||b.margin<a.margin?b:a,null)
 const complete=rows.length>0&&rows.every(row=>row.status!=='unknown')
 const value=worst?.margin
 const gap=value===0?'경계값 · 여유 없음':value<0?'부족':'남음'
 const edge=worst&&Math.abs((lo-worst.low)-(worst.high-hi))<1e-12?'양끝':
  worst&&lo-worst.low<worst.high-hi?'하한':'상한'
 const reason=complete&&worst?
  `${edge} 기준　${value>0?'+':''}${displayV(value)} V · ${value===0?gap:Math.abs(shiftDecimal(value,3))+' mV '+gap}`:'정격 확인 필요'
 let scale=''
 if(complete&&worst){
  const start=Math.min(lo,worst.low),end=Math.max(hi,worst.high),span=end-start||1
  const band=(a,b)=>`left:${6+88*(a-start)/span}%;width:${88*(b-a)/span}%`
  const line=(a,b,name,cl)=>`<div class="railRow ${cl}"><span>${name}</span>
    <div class=rail><i style="${band(a,b)}"></i></div><b>${displayV(a)} ~ ${displayV(b)} V</b></div>`
  scale=`<div class=railPlot>${line(worst.low,worst.high,'정상 동작','allowed')}
   ${line(lo,hi,'공차 적용',value<0?'outside':'applied')}</div>
   <small>${safe(worst.guard||'적용 조건 확인 필요')} · 두 범위는 같은 전압 축을 사용합니다.</small>`
 }
 return `<div id=voltagePanel class=compact>
  <div class="spread wrap"><b>입력　${state.supply} V ±${shiftDecimal(state.tolerance??0,2)}%</b><small>검증에 적용한 값</small></div>
  ${scale}<div class="railMargin ${value<0?'bad':''}"><span>최소 동작 여유</span><strong>${reason}</strong></div>
  <div class="railDecision"><b>전압 판정</b><span>${verdict}</span>
  <b>대체 승인</b><span><strong>보류</strong> · ${value<0?'공급 조건을 수정한 뒤 다시 검증하세요.':'주파수, 과도 전압, 실제 실장 부품을 확인하세요.'}</span></div>
  <small>절대최대는 손상 위험을 판단하는 한계입니다. 정상 동작 범위와 구분하세요.</small></div>`
}

// Keep the actual pre-change pull-up results across unrelated power/lot checks.
let previousPulls=null
function rememberPulls(before,after){
 const changed=res.some(id=>{
  const a=before.results['pull/'+id],b=after.results['pull/'+id]
  return a.fitted!==b.fitted||a.value!==b.value||a.status!==b.status
 })
 if(changed||before.results.mode.status!==after.results.mode.status)
  previousPulls={rows:res.map(id=>before.results['pull/'+id]),drive:state.drive}
}
function changeRow(a,b){
 const same=a.status===b.status,edit=a.fitted!==b.fitted||a.value!==b.value
 const outcome=same?(a.status==='conflict'?'경고 유지':statusText[b.status]+' 유지'):
   b.status==='excluded'?'검사 제외':b.status==='conflict'?'새 경고':b.status==='within'?'조건 충족':'재확인'
 return {same,edit,outcome}
}
function pullComparison(next=result,preview=false){
 const before=preview||!previousPulls?res.map(branch):previousPulls.rows
 return res.map((id,i)=>{
  const a=before[i],b=next.results['pull/'+id]
  return {id,a,b,...changeRow(a,b)}
 })
}
function pullTable(){
 const entry=x=>`<b>${statusText[x.status]}</b><small>${mountText(x.ref,{mount:{[x.ref]:x.fitted}})} · ${fmt(x.value)}</small>`
 return `<div class="compact spread wrap"><b>${previousPulls?'최근 조립 조건 변경 전후':'초기 조립 조건'}</b>
  <small>부품을 누르면 도면에서 확대합니다.</small></div>
  <table class="changes pullDiff"><thead><tr><th>부품</th><th>변경 전</th><th>현재</th><th>영향</th></tr></thead>
  <tbody>${pullComparison().map(({id,a,b,same,edit,outcome})=>`<tr class="${!same||edit?'change':''}">
  <td><button onclick="focusPart('${id}')">${id}</button></td><td>${previousPulls?entry(a):'—'}</td><td>${entry(b)}</td>
  <td>${previousPulls?outcome:'기준 상태'}</td></tr>`).join('')}
  <tr><td>구동</td><td>${previousPulls?mode(previousPulls):'—'}</td><td>${mode()}</td><td>${driveText()}</td></tr></tbody></table>
  <div class=compact>${pullSummary()}</div>`
}
function pullSummary(){
 const excluded=res.filter(isOff)
 return `<div class=remaining><b>남은 저항 경고　${channel().join(' · ')||'없음'}</b>
  ${excluded.length?'<span>검사 제외　'+excluded.join(' · ')+' · 미실장 가정</span>':''}
  <small>생산 확인 필요 · 실장 지시와 작업 기록을 대조하세요. 원본은 유지됩니다.</small></div>`
}
function focusPart(id){
 setView('dual');pick(id)
 if(loaded){zoom('pcb',1.5);if(!small)zoom('sch',1.3)}
}
function taskOwner(task){
 if(res.some(id=>task.startsWith(id+' · '))||task.startsWith('BOM · ')||task.includes('생산 자료'))return '생산'
 return '설계'
}
function handoffList(){
 return pending().map((t,i)=>(audit[i]?'[인계 확인] ':'[확인 전] ')+taskOwner(t)+' · '+t).join('\n')
}
function changeText(){
 if(!previousPulls)return '초기 조립 조건'
 return pullComparison().map(({id,a,b,outcome})=>id+'　'+statusText[a.status]+' → '+statusText[b.status]+' · '+outcome).join('\n')
}

// Retain only File handles while the corresponding comparison is active.
// File contents, names and per-row extracts stay out of the exported report.
let productionFiles=null,issuePage=0
const checkedIssues=new Set()
function markIssue(index,checked){
 if(checked)checkedIssues.add(index)
 else checkedIssues.delete(index)
 put('#issues',issueList(lastProduction))
}
const issueTypes={
 missing:['배치 누락','BOM의 실장 지시가 맞다면 배치 파일의 내보내기 필터와 장비 프로그램을 확인하세요.'],
 extra:['BOM 외 배치','BOM의 제외 설정과 배치 파일의 생성 판본을 확인하세요.'],
 dnp_placed:['미실장 부품 배치','생산 사양서에서 미실장 지시를 확인하고 배치 파일과 장비 프로그램을 대조하세요.'],
 value:['값 표기 차이','BOM과 배치 파일의 부품값을 회로도 및 승인된 변경서와 대조하세요.'],
 package:['패키지 표기 차이','PCB 풋프린트와 승인된 부품의 패키지를 확인한 뒤 BOM과 배치를 재검토하세요.'],
 quantity:['BOM 수량과 참조 개수 불일치','BOM의 수량 단위와 참조 목록을 확인한 뒤 관련 부품별로 배치 파일을 대조하세요.']
}
const issueLine=n=>n==null?'해당 행 없음':n+'행'
function fileTitle(k){
 return productionDocs[k]+' · '+safe(productionFiles[k].name)
}
function issueList(a){
 const size=20,start=issuePage*size,items=a.issues.slice(start,start+size)
 if(!items.length)return ''
 const rows=items.map((i,j)=>`<button class=issueRow data-issue="${start+j}" onclick="openIssue(${start+j})">
  <strong>${safe(i.ref)}</strong><span>${issueTypes[i.reason][0]}
  <small>BOM ${issueLine(i.bom_line)} · ${i.reason==='quantity'?'참조별 배치 확인':'배치 '+issueLine(i.placement_line)}</small>
  ${i.bom_value==null?'':i.reason==='quantity'?'기재 수량 '+safe(i.bom_value||'빈칸')+' · 참조 '+safe(i.placement_value)+'개':safe(i.bom_value)+' → '+safe(i.placement_value)}</span><b>${checkedIssues.has(start+j)?'열람 확인 ✓':'원문 대조 ↗'}</b></button>`).join('')
 return `<div class="spread wrap issueHead"><b>확인할 차이　${start+1}–${start+items.length} / ${a.issues.length} · 열람 확인 ${checkedIssues.size}건</b>
  <div class=row>${start?btn('이전','turnIssues(-1)'):''}${start+size<a.issues.length?btn('다음','turnIssues(1)'):''}</div></div>`+rows
}
function turnIssues(by){
 issuePage+=by
 put('#issues',issueList(lastProduction));$('#issues').scrollIntoView({block:'nearest'})
}
function issueReferences(report,issue){
 if(issue.reason!=='quantity')return [issue]
 const trace=report.traces.find(t=>t.line===issue.bom_line)
 return trace?.evidence.filter(e=>e.bom_line===trace.line)||[]
}
async function showIssueRows(entry){
 const dest=$('#sourcePair'),files=productionFiles,mark=$('#markIssue')
 mark.disabled=true
 dest.textContent='원문을 불러오는 중…'
 const {sourceRows}=await import('./production.mjs')
 try{
  const panels=await Promise.all(['bom','placement'].map(async k=>{
   const line=entry[k+'_line'],title=fileTitle(k)
   let body='<p class=absent>해당 행 없음</p>'
   if(line!=null){
    const bytes=await files[k].arrayBuffer()
    const text=new TextDecoder('utf-8',{fatal:true}).decode(bytes)
    const r=sourceRows(text,[line]).get(line)
    const range=r.start===r.end?r.end:r.start+'–'+r.end
    const cells=r.cells.map((v,i)=>`<div><dt>${safe(r.header[i])}</dt><dd>${safe(v)||'—'}</dd></div>`).join('')
    body=`<b>${range}행</b><dl>${cells}</dl><details open><summary>CSV 원문</summary><pre>${safe(r.raw)}</pre></details>`
   }
   return `<section data-csv="${k}"><h3>${title}</h3>${body}</section>`
  }))
  if(dest.isConnected&&files===productionFiles){
   dest.innerHTML=panels.join('')
   mark.disabled=false
  }
 }catch{dest.textContent='원문을 확인하지 못했습니다. 같은 파일로 다시 대조하세요.'}
}
function openIssue(index){
 const a=lastProduction,i=a.issues[index],refs=issueReferences(a,i)
 const [label,action]=issueTypes[i.reason]
 showBox('생산 자료 · 원문 대조',`<div class=sheetCompare>
  <div class="spread wrap"><b>${safe(i.ref)} · ${label}</b><small>${safe(a.scope.revision)} / ${safe(a.scope.variant)}</small></div>
  <p class="call neutral">${action}</p>
  ${refs.length>1?'<label>비교할 부품　<select id=csvPart>'+refs.map((r,n)=>'<option value="'+n+'">'+safe(r.ref)+'</option>').join('')+'</select></label>':''}
  <div class=sourcePair id=sourcePair></div>
  <div class="spread wrap"><label><input type=checkbox id=markIssue disabled ${checkedIssues.has(index)?'checked':''} onchange="markIssue(${index},this.checked)"> 원문 열람 확인 · 승인과 별도</label><div class=row>
  ${index?btn('이전 차이','openIssue('+(index-1)+')'):''}
  ${index+1<a.issues.length?btn('다음 차이','openIssue('+(index+1)+')','primary'):''}</div></div></div>`)
 const select=$('#csvPart')
 if(select)select.onchange=()=>{
  $('#sourcePair').replaceWith($('#sourcePair').cloneNode(false))
  showIssueRows(refs[Number(select.value)])
 }
 if(refs.length)showIssueRows(refs[0])
 else $('#sourcePair').textContent='참조별 근거를 확인하지 못했습니다.'
}
function productionTasks(a){
 const kinds=[...new Set(a.issues.map(i=>i.reason))].filter(k=>k!=='quantity')
 const tasks=kinds.map(k=>issueTypes[k][0]+' · '+issueTypes[k][1])
 if(a.source_count==null)tasks.push('BOM과 배치 파일의 생성 원천을 확인하세요.')
 return tasks
}
