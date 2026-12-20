// A disposable worker per page. Only the bundled engine and model are requested.
importScripts('./tesseract-core-lstm.wasm.js')
self.onmessage=async ({data:images})=>{
 try{
  const response=await fetch('./eng.traineddata.gz')
  if(!response.ok)throw Error()
  let bytes=new Uint8Array(await response.arrayBuffer())
  if(bytes[0]===31 && bytes[1]===139){
   const stream=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))
   bytes=new Uint8Array(await new Response(stream).arrayBuffer())
  }
  const engine=await TesseractCore()
  engine.FS.writeFile('eng.traineddata',bytes)
  engine.FS.writeFile('/config','tessedit_pageseg_mode 6\n')
  const api=new engine.TessBaseAPI()
  if(api.Init(null,'eng',1,'/config')!==0)throw Error()
  api.SetVariable('tessedit_pageseg_mode','6')
  const readings=[]
  for(const image of images){
   engine.FS.writeFile('/input',new Uint8Array(image))
   if(api.SetImageFile(1,0)===1||api.Recognize(null)!==0)throw Error()
   readings.push(api.GetUTF8Text().trim())
   api.Clear()
  }
  self.postMessage(readings)
 }catch(e){self.postMessage(null)}
}
