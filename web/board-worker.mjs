import {parseBoard,compareBoards} from './board.mjs'
self.onmessage=async({data})=>{
 try{
  const sha256=[],boards=[]
  for(const file of data){
   const bytes=await file.arrayBuffer()
   const hash=await crypto.subtle.digest('SHA-256',bytes)
   sha256.push(Array.from(new Uint8Array(hash),x=>x.toString(16).padStart(2,'0')).join(''))
   boards.push(parseBoard(new TextDecoder('utf-8',{fatal:true}).decode(bytes)))
  }
  self.postMessage({...compareBoards(...boards),sha256})
 }catch{self.postMessage({error:'KiCad 파일 형식, 중복 ID, 공통 심볼 경로를 확인하세요.'})}
}
