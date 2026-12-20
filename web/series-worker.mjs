import {parseBoard,advanceSeries} from './board.mjs'
self.onmessage=async({data:files})=>{
 try{
  const pending=new Map(),steps=[],digests=[]
  let before
  for(const file of files){
   const bytes=await file.arrayBuffer()
   const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),n=>n.toString(16).padStart(2,'0')).join('')
   if(digests.includes(hash))throw Error('중복 판본입니다. 각기 다른 파일을 선택하세요.')
   digests.push(hash)
   const after=parseBoard(new TextDecoder('utf-8',{fatal:true}).decode(bytes),true)
   if(before)steps.push(advanceSeries(before,after,pending,digests.length))
   before=after
  }
  self.postMessage({steps,digests,pending:[...pending.values()]})
 }catch(e){self.postMessage({error:e.message})}
}
