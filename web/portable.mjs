// Offline equivalents of the Python adapters for the public Workstation.
// Decimal values use a signed integer coefficient and a power of ten.
import {compareBoards} from './board.mjs'
import {validate} from './engine.mjs'
import {comparePair} from './production.mjs'
export {compareFiles} from './production.mjs'

function decimal(x, shift=0) {
 const [mantissa, exponent=0]=String(x).split('e')
 const [whole, fraction='']=mantissa.split('.')
 return [BigInt(whole+fraction), Number(exponent)+shift-fraction.length]
}
function align(...values){
 const e=Math.min(...values.map(v=>v[1]))
 return [e,...values.map(([n,p])=>n*10n**BigInt(p-e))]
}
function difference(x,y){
 const [,a,b]=align(x,y)
 return a-b
}
function number([n,e]){return Number(String(n)+'e'+e)}
function quantity(raw, allowPackage){
 if(typeof raw!=='string'||raw.length>256)return null
 let t=raw.trim().replaceAll('Ω','Ω').replaceAll('−','-')
 if(allowPackage){
  if(raw.length>128)return null
  t=t.replace(/\/R\d{4}$/,'').trim()
  if(/^\d+(?:\.\d+)?\s*[kKM]$/.test(t))t+='Ω'
 }
 const standard=t.match(/^([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*([mkKM]?)\s*(?:Ω|[oO][hH][mM][sS]?)$/)
 const scales={k:3,K:3,m:-3,M:6}
 if(standard)return decimal(standard[1],scales[standard[2]])
 const code=t.match(/^([+-]?)(\d*)([RrKkM])(\d*)(?:\s*(?:Ω|[oO][hH][mM][sS]?))?$/)
 if(!code||!(code[2]||code[4]))return null
 return decimal(code[1]+(code[2]||'0')+'.'+(code[4]||'0'),scales[code[3]])
}
function bounded(x){return x&&x[0]>=0n&&number(x)<=1e9?x:null}
export function assess(quote,notation){
 const input=bounded(quantity(notation,true))
 const ohms=input?number(input):null
 const reusable=!!input&&difference(input,decimal(ohms))===0n
 const m=quote?.trim().match(/^(higher\s+than|at\s+least|lower\s+than|at\s+most|>=|<=|>|<|≥|≤)\s*(.+)$/i)
 const threshold=m&&quote.length<=256?bounded(quantity(m[2],false)):null
 const raw=m?.[1].toLowerCase().replace(/\s+/g,' ')
 const op=({'higher than':'>','at least':'>=','lower than':'<','at most':'<=','≥':'>=','≤':'<='})[raw]??raw
 const rule=threshold?{kind:op.startsWith('>')?'minimum':'maximum',op,limit:number(threshold),unit:'Ω',quote}:null
 const d=input&&rule?difference(input,threshold):null
 const meets=d===null?null:{'>':d>0n,'>=':d>=0n,'<':d<0n,'<=':d<=0n}[op]
 return {notation,ohms,reusable,rule,meets}
}

// Use the exact decimal interval for both endpoint display and margin decisions.
function interval(volts,tolerance,...limits){
 if(![volts,tolerance].every(Number.isFinite)||tolerance<0)throw Error('전압 범위를 확인하세요.')
 const [v,p]=decimal(Math.abs(volts)),[t,q]=decimal(tolerance)
 const [e,x,delta,...bounds]=align(decimal(volts),[v*t,p+q],...limits)
 return [e,x-delta,x+delta,...bounds]
}
export function voltageSpan(volts,tolerance=0){
 const [e,start,end]=interval(volts,tolerance)
 return [number([start,e]),number([end,e])]
}

// Python Fraction semantics, including ties to even and tiny negative margins.
export function margin(volts,tolerance,low,high){
 if(![volts,tolerance,low,high].every(Number.isFinite)||low>high||tolerance<0)throw Error('전압 범위를 확인하세요.')
 const [e,start,end,l,h]=interval(volts,tolerance,decimal(low),decimal(high),[0n,-6])
 const raw=start-l<h-end?start-l:h-end
 const n=raw<0n?-raw:raw,unit=10n**BigInt(-6-e)
 let rounded=n/unit
 const twice=2n*(n%unit)
 if(twice>unit||(twice===unit&&rounded%2n))rounded++
 return Number(raw<0n?-(rounded||1n):rounded)/1e6
}

export function evaluate(data,state,cache){
 const v=data.voltage, limits={},pulls={},production={}
 for(const l of v.source.rows.filter(x=>x.unit==='V')){
  const group=limits[l.signal]??={}
  group[l.kind]=Math.min(group[l.kind]??Infinity,margin(state.supply,state.tolerance??0,l.low,l.high))
 }
 const rule=data.scope.source.rows.filter(r=>r.unit==='Ω')[0]
 for(const ref of data.scope.pulls){
  const value=state.ohms[ref]
  const row=assess(rule?.quote,data.parts[ref].board.value)
  if(value!=null){
   row.ohms=value
   row.meets=rule?.op==='>'?value>rule.limit:value>=rule?.limit
  }
  if(!rule||!row.rule||['op','kind','limit'].some(k=>rule[k]!==row.rule[k]))row.meets=null
  pulls[ref]=row
 }
 for(const {bom,placement} of data.production_pairs){
  production[bom]=comparePair(data.outputs[bom],data.outputs[placement],{bom:data.origins[bom],placement:data.origins[placement]})
 }
 const output=validate(data,state,cache,limits,pulls,production)
 output.results.fab={...output.results.fab,impact:compareBoards([data.revision[0]],[data.revision[1]])}
 const refs=Object.keys(v.pins).sort()
 const sitesWith=status=>refs.filter(id=>output.results['supply/'+id].status===status)
 const conflicts=sitesWith('conflict')
 output.voltage_event={event:[data.sources.z8.sha256,v.previous,v.mpn,v.rail].join('/'),
  events:Number(conflicts.length>0),conflicts,sites:refs.length,unknown:sitesWith('unknown')}
 return output
}
