function searchEvidence(){
 showBox('근거 검색',`<form id=lookup class="row wrap"><input type=search name=q value="${sel}" maxlength=100 required><button class=primary>검색</button></form><div id=hits></div>`)
 $('#lookup').onsubmit=async e=>{
  e.preventDefault()
  const q=e.target.elements.q.value.trim()
  if(!q)return
  if(server){
   const response=await fetch('/api/search?q='+encodeURIComponent(q))
   if(!response.ok){put('#hits','검색 실패');return}
   const {answer,hits}=await response.json()
   put('#hits',`<p>${safe(answer)}</p>`+hits.map(h=>`<div class=task>${citation(h.doc,h.id,h.anchor)}<span>${safe(h.text)}</span></div>`).join(''))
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
    const n=engine.resistance(value)
    if(!res.includes(ref)||seen.has(ref)||n==null||n>1e9||!['DNP','NO',''].includes(dnp)||other.length)throw Error('참조, 중복, 저항값 또는 DNP 열을 확인하세요.')
    seen.add(ref);next.ohms[ref]=n;next.mount[ref]=dnp==='DNP'?'off':dnp==='NO'?'on':'unknown'
   }
   await applyState(next,'CSV · '+[...seen].join(', '))
  }catch(error){$('#problem').textContent=error.message}
 }
}
async function start(){
 server=!!document.querySelector('meta[name=buildset-api]')
 ;[data,fixture,engine]=await Promise.all([fetch('./facts.json').then(r=>r.json()),fetch('./draw.json').then(r=>r.json()),import('./engine.mjs')])
 initial=engine.defaults(data);state=structuredClone(initial);last=state
 result=await compute(state)
 for(const id of refs){
  const {board,symbol}=data.parts[id],part=parts[id]
  part.p.splice(0,2,...board.at.slice(0,2));part.s.splice(0,2,...symbol.at.slice(0,2))
  part.pcb=board.atLine+'-L'+board.end;part.sch=symbol.start+'-L'+symbol.end
  if(res.includes(id)){
   const path=branch(id).paths[0]
   part.pin=path.driver.pin;part.ext=path.connector.pin;part.net=path.net.replace(/^\//,'')
  }
 }
 refresh(true);await loadDrawings()
}
start().catch(error=>{console.error(error);showBox('프로젝트 로드 실패','서버 연결과 설치 상태를 확인한 후 다시 시도하세요.')})

