import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {gunzipSync} from 'node:zlib'
import {copper} from '../web/copper.mjs'
import {placement} from '../web/assembly.mjs'
import {Vector3,Box3} from '../web/three.mjs'
const json=path=>JSON.parse(readFileSync(path))
const inflate=({gzip})=>gunzipSync(Buffer.from(gzip,'base64')).toString()
const pcb=json('web/draw.json').pcb,text=inflate(pcb),board=copper(text)
const {hash,placed,geometry}=JSON.parse(inflate(json('web/assembly.json')))
test('every assembly instance corresponds to a model in the pinned PCB',()=>{
 assert.equal(board.thickness,1.578)
 assert.equal(hash,pcb.sha256)
 const expected=text.split(/^  \(footprint /m).slice(1).flatMap(block=>{
  const file=block.match(/\(model "\$\{KISYS3DMOD\}\/([^"]+)"/)
  return file?[[block.match(/fp_text reference "([^"]+)"/)[1],file[1]]]:[]
 })
 assert.deepEqual(placed.map(p=>[p.ref,p.src]),expected)
 assert.equal(new Set(placed.map(o=>o.ref)).size,265)
 assert.equal(board.parts.length-placed.length,39)
 const files=Object.keys(json('data/assembly.json').sha256)
 assert.deepEqual([...new Set(placed.map(o=>o.src))].sort(),files.sort())
 assert.equal(geometry.length,31)
 for(const {src,id} of placed)assert.equal(geometry[id].file,src.replace(/\.[^.]+$/,'.wrl'))
 for(const {points,triangles} of geometry){
  assert.ok(points.length&&points.length%4===0&&points.every(Number.isSafeInteger))
  assert.ok(triangles.length&&triangles.length%3===0&&triangles.every(i=>Number.isInteger(i)&&i>=0&&i*4<points.length))
 }
})
test('assembly rotation and model offsets put R26 and the FPGA over the right pads',()=>{
 for(const ref of ['R26','R27','U1','U5']){
  const item=placed.find(o=>o.ref===ref),part=board.parts.find(p=>p.ref===ref)
  const transform=placement(item,160,90),box=new Box3(),v=new Vector3()
  const {points}=geometry[item.id]
  for(let i=0;i<points.length;i+=4)box.expandByPoint(v.fromArray(points,i).multiplyScalar(.0001).applyMatrix4(transform))
  const center=box.getCenter(v)
  assert.ok(Math.abs(center.x+160-(part.left+part.right)/2)<.015,ref)
  assert.ok(Math.abs(90-center.y-(part.top+part.bottom)/2)<.015,ref)
  assert.ok(Math.abs(box.min.z-board.thickness/2)<.02,ref)
  if(ref==='R26')assert.ok(box.max.y-box.min.y>box.max.x-box.min.x)
 }
})
