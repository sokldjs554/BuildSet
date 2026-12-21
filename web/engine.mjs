// Portable deterministic baseline. Keep the learner's solver plugins separate.
export function defaults(data) {
 return {mount:{},ohms:{},drive:'unknown',supply:data.voltage.nominal,lot:'',rev:'A'}
}
export function resistance(value) {
 const m=String(value).split('/')[0].trim().match(/^(\d+(?:\.\d+)?)\s*([RkKMΩ]?)(?:Ω|ohms?)?$/)
 return m?Number(m[1])*({k:1e3,K:1e3,M:1e6}[m[2]]??1):null
}
const names=Object.keys
const diff=(a,b)=>[...new Set([...names(a),...names(b)])].filter(k=>JSON.stringify(a[k])!==JSON.stringify(b[k]))
// Mirror buildset/applicability.py for the browser-only Workstation.
export function resolveDevice(data){
 const {driver,device,source}=data.scope
 const part=data.parts[driver],board=part.board
 const sha256=data.sources[source.doc]?.sha256,page=source.page
 const info={device,driver,sha256,page}
 const hold=reason=>({...info,status:'review',reason})
 const matches=(data.device_rules??[]).filter(r=>r.device===device&&r.sha256===sha256&&r.page===page)
 if(!matches.length)return hold('unregistered_document')
 if(matches.length!==1)return hold('ambiguous_document')
 const rule=matches[0]
 Object.assign(info,{manufacturer:rule.manufacturer,revision:rule.revision})
 const labels={pcb:board.value,schematic:part.symbol.value}
 if(data.bom&&Object.hasOwn(data.bom,driver))labels.bom=data.bom[driver].value
 for(const [origin,label] of Object.entries(labels)){
  // Python str.strip also covers NEL and the four ASCII separators, but not BOM.
  if(typeof label!=='string'||!rule.labels.includes(label.replace(/^[\p{White_Space}\x1c-\x1f]+|[\p{White_Space}\x1c-\x1f]+$/gu,'')))
   return hold('unregistered_'+origin+'_label')
 }
 const driverRow=data.bom?.[driver]
 if(driverRow?.package&&!rule.bom_packages.includes(driverRow.package))return hold('unverified_bom_package')
 if(driverRow?.dnp==='DNP')return hold('driver_not_fitted')
 if(!rule.footprints.includes(board.package))return hold('unverified_footprint')
 return {...info,status:'matched',reason:null}
}
export function validate(data,state,cache=new Map(),altLimit,pullChecks,production,applicability=resolveDevice(data)){
 const verified=applicability.status==='matched'
 if(state.tolerance && !altLimit)throw Error('공차 검증에는 로컬 API가 필요합니다.')
 const {parts,scope:s,voltage:v,shipping,revision,identity,variants,outputs}=data
 const ran=[],results={},live=new Set()
 function check(id,inputs,compute){
  const key=JSON.stringify(inputs)
  if(cache.get(id)?.key!==key){
   cache.set(id,{key,result:compute()})
   ran.push(id)
  }
  live.add(id);results[id]=cache.get(id).result
 }
 const device=parts[s.driver].board,connector=parts[s.connector].board
 const rules=s.source.rows.filter(r=>r.unit==='Ω')
 const rule=verified&&rules.length===1&&rules[0].kind==='minimum'&&['>','>='].includes(rules[0].op)?rules[0]:null
 for(const ref of s.pulls){
  const r=parts[ref].board
  const parsed=pullChecks?.[ref]
  const fitted=state.mount[ref]??'unknown',value=pullChecks?parsed?.ohms??null:state.ohms[ref]??resistance(r.value)
  check('pull/'+ref,[r,device,connector,s,fitted,value,parsed,applicability],()=>{
   const paths=r.pads.filter(p=>p.net!==s.rail).flatMap(pin=>
     device.pads.filter(a=>a.net===pin.net).flatMap(a=>
       connector.pads.filter(b=>b.net===a.net).map(b=>({net:a.net,driver:a,connector:b,resistor:pin}))))
   const valid=paths.length===1&&r.pads.some(p=>p.net===s.rail)&&!!rule
   const meets=pullChecks?parsed?.meets:rule?.op==='>='?value>=rule.limit:value>rule?.limit
   const status=fitted==='off'?'excluded':!valid||value===null||typeof meets!=='boolean'?'unknown':meets?'within':'conflict'
   if(!verified)return {ref,status,value,fitted,paths,reason:applicability.reason}
   return {ref,status,value,fitted,paths,threshold:rule?.limit,operator:rule?.op,quote:rule?.quote,source:s.source.doc}
  })
 }
 check('mode',[state.drive,s,device.value,applicability],()=>({status:!verified||state.drive==='unknown'?'unknown':state.drive==='open-drain'?'discouraged':'excluded'}))
 for(const [id,component] of Object.entries(v.pins)){
  check('supply/'+id,[component,v.source,v.rail,v.mpn,state.supply,state.tolerance??0,altLimit],()=>{
   const pin=component.pads.find(p=>p.net===v.rail&&p.role==='VCC')
   const limits=v.source.rows.filter(l=>l.unit==='V'&&l.signal===pin?.role&&component.mpn===v.mpn)
   const margins=limits.map(l=>{
    if(altLimit)return {...l,margin:altLimit[l.signal]?.[l.kind]??null}
    const raw=Math.min(state.supply-l.low,l.high-state.supply)
    const rounded=+raw.toFixed(6)
    return {...l,margin:raw<0 && rounded===0?-0.000001:rounded}
   })
   const covered=['operating','absolute'].every(k=>margins.some(m=>m.kind===k&&Number.isFinite(m.margin)))
   return {ref:id,pin,margins,status:margins.some(m=>m.margin<0)?'conflict':covered?'nominal':'unknown'}
  })
 }
 check('lot',[state.lot,state.rev,shipping],()=>({status:state.rev!=='A'?'outside':!state.lot?'unknown':state.lot<shipping.before?'affected':'later',asBuilt:null}))
 check('fab',revision,()=>{
  const [a,b]=revision
  const fields=diff(a,b).filter(f=>['package','at','layer','value','mpn'].includes(f))
  return {fields,status:a.path&&a.path===b.path?'linked':'unknown',outputs:[...new Set(fields.flatMap(f=>({package:['BOM','스텐실','실장 좌표','AOI'],at:['실장 좌표','AOI'],layer:['스텐실','실장 좌표'],value:['BOM'],mpn:['BOM','발주서']})[f]))]}
 })
 check('scope',identity,()=>identity.slice(0,-1).map(x=>x.doc===identity.at(-1).board?(x.value===identity.at(-1).value?'match':'disagree'):'outside'))
 check('options',variants,()=>variants.map(x=>/\bNA\(/.test(x.row)?'excluded':'fitted'))
 for(const {bom:k,placement:pos} of data.production_pairs){
  if(production){
   check('production/'+k,production[k],()=>production[k])
   continue
  }
  const rows=outputs[k],xy=outputs[pos]
  check('production/'+k,[rows,xy,data.origins],()=>{
   const mounted=names(rows).filter(ref=>rows[ref].dnp!=='DNP')
   const missing=mounted.filter(ref=>!Object.hasOwn(xy,ref))
   const extra=names(xy).filter(ref=>!mounted.includes(ref))
   const ids=[data.origins[pos],data.origins[k]]
   const source_count=ids.every(x=>typeof x==='string'&&x.trim()&&!Object.hasOwn(outputs,x))?new Set(ids).size:null
   return {count:mounted.length,placed:names(xy).length,missing,extra,source_count,independent:source_count,status:missing.length||extra.length||source_count===null?'review':'match'}
  })
 }
 for (const k of cache.keys()) if(!live.has(k)) cache.delete(k)
 const pulls=s.pulls.map(r=>results['pull/'+r])
 const conflicts=pulls.filter(p=>p.status==='conflict').map(r=>r.ref)
 const todo=pulls.map(r=>r.ref+' · '+({unknown:'실장 기록 확인',off:'미실장 지시 확인',on:'실장값 확인'})[r.fitted])
 for(const {bom:k} of data.production_pairs){
  const item=results['production/'+k]
  if(item.status==='review'||item.missing.length||item.extra.length)todo.push(k+' · 생산 자료와 원천 확인')
 }
 if(pulls.some(p=>p.fitted==='off'))todo.push('BOM · 실장 좌표 재발행 확인')
 if(!verified)todo.push(s.driver+' · 모델명과 데이터시트 판본 확인')
 else if(pulls.some(p=>p.status==='unknown'))todo.push('신호 경로와 값 확인')
 if(verified&&results.mode.status!=='excluded')todo.push(state.drive==='unknown'?'구동 방식 확인':'오픈드레인 적합성 검토')
 todo.push('외부 풀업 조건 확인')
 return {results,ran,conflicts,todo,applicability}
}

