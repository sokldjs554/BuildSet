'use strict';
const $=s=>document.getElementById(s), text=(id,t)=>$(id).textContent=t;
const api='/api/knowledge/', fixed=(n,k=3)=>n==null?'미확인':n.toFixed(k);
const count=obj=>Object.values(obj).reduce((a,b)=>a+b,0);
const el=(tag,t,cls)=>{const e=document.createElement(tag);if(t!==undefined)e.textContent=t;if(cls)e.className=cls;return e};
const num=['load_ma','ripple_mvpp','frequency_hz','offset_mv','cap_factor'];
let historyData={seq:0,revisions:[]};
function table(headers,rows){
 const section=el('div',undefined,'scroll'),table=el('table'),tr=el('tr');
 headers.forEach(k=>tr.append(el('th',k)));table.append(tr);
 for(const values of rows){let r=el('tr');for(const v of values)r.append(el('td',v??'—'));table.append(r)}
 section.append(table);return section
}
async function call(path,data){
 const r=await fetch(api+path,data===undefined?{cache:'no-store'}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
 if(!r.ok)throw Error(({409:'판본이 변경됐습니다. 새로고침 후 다시 확인하세요.',413:'기록 크기가 제한을 초과했어.',422:'입력 형식, 판본, 파일 또는 저장 기록을 확인하세요.',503:'저장소에 연결할 수 없습니다.'})[r.status]||'요청 실패 '+r.status);
 return r.json()
}
async function inputs(){
 const input={mode:$('mode').value,scenario:$('scenario').value};
 for(const k of num){
  if(!$(k).reportValidity()||(!$(k).value&&k!=='load_ma'))throw Error('입력 수치를 확인하세요.');
  input[k]=$(k).value===''?null:+$(k).value
 }
 for(const k of ['pcb','xml','bom']){
  let f=$(k).files[0];if(f){input[k]=await f.text();if(k==='bom')input.bom_revision='A'}
 }
 return input
}
function show({report:r,conditions:c,graph_sha256:h}){
 const {pins,pads,parts,schematic_pins}=r.comparison,issues=r.bom.issues,p=r.pll;
 $('stats').replaceChildren(...[['그래프 노드',count(r.graph.nodes)],['검증 관계',count(r.graph.edges)],['회로도 핀',schematic_pins],['내부 신호 충돌',r.graph.conflicts]].map(([k,n])=>{let m=el('div',k,'metric');m.append(el('b',n.toLocaleString('en-US')));return m}));
 text('state',r.status==='source_difference'?'원본 차이 발견 · 검토 보류':'원본 대조 일치 · 실물 확인 필요');
 text('origin',(r.sources.bom_kind==='design_export'?'설계 BOM':'사용자 지정 Rev A BOM')+' · '+r.bom.match+' / '+r.bom.checked+' 일치');
 text('coverage','회로도 핀 차이 '+pins.length+'건　·　기준 PCB 패드 차이 '+pads.length+'건　·　부품 차이 '+parts.length+'건　·　BOM 차이 '+issues.length+'건');
 $('coverage').append(el('p',r.kicad?'KiCad 원본 · 미연결 '+r.kicad.opens+'건 · 회로도 대조 오류 '+r.kicad.parity+'건 · 상세 이격 '+r.kicad.drc.clearance+'건 · 유형 '+r.kicad.drc.footprint_type_mismatch+'건 · 제외 '+r.kicad.excluded+'건':'변경 설계에는 원본 KiCad DRC·ERC 결과를 적용하지 않았다.','minor'));
 let list=[...pins.map(x=>['회로도 핀',x.ref+'.'+x.pin,x.schematic,x.logical,x.physical.join(', ')]),
 ...pads.map(x=>['기준 패드',x.ref+'.'+x.pin,x.pcb,x.graph,'PCB '+(x.line||'—')]),
 ...parts.map(x=>['부품',x.ref,x.sch_value,x.pcb_value,x.result]),
 ...issues.map(x=>['BOM',x.ref,x.bom?.value,x.pcb_value,x.fields.join(', ')])];
 $('findings').replaceChildren(...(list.length?[table(['대조','대상','기준','관측','패드 신호 / 상세'],list)]:[]));
 text('tag',p.advisory_match?'초기 출하분 공지와 설계값 일치':(p.cases?'가정과 실장 구분 필요':'계산 보류'));
 text('links',(p.links||[]).map(x=>x.ref+'.'+x.pin+' ('+x.line+'행)').join(' · '));
 let out=$('filter');out.replaceChildren();
 if(p.cases){
  let [x]=p.cases;
  out.append(el('p',p.observed_ohms+' Ω 적용  ·  공칭 '+fixed(p.nominal_uF)+' µF  ·  '+c.frequency_hz+' Hz  ·  '+c.ripple_mvpp+' mVpp  ·  '+(c.load_ma==null?'부하 미확인':c.load_ma+' mA')));
  out.append(table(['R5','차단 kHz','출력 mVpp','최저 V','최고 V','전압 창'],p.cases.map(t=>[t.R_ohm+' Ω',fixed(t.fc_Hz/1000),fixed(t.out_mVpp),fixed(t.trough_V,5),fixed(t.peak_V,5),({within:'범위 안',outside:'범위 밖',unknown:'보류'})[t.window]])));
  out.append(el('p','허용 '+p.voltage_window.join(' ~ ')+' V　·　'+(x.window==='unknown'?'전류를 입력하면 전압을 계산한다.':x.window==='outside'?'현재 가정에서 전압 범위를 벗어난다.':'현재 가정에서 전압 범위 안에 있다.'),x.window==='within'?'ok':'warning'));
 }else out.append(el('p','적용 조건을 확인해야 한다. '+p.reason,'warning'));
 let tx=$('electrical');tx.replaceChildren();
 if(r.txb.signals){let paths=r.txb.signals.flatMap(x=>x.direct.map(y=>[x.ref+'.'+x.pin,x.net,y.resistor,y.rail,y.nominal,y.reasons.join(', ')]));
 tx.append(el('p','TXB0108 신호 '+r.txb.signals.length+'핀 · 직접 저항 '+paths.length+'개 · 실측 전압 및 저항 범위 확인 필요'));
 if(paths.length)tx.append(table(['핀','신호','저항','전원','Ω','보류 사유'],paths))}
 else tx.append(el('p','변경된 입력에 대한 부품·단자 조건을 확인할 때까지 TXB 판정을 보류한다.'));
 text('notice','표시 결과 · '+({original:'입력 설계',r5_22:'R5 변경 가정',dual_fault:'U5.17 동시 오기'})[c.scenario]+'　/　그래프 '+h.slice(0,12)+'　/　시험 조건으로 계산한 결과입니다.');
}
function downloads(){
 const key=$('to').value;let d=$('downloads');d.replaceChildren();text('diff','');
 if(!key)return;
 for(const [part,title] of [['document','전체 기록 JSON'],['graph','그래프 JSON'],['report','보고서 JSON']]){
 let a=el('a',title);a.href=api+'export/'+key+'/'+part;d.append(a)}
}
async function openReview(key){
 const doc=await call('export/'+key+'/document');
 const result=await call('review/'+key);
 for(const k of [...num,'scenario','mode'])$(k).value=doc.inputs[k]??'';
 for(const k of ['bom','pcb','xml']){
  const d=new DataTransfer();
  if(doc.inputs[k]!=null)d.items.add(new File([doc.inputs[k]],'saved-'+k));
  $(k).files=d.files;
 }
 $('label').value=historyData.revisions.find(r=>r.id===key)?.label||'Rev A';
 show(result)
}
async function refresh(){
 let s=historyData=await call('history');
 const label=id=>s.revisions.find(r=>r.id===id)?.label||'없음';
 text('active','활성 판본 · '+label(s.head)+'　/　저장본 '+s.revisions.length+'개');
 for(let field of ['from','to']){
  const select=$(field);select.replaceChildren();
  for(let r of s.revisions)select.add(new Option(r.label+' · '+r.id.slice(0,7),r.id))
 }
 if(s.revisions.length>1)$('from').selectedIndex=1;
 $('events').replaceChildren(table(['순번','작업','대상','시각 UTC'],s.events.map(e=>[e.seq,e.action,label(e.head),e.at])));
 downloads()
}
function selected(id='to'){let k=$(id).value;if(!k)throw Error('먼저 검토 기록을 저장하세요.');return k}
async function run(fn){
 const controls=[...document.querySelectorAll('button,input,select')];
 controls.forEach(b=>b.disabled=true);text('notice','처리 중…');
 try{await fn();if($('notice').textContent==='처리 중…')text('notice','완료 · 결과 표는 마지막으로 조회하거나 검증한 조건을 표시합니다.')}
 catch(e){text('notice',e.message);text('state','요청 실패 · 이전 결과 유지')}
 finally{controls.forEach(b=>b.disabled=false)}
}
function on(id,fn){$(id).onclick=()=>run(fn)}
const evaluate=async()=>show(await call('evaluate',await inputs()));
on('evaluate',evaluate);on('refresh',refresh);
on('reset',async()=>{for(let id of [...num,'pcb','xml','bom'])$(id).value=$(id).defaultValue;$('scenario').selectedIndex=0;$('mode').selectedIndex=0;await evaluate()});
for(const action of ['save','import'])on(action==='save'?'save':'restore',async()=>{
 let data={seq:historyData.seq,label:$('label').value};
 if(action==='save')data.inputs=await inputs();
 else{const f=$('file').files[0];if(!f)throw Error('전체 기록 JSON을 선택하세요.');const raw=await f.text();
 // Preserve original JSON bytes for duplicate-key validation on the server.
 JSON.parse(raw);const res=await fetch(api+'import',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data).slice(0,-1)+',"document":'+raw+'}'});
 if(!res.ok)throw Error('복원 실패 · 형식, 원본, 판정 또는 현재 판본을 확인하세요.');await refresh();await openReview(historyData.head);return}
 show(await call(action,data));await refresh()
});
on('read',async()=>await openReview(selected()));
on('compare',async()=>{let r=await call('diff/'+selected('from')+'/'+selected());
 text('diff','부품 변경 '+r.parts.length+'건 · 패드 연결 변경 '+r.pads.length+'건\n입력 변경 '+(r.changed_inputs.join(', ')||'없음')+'\n영향 가능 검사 '+(r.affected_checks.join(', ')||'없음')+'\n검증 결과 변경 '+(r.changed_checks.join(', ')||'없음')+'\n'+[...r.parts,...r.pads].map(x=>JSON.stringify(x)).join('\n'))});
for(const action of ['activate','withdraw'])on(action,async()=>{await call('activate',{seq:historyData.seq,key:action==='activate'?selected():null});await refresh()});
$('to').onchange=downloads;
run(async()=>{await refresh();if(historyData.head){$('to').value=historyData.head;downloads();await openReview(historyData.head)}else await evaluate()});
