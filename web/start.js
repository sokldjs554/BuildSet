function searchEvidence(){
 const modes=server?`<select name=method aria-label="검색 방식">
 <option value=rrf>현재 기판 · RRF + 회로 연결</option>
 <option value=flat>현재 기판 · RRF 후보만</option>
 <option value=hybrid>전체 사례 · Hybrid</option></select>`:''
 showBox('근거 검색',`<form id=lookup class="row wrap"><input type=search name=q aria-label="검색어" value="${sel}" maxlength=100 required>${modes}<button class=primary>검색</button></form><div id=hits aria-live=polite></div>`)
 const form=$('#lookup'),hitsBox=$('#hits')
 let generation=0
 form.onchange=e=>{if(e.target.name==='method')form.requestSubmit()}
 form.onsubmit=async e=>{
  e.preventDefault()
  const run=++generation,q=form.elements.q.value.trim()
  hitsBox.textContent=''
  if(!q)return
  if(server){
   const mode=form.elements.method.value
   const params=new URLSearchParams({q,method:mode==='hybrid'?'hybrid':'rrf',graph:mode!=='flat'})
   hitsBox.textContent='검색 중…'
   try{
    const response=await fetch('/api/search?'+params)
    if(!response.ok)throw Error()
    const {answer,hits,reason,project,path,fusion}=await response.json()
    if(run!==generation)return
    const reasons={scope:'현재 기판의 판본과 다릅니다.',unknown_ref:'이 설계 범위에서 부품을 확인할 수 없습니다.',no_match:'일치하는 근거가 없습니다.',unverified_link:'회로 연결 또는 적용 규격 확인이 필요합니다.',budget:'근거 두 건으로 부족합니다. 부품별로 검색하세요.',missing_reference:'요청한 부품의 근거가 부족합니다.'}
    const order=ids=>safe(ids.join(' → ')||'없음')
    const trace=fusion?`<details class=compact><summary>검색 순위 확인</summary>
      <p>BM25　${order(fusion.sparse)}</p><p>SVD　${order(fusion.dense)}</p>
      <p>RRF 1위　${safe(fusion.top||'없음')}</p><p>정확한 ID 우선　${order(fusion.ranked)}</p></details>`:''
    hitsBox.innerHTML=(project?`<p>${safe(project)} · ${mode==='flat'?'연결 확인 전 후보':'원본 설계 기준'}</p>`:'')+
     (reason?`<p>${reasons[reason]||'근거 부족'}</p>`:'')+
     (path?.length?`<p class=paper>${order(path)}</p>`:'')+
     (!hits.length&&!reason?`<p>${safe(answer)}</p>`:'')+
     hits.map(h=>`<div class=task>${citation(h.doc,safe(h.id),h.anchor)}<span>${safe(h.text)}</span></div>`).join('')+trace
   }catch{if(run===generation)hitsBox.textContent='검색 요청을 처리할 수 없습니다.'}
  }else{
   const words=q.toUpperCase().split(/\s+/)
   const matches=Object.entries(data.parts).filter(([id,p])=>words.some(w=>(id+' '+p.board.value+' '+parts[id].net).toUpperCase().includes(w)))
   put('#hits',`<p>공개 도면 내 부품명·신호 검색 · ${matches.length}개</p>`+matches.map(([id,p])=>`<div class=task>${btn(id,`closeBox();pick('${id}');setView('source')`)} ${p.board.value} ${sourceRef(id)}</div>`).join(''))
  }
 }
 $('#lookup').requestSubmit()
}
function importBom(){
 showBox('BOM 수정값 불러오기',`<p>현재 GateMate Rev A에서 R26과 R27의 저항값 및 실장 가정을 바꿉니다. 열 순서는 Ref,Value,DNP 입니다. 입력은 새로고침하면 사라집니다.</p>
 <p>단위를 포함하거나 2k2, 56k처럼 입력하세요. 단위 없는 숫자와 공차가 포함된 값은 보류합니다.</p>
 <form id=importer><input type=file id=csv accept=".csv,text/csv"><textarea rows=5 id=inline placeholder="Ref,Value,DNP&#10;R26,56k,NO&#10;R27,2.2k,DNP"></textarea><p id=problem role=alert></p><button class=primary>불러와 재검증</button></form>`)
 $('#csv').onchange=async e=>{
  const f=e.target.files[0]
  if(f&&f.size<=50000)$('#inline').value=await f.text()
  else $('#problem').textContent='50 KB 이하 CSV만 가능합니다.'
 }
 $('#importer').onsubmit=async e=>{
  e.preventDefault()
  try{
   const csv=$('#inline').value.trim()
   if(!/^Ref,Value,DNP\r?\n/i.test(csv))throw Error('Ref,Value,DNP 헤더가 필요합니다.')
   let next=structuredClone(state),seen=new Set()
   for(const row of csv.split(/\r?\n/).slice(1)){
    const [ref,value,dnp,...other]=row.split(',').map(x=>x.trim())
    if(!res.includes(ref)||seen.has(ref)||!['DNP','NO',''].includes(dnp)||other.length)throw Error('참조, 중복 또는 DNP 열을 확인하세요.')
    const parsed=await compareResistance(data.scope.source.rows[0].quote,value)
    if(!parsed.reusable||parsed.meets==null)throw Error('저항 표기와 단위, 비교 조건을 확인하세요. 정밀도가 손실되는 값은 가져올 수 없습니다.')
    const n=parsed.ohms
    if(n==null||n>1e9)throw Error('참조, 중복, 저항값 또는 DNP 열을 확인하세요.')
    seen.add(ref);next.ohms[ref]=n;next.mount[ref]=dnp==='DNP'?'off':dnp==='NO'?'on':'unknown'
   }
   await applyState(next,'CSV · '+[...seen].join(', '))
  }catch(error){$('#problem').textContent=error.message}
 }
}
function openReviewLink(){
 if(!loaded)return
 const signal=/^#deep\/signal\/([^/]+)\/(.+)$/.exec(location.hash)
 if(signal){
  try{return bench.openSignal(decodeURIComponent(signal[1]),decodeURIComponent(signal[2]))}
  catch{return bench.openSignal('','')}
 }
 if(location.hash==='#deep'||location.hash==='#study'){go('deep');if(location.hash==='#study')bench.study();return}
 if(location.hash==='#model')return modelReview()
 if(location.hash==='#review')return go('review')
 const match=/^#change\/(variant|power|production|lot|pcb)$/.exec(location.hash)
 if(match)go('change',match[1])
}
window.addEventListener('hashchange',openReviewLink)
async function start(){
 server=!!document.querySelector('meta[name=buildset-api]')
 ;[data,fixture,engine]=await Promise.all([fetch('./facts.json').then(r=>r.json()),fetch('./draw.json').then(r=>r.json()),import('./engine.mjs')])
 portable=await import('./portable.mjs')
 initial=engine.defaults(data);state=structuredClone(initial);last=state
 result=await compute(state)
 for(const id of refs){
  const {board,symbol}=data.parts[id],part=parts[id]
  part.pcb=board.atLine+'-L'+board.end;part.sch=symbol.start+'-L'+symbol.end
  if(res.includes(id)){
   const path=branch(id).paths[0]
   part.pin=path.driver.pin;part.ext=path.connector.pin;part.net=path.net.replace(/^\//,'')
  }
 }
 refresh(true);await loadDrawings();openBoardLink();openSheetLink();openAssemblyLink();openReviewLink()
}
start().catch(error=>{console.error(error);showBox('프로젝트 로드 실패','서버 연결과 설치 상태를 확인한 후 다시 시도하세요.')})

