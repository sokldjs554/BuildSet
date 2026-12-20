import {assess,margin,voltageSpan} from './portable.mjs'
import {comparePair} from './production.mjs'

function eligible(flags){
 const states={dnp:new Set(),exclude:new Set()}
 const norm=x=>x.toLowerCase().replace(/[ _-]/g,'')
 const marks=['dnp','donotplace','donotpopulate','nostuff']
 for(const [header,raw] of Object.entries(flags)){
  const key=norm(header),v=norm(raw)
  if(!v)continue
  const group=marks.includes(key)?'dnp':['inbom','excludedfrombom','excludefrombom'].includes(key)?'exclude':null
  if(!group)continue
  const yes=['yes','1','true','x'].includes(v)||group==='dnp'&&marks.includes(v)||key!=='inbom'&&v==='excludedfrombom'
  if(!yes&&!['no','0','false'].includes(v))return null
  states[group].add(key==='inbom'?!yes:yes)
 }
 return Object.values(states).some(s=>s.size>1)?null:!Object.values(states).some(s=>s.has(true))
}
export function profileValue(text){
 if(text.length>128)return null
 let s=text.trim()
 const pack=/^R_(\w+?)_\d{4}$|^R\d{4}_([A-Za-z0-9.]+)(?:_\d+(?:\.\d+)?(?:%|W|PPM))*$/.exec(s)
 if(pack)s=pack[1]||pack[2]
 if(/^R\d{4}$/i.test(s))return null
 if(/^\d+,\d{1,2}[kKM]$/.test(s))s=s.replace(',','.')
 if(/^\d+[kKM]R$/.test(s))s=s.slice(0,-1)
 return assess(null,s).ohms
}

function channel(d,q){
 const [board,a,b,r,x,y,pull]=d.channels[q.index],pads=d.boards[board].pads
 const net=(ref,pin)=>{
  const found=(pads[ref]||[]).filter(p=>p.pin===pin)
  return found.length===1?found[0].net:null
 }
 const start=net(...a.split('.')),end=net(...b.split('.')),left=net(r,x),right=net(r,y)
 const stop=status=>({status,path:[]})
 if(![start,end,left,right].every(Boolean))return stop('review')
 const path=[start]
 if(pull){
  const ends=pads[pull]
  if(ends?.length!==2||!ends.some(p=>p.net===start))return stop('review')
  path.push(pull,ends.find(p=>p.net!==start)?.net)
 }
 if(d.rails[start]||(pull?d.rails[end]!=='supply':d.rails[end])||d.rails[path.at(-1)])return stop('blocked')
 if(path.at(-1)!==left||right!==end)return stop('review')
 if(q.mounted===false||q.enabled===false)return stop('blocked')
 if(q.mounted!==true||q.enabled!==true)return stop('review')
 return {status:'reachable',path:[...path,r,end]}
}

// UI accepts at most 5 decimal places, so fixed 12 places preserve the smallest product.
function dc(spec,q){
 if(q.volts==null)return {status:'review',margins:{}}
 const {main,params}=spec
 const margins={operating:margin(q.volts,q.tolerance,main.low,main.high)},missing=[]
 const round=n=>Number(n.toFixed(12))
 if(params.io_rule){
  if(q.io==null)missing.push('io')
  else{
   const [lo,hi]=voltageSpan(q.io,q.io_tolerance)
   margins.io_min_v=round(lo-params.io_rule.min_v)
   margins.io_relative_v=round(voltageSpan(q.volts,q.tolerance)[0]+params.io_rule.offset_v-hi)
  }
 }else if(q.ripple_mv==null)missing.push('ripple')
 else margins.ripple_mvpp=round(params.ripple_max_mv-q.ripple_mv)
 return {status:Object.values(margins).some(v=>v<0)?'violated':missing.length?'review':'within',margins,missing}
}

function channelPairs(board,signal,ref){
 const unique=new Map()
 for(const p of board.pads[ref]||[]){
  if(unique.has(p.pin)&&unique.get(p.pin).net!==p.net)return null
  unique.set(p.pin,p)
 }
 const pads=[...unique.values()],rules=board.binding[ref]||[],result=[]
 for(const {net,pin} of pads){
  if(net!==signal)continue
  const matches=rules.filter(e=>e.pad===pin)
  if(matches.length!==1)return null
  const [here]=matches
  const other=rules.filter(e=>e.gate===here.gate&&e.logical!==here.logical)
  if(other.length!==1||other[0].pad===pin||rules.filter(e=>e.pad===other[0].pad).length!==1)return null
  const ends=pads.filter(p=>p.pin===other[0].pad)
  if(ends.length!==1)return null
  result.push({gate:here.gate,start:pin,end:other[0].pad,net:ends[0].net,line:here.line,other_line:other[0].line})
 }
 return result.length?result:null
}

export function evaluate(d,q){
 if(q.kind==='channel')return channel(d,q)
 if(q.kind==='dc')return dc(d.specs[q.index],q)
 if(q.kind==='signal'){
  const {nets,parts}=d.boards[q.board]
  if(!Object.hasOwn(nets,q.signal))return {rows:null,channels:{}}
  const refs=nets[q.signal].filter(r=>/^R\d+$/.test(r))
  if(refs.some(r=>typeof parts[r]!=='string'))return {rows:null,channels:{}}
  return {channels:Object.fromEntries(refs.map(r=>[r,channelPairs(d.boards[q.board],q.signal,r)])),rows:refs.map(r=>[r,parts[r],Object.keys(nets).filter(n=>n!==q.signal&&nets[n].includes(r)).sort()])}
 }
 if(q.kind==='fields')return {ohms:profileValue(q.notation),fitted:eligible(q.flags)}
 if(q.kind!=='release')throw Error()
 const v=d.releases[q.variant]
 return {mixed:q.bom_rev!==q.pos_rev,issues:comparePair(v[q.bom_rev].bom.rows,v[q.pos_rev].pos.rows,{bom:'head',placement:'head'}).issues}
}
