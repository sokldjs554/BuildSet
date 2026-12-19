// The guide stores only a dismissal flag. Measurements are opt-in and tab-local.
let guideVisible=true
try{guideVisible=localStorage.getItem('buildset.guide.v1')!=='seen'}catch{}
function dismissGuide(){
 guideVisible=false
 try{localStorage.setItem('buildset.guide.v1','seen')}catch{}
 $('#quickStart')?.remove()
}
function firstStep(){
 if(!guideVisible||page!=='main'||location.hash||revision||focus||view==='assembly')return ''
 return `<div id=quickStart><button onclick="openGuide()">부품 선택 → 조건 검토 → 재검증 → 인계</button>
 <button aria-label="첫 사용 안내 닫기" onclick="dismissGuide()">×</button></div>`
}
function openGuide(){
 dismissGuide()
 showBox('검토 시작과 용어',`<div class="stack guideSteps">
 <div><b>01　조립 조건</b><p>부품을 선택하고 이번 조립에서만 장착 여부를 바꿉니다. 재검증 후 남은 경고와 제외된 검사를 확인하세요.</p>
 <div class="row wrap">${res.map(id=>btn(id+' 위치',`closeBox();focusPart('${id}')`)).join('')}
 ${btn('조건 검토',"closeBox();go('main');conditions()",'primary')}</div></div>
 <div><b>02　변경 분석</b><p>공급 전압과 공차를 입력해 동작 범위를 확인하거나, 같은 판본의 부품표와 배치 파일을 대조하세요.</p>
 <div class="row wrap">${btn('전압 검증',"closeBox();go('change','power')")}${btn('생산 대조',"closeBox();go('change','production')")}</div></div>
 <div><b>03　근거 확인과 인계</b><p>원문에서 판정 근거를 확인하고 실제 장착 기록처럼 담당자가 확인할 항목을 남기세요.</p>
 <div class="row wrap">${btn('선택 부품 원문',"closeBox();setView('source')")}${btn('검토·인계',"closeBox();go('review')")}</div></div>
 <details><summary>풀업 · 구동 방식 · DNP · 원천</summary>${busTerms()}${productionTerms()}</details>
 <details id=measurement><summary>사용성 평가 · 이 탭에서 시간 측정</summary>
 <p>동의를 받은 뒤 시작하세요. 준비 후 첫 조작부터 하단의 측정 종료를 누를 때까지 측정합니다. 조작 횟수는 포인터를 누르거나 키를 누른 횟수입니다. 입력값, 파일명, 참가자 정보는 수집하지 않습니다. 새로고침하면 기록이 사라집니다.</p>
 <div class="row wrap">${btn('측정 준비','armTrial()')}${trials.length?btn('기록 JSON 저장','saveTrials()')+btn('기록 지우기','clearTrials()'):''}</div>
 <div id=trialHistory>${trials.map((t,n)=>`<p>과제 ${n+1}　${(t.duration_ms/1000).toFixed(2)}초 · 조작 ${t.actions}회</p>`).join('')}</div></details></div>`)
}
function busTerms(){
 return '<p><b>풀업 저항</b>은 신호선을 전원에 연결해 아무도 신호를 보내지 않을 때 높은 전압을 유지합니다.</p><p><b>구동 방식</b>은 신호를 만드는 방법입니다. 오픈드레인은 낮은 전압만 직접 만들고, 푸시풀은 높은 전압과 낮은 전압을 모두 만듭니다.</p>'
}
function productionTerms(){
 return '<p><b>DNP · 미실장</b>은 기판에 자리가 있어도 이번 조립에서는 장착하지 않는다는 뜻입니다.</p><p><b>원천</b>은 파일을 만든 설계나 작업 기록입니다. 같은 설계에서 내보낸 두 파일은 근거 1건으로 세고, 서로 다른 내용은 따로 확인합니다.</p>'
}
function voltageEvidence(){
 const s=data.voltage.source
 const rows=s.rows.filter(r=>r.signal==='VCC')
 const link=citation(s.doc,'데이터시트 원문 보기 · '+s.page+'쪽','page='+s.page)
 return `<div class=ratingTools>${link}${btn('새 PDF 불러와 대조','openRatings()')}</div>
 <details id=ratingBasis><summary>적용 근거 확인 · VCC 정격표</summary>
 <p>판정에는 정상 동작 범위를 사용합니다. 절대최대 정격은 손상 위험을 확인할 때 사용합니다.</p>
 ${rows.map(r=>`<section><b>${r.kind==='operating'?'정상 동작':'절대최대'}　${r.low} ~ ${r.high} V</b>
 <p>${safe(r.quote)}</p></section>`).join('')}
 <small>${safe(data.voltage.mpn)} · Winbond ${s.page}쪽에서 추출한 문구</small></details>`
}

let trial=null
const trials=[]
function armTrial(){
 closeBox()
 trial={start:null,actions:0,steps:[]}
 $('#guide').textContent='측정 취소'
 flash('다음 조작부터 측정합니다. 답변과 근거 제시 후 하단에서 종료하세요.')
}
function recordAction(event){
 if(!trial||!event.isTrusted||event.target.closest?.('#guide,#stopTrial')||event.repeat)return
 const now=performance.now()
 if(trial.start===null){
  trial.start=now
  $('#guide').textContent='● 측정 종료'
  $('#stopTrial').hidden=false
 }
 const stage=modal.open?'dialog':page==='main'?(focus||view):page==='change'?changeCase:page
 if(trial.steps.at(-1)?.stage!==stage&&trial.steps.length<200)
  trial.steps.push({stage,offset_ms:Math.round(now-trial.start)})
 trial.actions++
}
document.addEventListener('pointerdown',recordAction,true)
document.addEventListener('keydown',recordAction,true)
function guideAction(){
 if(!trial)return openGuide()
 if(trial.start!==null){
  trials.push({duration_ms:Math.round(performance.now()-trial.start),actions:trial.actions,steps:trial.steps})
  flash('측정 종료 · '+(trials.at(-1).duration_ms/1000).toFixed(2)+'초 · 사용 안내에서 저장')
 }else flash('측정 준비를 취소했습니다.')
 trial=null
 $('#stopTrial').hidden=true
 $('#guide').textContent='사용 안내'
}
function clearTrials(){
 trials.length=0
 openGuide()
 $('#measurement').open=true
}
function saveTrials(){
 const url=URL.createObjectURL(new Blob([JSON.stringify({schema:1,trials},null,2)],{type:'application/json'}))
 const link=document.createElement('a')
 link.href=url;link.download='BuildSet-session.json';link.click()
 setTimeout(()=>URL.revokeObjectURL(url),1000)
}
