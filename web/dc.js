

const $=id=>document.getElementById(id);
let current=null,epoch=0;
const statuses={model_match:'모델 내 단일 후보',ambiguous:'복수 후보 · 확정 보류',unstable:'불안정한 입력',floating:'측정점 부동 가능성',outside_model:'일치하는 후보 없음'};
function describe(edges){
 $('path').replaceChildren();
 for(const [ref,a,b,r] of edges){
   const p=document.createElement('p');p.textContent=a+' ─ '+ref+' ('+r+' Ω) ─ '+b;$('path').append(p)
 }
}
function reset(){
 epoch++;current=null;$('matrix').hidden=$('trace').hidden=true;
 for(const id of ['values','kind','help','error','explain','proof'])$(id).textContent='';
 $('flag').textContent='측정 대기';$('answer').textContent='측정값을 입력하고 진단을 실행하세요.';
 $('go').disabled=false
}
function row(id,cells,match=false){
 const tr=document.createElement('tr');if(match)tr.className='match';
 for(const text of cells){const td=document.createElement(id==='rows'?'td':'th');td.textContent=text;tr.append(td)}
 $(id).append(tr)
}
function show(r){
 reset();current=r;describe(r.edges);
 $('flag').textContent=statuses[r.status];
 $('kind').textContent=r.rag.generated?'Graph RAG · 검증된 생성문':r.rag.status==='abstained'?'판정 보류':'근거 직접 표시';
 $('values').textContent=Object.entries(r.observations).map(([n,v])=>n+'  '+v.mean.toFixed(3)).join('　');
 $('answer').textContent=r.rag.answer;
 $('help').textContent=r.next_probe?'다음 측정 권장　'+r.next_probe.node+'  ·  구별 가능한 후보 쌍 '+r.next_probe.separated_pairs+'개':'';
 const dc=r.rag.citations.DC||{};
 for(const [key,detail] of Object.entries(dc)){
   const p=document.createElement('p');p.textContent=r.ranked.find(x=>x.key===key).label+'  ·  '+(detail.paths.A0||Object.values(detail.paths)[0]).map(v=>v.join(' → ')).join(' / ');$('explain').append(p)
 }
 const nodes=Object.keys(r.ranked[0].points).concat(r.ranked[0].floating).sort()
 $('columns').replaceChildren();$('rows').replaceChildren()
 row('columns',['회로 조건',...nodes,'RMS'])
 for(const s of r.ranked)row('rows',[s.label,...nodes.map(n=>s.points[n]?.adc.toFixed(1)??'부동'),s.rms?.toFixed(2)??'—'],r.candidates.includes(s.key))
 $('proof').textContent=JSON.stringify(r.rag.citations,null,2);$('matrix').hidden=$('trace').hidden=false
}
function parse(text){
 const data={}, lines=text.trim().split(/\r?\n/);
 if(lines.length<6||lines.length>300)throw Error('같은 조건의 6~300줄을 입력하세요.')
 let pattern
 for(const line of lines){
   const raw=line.trim(), keys=new Set()
   const parts=/^\d+(?:\.\d+)?$/.test(raw)?['A0='+raw]:raw.split(/\s+/)
   for(const word of parts){
     const m=/^(A[0-5])=(\d{1,4}(?:\.\d{1,6})?)$/.exec(word)
     if(!m||keys.has(m[1])||Number(m[2])>1023)throw Error('채널 이름과 ADC 범위(0~1023)를 확인하세요.')
     keys.add(m[1]);(data[m[1]]??=[]).push(Number(m[2]))
   }
   const p=Array.from(keys).sort().join(',')
   if(pattern&&pattern!==p)throw Error('모든 줄에 같은 채널을 입력하세요.')
   pattern=p
 }
 return data
}
$('save').onclick=()=>{
 if(!current)return
 const a=document.createElement('a')
 a.href=URL.createObjectURL(new Blob([JSON.stringify(current,null,2)],{type:'application/json'}))
 a.download='BuildSet-DC-'+Date.now()+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)
}
 let circuits
 fetch('/api/dc/circuits').then(r=>{if(!r.ok)throw Error();return r.json()}).then(c=>{circuits=c;describe(c[$('board').value].edges)}).catch(()=>{$('error').textContent='서버 연결과 로그인 상태를 확인하세요.'})
 $('board').onchange=()=>{reset();$('serial').value='';if(circuits)describe(circuits[$('board').value].edges)}
 for(const id of ['serial','expand','focus'])$(id).oninput=reset
 $('demo').onclick=()=>{
   reset(); $('board').value='uno';$('expand').checked=false;$('focus').value='diagnosis'
   if(circuits)describe(circuits.uno.edges)
   $('serial').value=Array(6).fill('A0=0.00 A1=1023.00 A2=0.00').join('\n')
   $('flag').textContent='합성 예시 · 진단 실행을 눌러 주세요'
 }
 $('go').onclick=async()=>{
   reset()
   const token=epoch
   try{
     const body=JSON.stringify({circuit:$('board').value,readings:parse($('serial').value),expanded:$('expand').checked,focus:$('focus').value})
     $('go').disabled=true;$('flag').textContent='회로 해석과 근거 확인 중…';$('answer').textContent='계산 결과와 답변의 인용을 대조하고 있습니다.'
     const result=await fetch('/api/dc/diagnose',{method:'POST',headers:{'Content-Type':'application/json','x-buildset':'1'},body})
     if(result.status===401)throw Error('세션이 만료됐습니다. 처음으로 돌아가 로그인하세요.')
     if(!result.ok)throw Error('선택한 회로의 채널과 입력을 확인하세요.')
     const obj=await result.json()
     if(token===epoch)show(obj)
   }catch(e){if(token===epoch){reset();$('error').textContent=e.message}}
 }
