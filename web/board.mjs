// Stream top-level KiCad S-expressions. Keep physical source lines, including
// blank lines. Unrelated tracks, zones and embedded libraries are discarded.
const fail=()=>{throw Error('KiCad 형식, 부품 ID와 심볼 경로를 확인하세요.')}
const children=(row,key)=>row.filter(x=>Array.isArray(x)&&x[0]===key)
const field=(row,key)=>children(row,key)[0]?.[1]??''
const at=row=>(children(row,'at')[0]??[]).slice(1,4).filter(x=>x!=='locked').map(x=>{
 if(!/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i.test(x)||!Number.isFinite(+x))fail()
 return +x
})
export function visitBoard(text,types,visit,compact=false){
 if(!/^\s*\(kicad_pcb\s/.test(text))fail()
 visitForms(text,types,visit,compact)
}
export function visitForms(text,types,visit,compact=false){
 const keepPart=new Set(['property','fp_text','pad','attr','uuid','tstamp','path','at','layer'])
 const keepPad=new Set(['net','pinfunction','at'])
 const stack=[]
 let depth=0,line=1,root=false,skipping=false,tokens=0,kept=0
 const regex=/\s+|\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+/gy
 let pos=0
 while(pos<text.length){
  const match=regex.exec(text)
  // Large copper zones contain millions of discarded vertices. Keep a
  // separate allocation budget for parsed forms and cap the scanning work.
  if(!match||++tokens>24000000||(!skipping&&++kept>4500000))fail()
  pos=regex.lastIndex
  const token=match[0],start=line
  for(let i=0;i<token.length;i++)if(token[i]==='\n')line++
  if(/^\s/.test(token))continue
  if(token==='('){
   if(++depth>100)fail()
   if(depth===1){if(root)fail();root=true;continue}
   if(!skipping)stack.push(Object.assign([],{line:start}))
  }else if(token===')'){
   if(depth<1)fail()
   if(depth>1&&!skipping){
    const row=stack.pop()
    if(!row.length)fail()
    row.end=line
    if(stack.length)stack.at(-1).push(row)
    else visit(row)
   }
   if(--depth<skipping)skipping=false
  }else if(!depth)fail()
  else if(depth>1&&!skipping){
   if(!stack.at(-1).length&&(
     depth===2&&!types.has(token)||
     compact&&depth===3&&!keepPart.has(token)||
     compact&&depth===4&&(stack[1][0]!=='pad'||!keepPad.has(token))
   )){
    skipping=depth;stack.pop()
   }else stack.at(-1).push(token.startsWith('"')?token.slice(1,-1).replaceAll('\\"','"'):token)
  }
 }
 if(depth||!root)fail()
}
export function parseBoard(text,track=false){
 const rows=[],nets=new Map()
 visitBoard(text,new Set(['net','footprint','module']),row=>{
    if(row[0]==='net')nets.set(row[1],row[2])
    else{
     if(rows.length>=10000)fail()
     const props=new Map(children(row,'property').map(p=>[p[1],p[2]]))
     for(const p of children(row,'fp_text')){
      if(p[1]==='reference')props.set('Reference',p[2])
      if(p[1]==='value')props.set('Value',p[2])
     }
     const pads=[]
     for(const p of children(row,'pad')){
      const net=children(p,'net')[0]
      if(net?.length>=2)pads.push({pin:p[1],role:field(p,'pinfunction'),net:net.length>2?net.at(-1):nets.get(net[1])??net[1],at:at(p),line:net.line})
     }
     const flags=children(row,'attr')[0]??[]
     const notes=track?children(row,'property').filter(p=>p[1].toLowerCase()==='dnp'&&p[2].trim()).map(p=>[p[1],p[2]]).sort(order):[]
     rows.push({...(track?{population_note:notes.length?notes:false}:{}),dnp_flag:flags.includes('dnp'),exclude_from_bom:flags.includes('exclude_from_bom'),
      exclude_from_pos_files:flags.includes('exclude_from_pos_files'),uuid:field(row,'uuid')||field(row,'tstamp'),path:field(row,'path'),ref:props.get('Reference')??'',
      value:props.get('Value')??'',mpn:props.get('MPN')??'',at:at(row),package:row[1],layer:field(row,'layer'),pads,start:row.line})
    }
 },true)
 if(!rows.length)fail()
 return rows
}
const reads={bom:['ref','package','value','mpn','dnp_flag','exclude_from_bom'],placement:['ref','package','at','layer','dnp_flag','exclude_from_pos_files'],
 stencil:['package','layer','at','pad_positions','dnp_flag'],electrical:['value','connections','dnp_flag']}
const checks=Object.keys(reads).sort()
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b)
function order(a,b){
 for(let i=0;i<Math.min(a.length,b.length);i++)if(a[i]!==b[i])return a[i]<b[i]?-1:1
 return a.length-b.length
}
function inputs(row){
 if(!row)return {}
 const {ref,package:pkg,value,mpn,at,layer,pads}=row
 return {...('population_note' in row?{population_note:row.population_note}:{}),ref,package:pkg,layer,at,mpn,value,dnp_flag:row.dnp_flag??false,
  exclude_from_bom:row.exclude_from_bom??false,exclude_from_pos_files:row.exclude_from_pos_files??false,
  connections:pads.map(p=>[p.pin,p.role,p.net]).sort(order),
  pad_positions:pads.map(p=>p.at).sort(order)}
}
function inspect(part,key){
 const fields='population_note' in part?[...reads[key],'population_note']:reads[key]
 const evidence=Object.fromEntries(fields.map(k=>[k,part[k]]))
 const missing=reads[key].filter(k=>typeof part[k]!=='boolean'&&(!part[k]||!part[k].length))
 if(evidence.at&&![0,2,3].includes(evidence.at.length))missing.push('at')
 return {evidence,missing,status:missing.length?'review':'present'}
}
function index(rows){
 const map=new Map()
 for(const row of rows){
  if(!row.uuid.trim()||map.has(row.uuid))fail()
  map.set(row.uuid,row)
 }
 return map
}
export function compareBoards(before,after){
 const a=index(before),b=index(after),unlinked=[],rows=[],mismatches=[]
 const ids=[...new Set([...a.keys(),...b.keys()])].sort()
 const blocked=new Set(ids.filter(id=>[a.get(id),b.get(id)].some(x=>x&&!x.path.trim())))
 for(const [side,board] of [['before',a],['after',b]])for(const uuid of blocked){
  const item=board.get(uuid)
  if(item)unlinked.push({side,uuid,ref:item.ref,line:item.start})
 }
 const counts={matched:0,removed:0,added:0,ran:0,retired:0,reused:0,full:0}
 for(const uuid of ids){
  if(blocked.has(uuid))continue
  const old=a.get(uuid),next=b.get(uuid)
  if(old&&next&&old.path!==next.path)fail()
  counts[!old?'added':!next?'removed':'matched']++
  const left=inputs(old),right=inputs(next)
  const changes=Object.fromEntries(Object.keys(next?right:left).sort().filter(k=>!same(left[k],right[k])).map(k=>[k,[left[k]??null,right[k]??null]]))
  const ran=[],reused=[],retired=[],actual={}
  for(const key of checks){
   if(!next){retired.push(key);continue}
   const affected=Object.hasOwn(changes,"population_note")||reads[key].some(k=>Object.hasOwn(changes,k))
   if(affected)ran.push(key)
   else reused.push(key)
   actual[key]=inspect(affected?right:left,key)
   if(!same(actual[key],inspect(right,key)))mismatches.push({uuid,check:key})
  }
  counts.full+=next?checks.length:0
  counts.ran+=ran.length;counts.retired+=retired.length;counts.reused+=reused.length
  rows.push({uuid,ref:(next??old).ref,change:!old?'added':!next?'removed':Object.keys(changes).length?'modified':'unchanged',
   before_line:old?.start??null,after_line:next?.start??null,ran,reused,retired,checks:actual,changes})
 }
 if(!counts.matched)fail()
 return {counts,rows,unlinked,coverage:blocked.size?'partial':'complete',matches_full:!mismatches.length,mismatches}
}

// Per-chain review backlog. No disposition is transferred across an identity break.
export function advanceSeries(before,after,pending,revision){
 const left=index(before),right=index(after),blocked=new Set()
 for(const [uid,row] of left)if(right.has(uid)&&right.get(uid).path!==row.path)blocked.add(uid)
 const keep=r=>!blocked.has(r.uuid)
 const delta=compareBoards(before.filter(keep),after.filter(keep))
 if(!delta.matches_full)fail()
 for(const row of delta.unlinked)blocked.add(row.uuid)
 const changed=[]
 for(const uid of blocked){
  const row=right.get(uid)??left.get(uid)
  for(const key of checks)pending.set(uid+'/'+key,{uuid:uid,ref:row.ref,key,review:true,revision})
 }
 for(const r of delta.rows)for(const key of [...r.ran,...r.retired]){
  const id=r.uuid+'/'+key
  if(!pending.get(id)?.review)pending.set(id,{uuid:r.uuid,ref:r.ref,key,revision,review:false})
  changed.push(id)
 }
 return {revision,changed:changed.length,unlinked:blocked.size,pending:pending.size,
  notes:delta.rows.filter(r=>r.changes.population_note).map(r=>r.ref),counts:delta.counts}
}
