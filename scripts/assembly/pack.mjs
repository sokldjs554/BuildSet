// Run after KiCad's VRML export. Mesh coordinates and transformations use mm.
import fs from 'node:fs'
import {gzipSync} from 'node:zlib'
import {createHash} from 'node:crypto'
import assert from 'node:assert/strict'
import * as T from 'three'
import {VRMLLoader} from 'three/addons/loaders/VRMLLoader.js'

const [dir,out]=process.argv.slice(2)
const pcb=fs.readFileSync(dir+'/gate.kicad_pcb','utf8')
const hash=createHash('sha256').update(pcb).digest('hex')
const input=pcb.split(/^  \(footprint /m).slice(1).flatMap(row=>{
 const ref=row.match(/fp_text reference "([^"]+)"/)[1]
 return [...row.matchAll(/\(model "\$\{KISYS3DMOD\}\/([^"]+)"/g)].map(m=>[ref,m[1]])
})
const vrml=fs.readFileSync(dir+'/gate.wrl','utf8')
const files=[],geometry=[]
const transforms=[...vrml.matchAll(/Transform \{\s+(?:rotation ([^\n]+)\s+)?translation ([^\n]+)\s+scale ([^\n]+)\s+children\s+\[\s+Inline \{\s+url "vrmodels\/([^"]+)"/g)]
assert.equal(input.length,transforms.length)
const floats=s=>s.trim().split(/\s+/).map(Number)
const placed=transforms.map(([,r,t,s,file],i)=>{
 const [ref,src]=input[i]
 assert.equal(file,src.replace(/\.[^.]+$/,'.wrl'))
 if(!files.includes(file))files.push(file)
 return {ref,src,id:files.indexOf(file),rot:floats(r||'0 0 1 0'),at:floats(t).map(x=>x*2.54),scale:floats(s)}
})
// The LED models put their solid inside a VRML Switch. Extract the indexed
// face shape, omitting the optional wireframe and retaining the source scale.
function solid(text){
 const index=text.indexOf('IndexedFaceSet')
 const start=text.lastIndexOf('Shape {',index)
 let depth=0
 for(let i=start;i<text.length;i++){
  if(text[i]==='{')depth++
  if(text[i]==='}'&&!--depth)return '#VRML V2.0 utf8\n'+text.slice(start,i+1)
 }
 throw Error('Missing solid')
}
function tint(file,mesh){
 let color=mesh.material.color.getHex()
 // Presentation colors for monochrome STEP models and CAD display palettes.
 if(/^(GBH|GPH|Digilent)/.test(file)){
  let root=mesh
  while(root.parent&&root.parent.name!=='TXFM_2')root=root.parent
  color=root.name==='TXFM_3'?0x242932:0xe3bd70
 }
 if(file.startsWith('PS2_'))color=0x747887
 if(file.startsWith('dshp'))color=0x354358
 if(file.startsWith('YTS'))color=({255:0x25262b,16744448:0x40454f,16711935:0x202328})[color]??0xbec3c5
 if(file.startsWith('LED_'))color=({R:0xee4940,G:0x75bb60,Y:0xe7bf48})[file[9]]
 return color
}
const note=console.log
for(const file of files){
 let text=fs.readFileSync(dir+'/vrmodels/'+file,'utf8')
 if(file.startsWith('LED_'))text=solid(text)
 const scene=new VRMLLoader().parse(text,'')
 scene.updateMatrixWorld(true)
 const points=[],triangles=[],indices=new Map()
 scene.traverse(o=>{
  if(!o.isMesh)return
  const g=o.geometry,attr=g.attributes.position,c=tint(file,o),v=new T.Vector3()
  assert.ok(Number.isInteger(c))
  for(let k=0;k<(g.index?.count??attr.count);k++){
   v.fromBufferAttribute(attr,g.index?g.index.getX(k):k).applyMatrix4(o.matrixWorld).multiplyScalar(2.54)
   const pos=v.toArray().map(x=>Math.round(x*10000))
   assert.ok(pos.every(Number.isSafeInteger))
   const key=[...pos,c].join()
   if(!indices.has(key)){indices.set(key,points.length/4);points.push(...pos,c)}
   triangles.push(indices.get(key))
  }
 })
 assert.ok(triangles.length>0&&triangles.length%3===0,file)
 geometry.push({file,points,triangles})
}
const data=JSON.stringify({hash,placed,geometry})
fs.writeFileSync(out,JSON.stringify({gzip:gzipSync(data,{level:9}).toString('base64')}))
note(files.length,placed.length,geometry.reduce((s,g)=>s+g.triangles.length/3,0),'unique triangles')
