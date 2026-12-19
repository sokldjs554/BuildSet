import {traceQuantity} from './quantity.mjs'
import {parseBoard} from './board.mjs'
// Static deployment. Documents stay in the tab. Only direct source identifiers count.
export function comparePair(bom,placement,origins){
 const ids=Object.values(origins)
 const valid=ids.every(id=>typeof id==='string'&&id.trim())&&origins.bom!=='bom'&&origins.placement!=='placement'&&
  !(origins.bom==='placement'&&origins.placement==='bom')
 const source_count=valid?new Set(ids).size:null
 const missing=[],extra=[],issues=[],coverage={value:0,package:0}
 const dnp=Object.keys(bom).filter(r=>bom[r].dnp==='DNP').sort()
 const expected=new Set(Object.keys(bom).filter(r=>bom[r].dnp!=='DNP'))
 for(const ref of [...new Set([...expected,...Object.keys(placement)])].sort()){
  const a=Object.hasOwn(bom,ref)?bom[ref]:null
  const b=Object.hasOwn(placement,ref)?placement[ref]:null
  const issue=(reason,bom_value=null,placement_value=null)=>issues.push({ref,reason,bom_line:a?.line??null,placement_line:b?.line??null,bom_value,placement_value})
  if(!b){missing.push(ref);issue('missing')}
  else if(!expected.has(ref)){extra.push(ref);issue(a?'dnp_placed':'extra')}
  else for(const k of Object.keys(coverage)){
   const x=a[k]?.trim(),y=b[k]?.trim()
   if(x&&y){coverage[k]++;if(x!==y)issue(k,x,y)}
  }
 }
 return {origins,source_count,independent:source_count,coverage,dnp,missing,extra,issues,count:expected.size,
  placed:Object.keys(placement).length,status:issues.length||!valid?'review':'match'}
}
function invalid(){throw Error('CSV 열, 중복 참조, 따옴표와 DNP 표기를 확인하세요.')}
function* records(text,display=false){
 let start=0,first=1
 let cells=[],value='',quoted=false,closed=false,line=1
 text=text.replace(/\r\n?/g,'\n')+'\n'
 for(let i=0;i<text.length;i++){
  const c=text[i]
  if(quoted){
   if(c==='"'){
    if(text[i+1]==='"'){i++;value+='"'}
    else{closed=true;quoted=false}
   }else{value+=c;if(c==='\n')line++}
  }else if(c===','||c==='\n'){
   if(cells.length>=256)invalid()
   if(c===','||cells.length||value||closed)cells.push(value)
   value='';closed=false
   if(c==='\n'){if(cells.length)yield display?[cells,line,first,text.slice(start,i)]:[cells,line]
    cells=[];line++;first=line;start=i+1}
  }else if(closed)invalid()
  else if(c==='"'){if(value)invalid();quoted=true}
  else value+=c
 }
 if(quoted)invalid()
}
// The engine reports the last physical line of a CSV record, even when a
// quoted field spans lines. Only project the requested records, never re-export them.
export function sourceRows(text,lines){
 const requested=new Set(lines),found=new Map()
 let header
 for(const [cells,end,start,raw] of records(text,true)){
  if(!header){header=cells;continue}
  if(!requested.has(end))continue
  if(cells.length!==header.length)invalid()
  found.set(end,{start,end,raw,cells,header})
  if(found.size===requested.size)break
 }
 if(found.size!==requested.size)throw Error('원문 행을 확인할 수 없습니다.')
 return found
}
export function parseCsv(text,placement=false,problems=[]){
 const out=Object.create(null)
 let headers,key,quantity,count=0
 for(const [cells,line] of records(text)){
  if(!headers){
   headers=cells
   const keys=headers.filter(k=>/^(ref|references?|parts|refdes|designator)$/i.test(k))
   if(keys.length!==1||new Set(headers).size!==headers.length||headers.some(k=>k.trim().toLowerCase()==='dnp'&&k!=='DNP'))invalid()
   const qty=headers.filter(k=>/^(qty|quantity|qnty|count)$/i.test(k.trim()))
   if(!placement&&qty.length>1)invalid()
   quantity=qty[0]
   key=keys[0];continue
  }
  if(cells.length!==headers.length)invalid()
  const row=Object.fromEntries(headers.map((k,i)=>[k,cells[i]]))
  const dnp=row.DNP??''
  if(!['','NO','DNP'].includes(dnp)||placement&&dnp==='DNP')invalid()
  const refs=row[key].split(/[,;\s]+/).filter(Boolean)
  if(!refs.length)invalid()
  if(!placement&&quantity){
   const declared=row[quantity].trim()
   if(declared.length>100)invalid()
   if(!/^\d{1,12}(?:\.0+)?$/.test(declared)||Number(declared)!==refs.length){
    problems.push({ref:row[key],reason:'quantity',bom_line:line,placement_line:null,bom_value:declared,placement_value:String(refs.length)})
   }
  }
  for(const ref of refs){
   if(Object.hasOwn(out,ref)||++count>20000||ref.length>160)invalid()
   out[ref]={line,dnp,qty:quantity&&!placement?row[quantity].trim():null,mpn:row.MPN??'',value:row.Value??row.Val??'',package:row.Footprint??row.Package??''}
  }
 }
 if(!headers||!placement&&!count)invalid()
 return out
}
export async function compareFiles(binding,body){
 const {origin,...scope}=binding.bom
 const keys=['bom','placement','previous','pcb'].filter(k=>body.has(k))
 let size=0
 for(const key of ['bom','placement','previous','pcb']){
  const src=binding[key]
  if(!keys.includes(key)&&!src&&['previous','pcb'].includes(key))continue
  if(!src||!keys.includes(key)||!src.revision||!src.project||!src.variant||
     src.project!==scope.project||src.variant!==scope.variant||
     (src.revision!==scope.revision)!==(key==='previous'))
    throw Error('기판·판본·조립 사양이 일치하지 않아 비교를 보류했습니다. 이전 BOM만 다른 판본을 지정하세요.')
  size+=body.get(key).size
 }
 if(size>12*1024*1024||body.get('bom').size+body.get('placement').size+(body.get('previous')?.size??0)>2*1024*1024)
  throw Error('CSV 합계 2 MiB, 기판 포함 합계 12 MiB 이하만 가능합니다.')
 const files={},sha256={},problems=[]
 for(const key of keys){
  const buffer=await body.get(key).arrayBuffer()
  const hash=await crypto.subtle.digest('SHA-256',buffer)
  sha256[key]=Array.from(new Uint8Array(hash),b=>b.toString(16).padStart(2,'0')).join('')
  const text=new TextDecoder('utf-8',{fatal:true}).decode(buffer)
  if(key==='pcb')files.pcb=parseBoard(text).map(({ref,start})=>({ref,start}))
  else files[key]=parseCsv(text,key==='placement',key==='bom'?problems:[])
 }
 if(files.pcb&&!files.pcb.some(r=>r.ref&&Object.hasOwn(files.bom,r.ref)))throw Error('현재 BOM과 PCB에서 공통 참조를 찾지 못해 비교를 보류했습니다.')
 const result=comparePair(files.bom,files.placement,{bom:origin,placement:binding.placement.origin})
 if(problems.length){result.issues.push(...problems);result.status='review'}
 const trace=traceQuantity({...files,pos:files.placement,issues:result.issues,sourceCount:result.source_count})
 const sources=JSON.parse(JSON.stringify(binding,(_,v)=>v===null?undefined:v))
 return {...result,...trace,sources,scope,sha256}
}
// Re-encode a pinned export, then swap one fitted reference with a DNP.
// This synthetic training input is kept separate from the original drawings.
export function trainingPair(data){
 const pair=data.production_pairs.find(p=>Object.values(data.outputs[p.bom]).some(r=>r.dnp==='DNP'))
 if(!pair)return null
 const rows=data.outputs[pair.bom],placed={...data.outputs[pair.placement]}
 const removed=Object.keys(placed).sort()[0]
 const added=Object.keys(rows).sort().find(k=>rows[k].dnp==='DNP')
 delete placed[removed]
 placed[added]=rows[added]
 function encode(items,isBom){
  const lines=[isBom?'Ref,Value,Package,DNP':'Ref,Value,Package']
  for(const [ref,r] of Object.entries(items)){
   const cells=[ref,r.value,r.package]
   if(isBom)cells.push(r.dnp)
   lines.push(cells.map(x=>'"'+String(x??'').replaceAll('"','""')+'"').join(','))
  }
  return lines.join('\n')+'\n'
 }
 return {bom:encode(rows,true),placement:encode(placed,false),origin:pair.origin,removed,added}
}
