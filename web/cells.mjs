// Keep the printed decimal representation. OCR cannot nominate a different row.
export function reconcile(native,text,box,preview,error){
 const match=/^\d+(?:\.\d+)?$/.test(native)&&text===native&&!error
 return {decision:match?'accept':'review',values:{native,ocr:text||''},errors:error?{ocr:error}:{},
  source:{unit:'V',box},preview}
}

async function render(pg,box){
 const scale=6,pad=2.5
 const [x,y,r,b]=box
 const canvas=document.createElement('canvas')
 const width=Math.ceil((r-x+2*pad)*scale),height=Math.ceil((b-y+2*pad)*scale)
 if(!(width>0&&height>0&&width<=1024&&height<=512))throw Error()
 canvas.width=width
 canvas.height=height
 const ctx=canvas.getContext('2d')
 await pg.render({canvasContext:ctx,viewport:pg.getViewport({scale}),transform:[1,0,0,1,(pad-x)*scale,(pad-y)*scale]}).promise
 const blob=await new Promise(resolve=>canvas.toBlob(resolve))
 return {image:await blob.arrayBuffer(),preview:canvas.toDataURL().split(',')[1]}
}

export async function checkCells(pg,cells){
 let worker,timer,texts,error
 const images=[]
 try{
  for(const [,box] of cells)images.push(await render(pg,box))
  worker=new Worker(new URL('./cell-worker.js',import.meta.url))
  texts=await new Promise((resolve,reject)=>{
   timer=setTimeout(()=>reject(Error('timeout')),15000)
   worker.onmessage=e=>resolve(e.data)
   worker.onerror=e=>{e.preventDefault();reject(Error('worker'))}
   worker.postMessage(images.map(x=>x.image))
  })
  if(!Array.isArray(texts)||texts.length!==cells.length)throw Error()
 }catch(e){error=e.message==='timeout'?'timeout':'unavailable'}
 finally{clearTimeout(timer);worker?.terminate()}
 return cells.map(([native,box],i)=>reconcile(native,texts?.[i],box,images[i]?.preview,error))
}
