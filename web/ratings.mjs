import {margin} from './portable.mjs'

// Only accept an unambiguous, horizontal VCC row with explicit MIN/MAX
// coordinates. Never borrow a voltage range from the absolute ratings table.
const operating=/^(?:[\d.]+\s+)?(?:Operating Ranges?|Recommended Operating Conditions)$/i
const absolute=/^(?:[\d.]+\s+)?Absolute Maximum Ratings?$/i
const center=t=>t.x+t.width/2
const box=t=>[t.x,t.y-t.height,t.x+t.width,t.y]
export function extract(items,supply,tolerance){
 const rows=[]
 let ambiguous=false
 const anchors=items.filter(t=>/^Supply Voltage(?:\(\d+\))?$/i.test(t.text))
 const titles=items.filter(t=>operating.test(t.text)||absolute.test(t.text))
 for(const a of anchors){
  const cells=items.filter(t=>Math.abs(a.y-t.y)<=3.5).sort((a,b)=>a.x-b.x)
  if(!cells.some(c=>c.text==='VCC'))continue
  const title=titles.filter(t=>t.y<a.y&&a.y-t.y<100).sort((a,b)=>b.y-a.y)[0]
  if(!title){ambiguous=true;continue}
  const headers=items.filter(t=>t.y>title.y+3&&t.y<a.y-4)
  const one=(ts,name)=>{
   const found=ts.filter(t=>t.text.toUpperCase()===name)
   return found.length===1?found[0]:null
  }
  const context={header:title.text,header_box:box(title),box:box(a),quote:cells.map(c=>c.text).join(' ')}
  if(absolute.test(title.text)){
   rows.push({...context,kind:'absolute'})
   continue
  }
  const [sym,guard,min,max,unit]=['SYMBOL','CONDITIONS','MIN','MAX','UNIT'].map(k=>one(headers,k))
  const heads=[sym,guard,min,max,unit]
  if(heads.some((h,i)=>!h||i>0&&center(h)<=center(heads[i-1]))||one(headers,'RANGE')){
   ambiguous=true;continue
  }
  const near=(cell,index)=>{
   const axis=center(heads[index])
   const gap=Math.min(...heads.filter((_,i)=>i!==index).map(h=>Math.abs(center(h)-axis)))
   return Math.abs(center(cell)-axis)<gap/2
  }
  const col=i=>cells.filter(t=>near(t,i))
  const [vcc]=col(0),[lo]=col(2),[hi]=col(3),[u]=col(4)
  if(![0,2,3,4].every(i=>col(i).length===1)||vcc.text!=='VCC'||u.text!=='V'||
     ![lo,hi].every(t=>/^\d+(?:\.\d+)?$/.test(t.text))||Number(lo.text)>Number(hi.text)){
   ambiguous=true;continue
  }
  const conditions=cells.filter(t=>t.x>vcc.x+vcc.width&&t.x<lo.x).map(t=>t.text).join(' ')
  rows.push({...context,kind:'operating',low:Number(lo.text),high:Number(hi.text),conditions,max_box:box(hi)})
 }
 const candidates=rows.filter(r=>r.kind==='operating')
 const row=candidates[0]
 const status=ambiguous?'unbound_row':!anchors.length?'no_anchors':candidates.length!==1?'no_unique_operating_row':
  !row.conditions?'missing_guard':'candidate'
 const result={rows,status}
 if(status==='candidate'){
  result.operating_max_v=row.high
  result.comparison={margins:{operating:margin(supply,tolerance,row.low,row.high)}}
 }
 return result
}

export async function readPDF(file,page,supply,tolerance){
 const pdf=await import('./pdf.min.mjs')
 pdf.GlobalWorkerOptions.workerSrc=new URL('./pdf.worker.min.mjs',import.meta.url).href
 const bytes=await file.arrayBuffer()
 const sha=await crypto.subtle.digest('SHA-256',bytes)
 const digest=Array.from(new Uint8Array(sha),n=>n.toString(16).padStart(2,'0')).join('')
 const task=pdf.getDocument({data:new Uint8Array(bytes),isEvalSupported:false,disableFontFace:true,useWorkerFetch:false,stopAtErrors:true})
 let timer
 try{
  const read=async()=>{
   const doc=await task.promise
   const pg=await doc.getPage(Number(page))
   const view=pg.getViewport({scale:1})
   if(view.rotation)throw Error()
   const text=await pg.getTextContent()
   if(text.items.length>30000)throw Error()
   const items=text.items.filter(i=>i.str?.trim()).map(i=>{
    const [x,y]=view.convertToViewportPoint(...i.transform.slice(4))
    return {text:i.str.trim(),width:i.width,height:i.height,x,y}
   })
   if(items.filter(i=>/^Supply Voltage/i.test(i.text)).length>40)throw Error()
   return {digest,observations:{page:Number(page),vcc_table:extract(items,supply,tolerance)}}
  }
  return await Promise.race([read(),new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error()),20000)})])
 }finally{clearTimeout(timer);await task.destroy()}
}
