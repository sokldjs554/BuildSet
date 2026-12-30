'use strict';
const el=id=>document.getElementById(id), field=(form,name)=>el(form).elements.namedItem(name);
let user,base,role;
const roles={admin:'관리자',author:'작성자',reader:'열람자',reviewer:'검토자'};
const states={reviewed:'검토 완료',revise:'수정 요청'};
async function api(path,data){
 const r=await fetch(path,data?{method:'POST',headers:{'content-type':'application/json','x-buildset':'1'},body:JSON.stringify(data)}:{});
 if(!r.ok)throw Error(({401:'로그인 정보를 확인하세요.',409:'이미 사용 중인 이름이거나 검토가 완료됐습니다.',403:'권한 또는 초대 코드를 확인하세요.',404:'대상을 찾을 수 없습니다.',422:'입력 형식과 설계 판본을 확인하세요.',413:'파일 크기를 줄여 주세요.',429:'잠시 후 다시 시도하세요.'})[r.status]||'서버 상태를 확인하세요.');
 return r.json();
}
function task(fn){return async e=>{e.preventDefault();el('notice').textContent='처리 중…';const b=e.submitter||e.currentTarget;b.disabled=true;try{await fn(e);el('notice').textContent=''}catch(err){el('notice').textContent=err.message}finally{b.disabled=false}}}
function put(parent,tag,label){const n=document.createElement(tag);n.textContent=label;parent.append(n);return n}
async function init(selected){
 user=await api('/me');el('entry').hidden=true;el('room').hidden=false;el('exit').hidden=false;
 el('who').textContent=user.org+' / '+user.handle;el('create').hidden=!user.owner;
 el('projects').replaceChildren(...user.projects.map(p=>new Option(p.label,p.id)));
 if(selected)el('projects').value=selected;
 const catalog=await api('/catalog');
 field('run','key').replaceChildren(...Object.entries(catalog).map(([k,n])=>new Option(n,k)));
 await list();
}
async function list(){
 el('ticket').textContent='';el('events').textContent='';el('detail').replaceChildren();el('history').replaceChildren();
 const p=user.projects.find(p=>p.id===el('projects').value);
 el('project').hidden=!p;if(!p)return;
 role=p.access;base='/projects/'+p.id;el('mode').textContent=roles[role];el('admin').hidden=role!=='admin';
 el('run').hidden=!['admin','author'].includes(role);
 const path=base,rows=await api(path+'/runs');if(path!==base)return;
 if(!rows.length)put(el('history'),'small','저장된 검토가 없습니다.');
 for(const r of rows){const b=put(el('history'),'button',r.label);b.className='row';b.append(document.createElement('br'));put(b,'small',r.actor+' · '+new Date(r.made).toLocaleString('ko-KR')+' · '+(states[r.outcome]||'대기'));b.onclick=task(()=>detail(r,path))}
 if(rows.length)await detail(rows[0],path);
}
async function detail(r,path){
 const link=path+'/runs/'+r.id, doc=await api(link);if(path!==base)return;
 const box=el('detail'),report=doc.report||doc;box.replaceChildren();put(box,'strong',r.label);
 if(report.pll){
 const a=report.pll.cases?.[0],c=report.comparison;
 put(box,'p','연결 충돌 '+report.graph.conflicts+'건 · 회로도 핀 차이 '+c.pins.length+'건 · 기준 패드 차이 '+c.pads.length+'건');
 if(c.pins.length)put(box,'pre',JSON.stringify(c.pins.slice(0,3),null,2));
 if(a)put(box,'p','R5 '+a.R_ohm+' Ω · PLL 최저 '+(a.trough_V==null?'부하 미확인':a.trough_V.toFixed(4)+' V')+' · '+({within:'전압 범위 내',outside:'전압 범위 이탈',unknown:'판정 보류'}[a.window]));
 }else{
 const c=report.connections,v=report.electrical.counts;
 put(box,'p',report.project+' · '+report.revision+' / '+(c?'회로도 핀 '+c.checked+'개, 이름 일치 '+c.exact+'개':'회로도 미제공'));
 put(box,'p','전기 조건 · 충족 '+(v.pass||0)+' / 이탈 '+(v.fail||0)+' / 미확인 '+(v.unknown||0)+(Object.keys(v).length?'':' · 적용 규칙 없음'));
 if(report.assembly?.issues.length)put(box,'pre',JSON.stringify(report.assembly.issues.slice(0,3),null,2));
 }
 put(box,'p','검토 완료는 제조 승인을 의미하지 않습니다.');put(box,'a','근거 JSON').href=link;
 if(!r.outcome&&['admin','reviewer'].includes(role)&&r.actor!==user.handle)for(const [outcome,n] of Object.entries(states))put(box,'button',n).onclick=task(async()=>{await api(link+'/decision',{outcome});await list()});
}
el('login').onsubmit=task(async()=>{const d=Object.fromEntries(new FormData(el('login')));if(!d.ticket)delete d.ticket;await api('/login',d);el('login').reset();await init()});
el('exit').onclick=task(async()=>{await api('/logout',{});location.reload()});
el('create').onsubmit=task(async()=>{const p=await api('/projects',{label:field('create','label').value});el('create').reset();await init(p.id)});
el('projects').onchange=task(list);
field('run','scenario').onchange=()=>{const v=field('run','scenario').value;el('upload').hidden=v!=='upload';el('sample').hidden=v!=='catalog';el('current').hidden=['catalog','upload'].includes(v)};
el('run').onsubmit=task(async()=>{
 const data=new FormData(el('run')),scenario=data.get('scenario'),x={label:data.get('label'),scenario},path=base;
 if(scenario==='catalog')x.key=data.get('key');
 else if(scenario==='upload'){x.board={project:el('projects').selectedOptions[0].text,revision:data.get('revision')};for(const k of ['pcb','schematic','bom'])if(data.get(k).size)x.board[k]=await data.get(k).text()}
 else if(data.get('load'))x.load_ma=Number(data.get('load'));
 await api(path+'/runs',x);await list()
});
el('manage').onsubmit=task(async()=>{const x=Object.fromEntries(new FormData(el('manage')));el('ticket').textContent='';if(x.handle){await api(base+'/access',x);el('ticket').textContent='권한을 변경했습니다.'}else{const d=await api(base+'/invite',{access:x.access});el('ticket').textContent='24시간 유효 · 한 번만 사용 '+d.ticket}});
el('audit').onclick=task(async()=>{el('events').textContent=(await api(base+'/audit')).map(e=>e.made.slice(0,19)+' '+e.actor+' '+e.action).join('\n')});
init().catch(()=>{el('entry').hidden=false});
el('rotate').onsubmit=task(async()=>{await api('/password',Object.fromEntries(new FormData(el('rotate'))));location.reload()});
