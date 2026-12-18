import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {gunzipSync} from 'node:zlib'
import {createHash} from 'node:crypto'
import {copper,curve} from '../web/copper.mjs'
import {parseBoard} from '../web/board.mjs'
const {pcb}=JSON.parse(readFileSync('web/draw.json'))
const expected=JSON.parse(readFileSync('data/sources.json')).gateAkicad_pcb.sha256
const bytes=gunzipSync(Buffer.from(pcb.gzip,'base64'))
const text=bytes.toString()
const model=copper(text)
test('packed data is the pinned KiCad file, with all copper primitives',()=>{
 assert.equal(createHash('sha256').update(bytes).digest('hex'),expected)
 assert.equal(pcb.sha256,expected)
 const count=re=>text.match(re).length
 assert.equal(model.parts.length,count(/^  \(footprint /gm))
 assert.equal(model.tracks.length,count(/^  \((?:arc|segment) /gm))
 assert.equal(model.pads.length,count(/^    \(pad .*\(layers [^)]*\.Cu"/gm))
 assert.equal(model.vias.length,count(/^  \(via /gm))
 assert.equal(model.zones.length,count(/^    \(filled_polygon/gm))
 assert.deepEqual(model.box,{left:100,top:50,right:220,bottom:130})
 assert.deepEqual(model.layers,['F.Cu','In1.Cu','In2.Cu','B.Cu'])
 assert.deepEqual(model.parts.map(p=>p.ref),parseBoard(text).map(p=>p.ref))
})
test('pad transforms, layer assignment, source locations and net membership',()=>{
 const scl=model.pads.filter(p=>p.net==='/UEXT_SCL')
 assert.deepEqual(scl.map(p=>[p.ref,p.pin,p.x,p.y]),[
  ['R26','2',186.8,117.508],['UEXT1','5',186,120.875],['U5','17',186.475,112.4]])
 assert.equal(model.tracks.filter(o=>o.net==='/UEXT_SCL').length,7)
 assert.equal(model.pads.find(o=>o.ref==='R26'&&o.pin==='1').net,'+3V3')
 const lines=text.split('\n')
 for(const o of [...model.pads,...model.vias,...model.tracks])assert.ok(lines[o.line-1].trim().startsWith('('+o.kind+' '))
})
test('non-demo footprint rotation and net changes follow new input',()=>{
 const sample='(kicad_pcb (layers (0 "F.Cu" signal)) (gr_rect (start 0 0) (end 40 50) (layer "Edge.Cuts")) (net 4 "DATA") (footprint "A" (at 5 7 90) (layer "F.Cu") (property "Reference" "X11") (pad "3" smd rect (at 2 1 90) (size 3 4) (layers "F.Cu") (net 4))))'
 const [pad]=copper(sample).pads
 assert.deepEqual([pad.ref,pad.x,pad.y,pad.net],['X11',6,5,'DATA'])
 assert.equal(copper(sample.replace('DATA','CLK')).pads[0].net,'CLK')
 assert.throws(()=>copper(sample.slice(0,-1)))
})
test('arcs through a mid-point retain sweep direction',()=>{
 assert.deepEqual(curve([1,0],[0,1],[-1,0]),[0,0,1,0,Math.PI,false])
 assert.equal(curve([1,0],[0,-1],[-1,0])[5],true)
 assert.equal(curve([0,0],[1,0],[2,0]),null)
})
