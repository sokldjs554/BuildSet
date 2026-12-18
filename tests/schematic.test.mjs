import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {gunzipSync} from 'node:zlib'
import {createHash} from 'node:crypto'
import {schematic} from '../web/schematic.mjs'

const packed=JSON.parse(readFileSync('web/draw.json')),data=gunzipSync(Buffer.from(packed.sch.gzip,'base64'))
const manifest=JSON.parse(readFileSync('data/sources.json'))
const model=schematic(data.toString(),packed.sch.project)
const symbol=r=>model.parts.find(p=>p.ref===r)
const pin=(r,n)=>symbol(r).pins.find(p=>p.pin===n)
const members=g=>g.contacts.map(c=>c.ref+'.'+c.pin).sort()
test('sheet is the original source, not a cached drawing',()=>{
 assert.equal(createHash('sha256').update(data).digest('hex'),manifest.gateAkicad_sch.sha256)
 assert.equal(packed.assets.sch,undefined)
 assert.deepEqual(model.size,[420,594])
 assert.deepEqual([model.libraryCount,model.parts.length,model.wires.length,model.junctions.length,model.labels.length,
  model.buses.length,model.noConnect.length,model.images.length],[45,559,1638,390,397,612,7,12])
 assert.ok(model.parts.every(p=>p.ref))
 assert.equal(model.groups.filter(g=>g.contacts.length).length,287)
 assert.equal(model.groups.reduce((n,g)=>n+g.contacts.length,0),1192)
})
test('symbol transforms, project path, mirrored IC and branch boundaries',()=>{
 assert.equal(symbol('R26').raw,'R33')
 assert.equal(symbol('R27').raw,'R34')
 assert.deepEqual(pin('R26','2').at,[30.48,261.62])
 assert.deepEqual(pin('U5','17').at,[104.14,259.08])
 const scl=pin('R26','2').group,sda=pin('R27','2').group
 assert.deepEqual(members(scl),['R26.2','U5.17','UEXT1.5'])
 assert.deepEqual(members(sda),['R27.2','U5.16','UEXT1.6'])
 assert.equal(scl.name,'/UEXT_SCL')
 assert.equal(pin('R26','1').group.name,'+3V3')
 assert.equal(pin('R5','1').group.name,'VDD_CORE')
 assert.equal(pin('R5','1').group.contacts.length,63)
 assert.equal(pin('R5','2').group.name,'/VDD_PLL')
 const lines=data.toString().split('\n')
 for(const p of model.parts){
  assert.match(lines[p.line-1],/^  \(symbol /)
  assert.match(lines[p.definition-1],/^    \(symbol /)
  for(const q of p.pins)assert.match(lines[q.definition-1],/^        \(pin /)
 }
})
const mock=(extra='',refs='')=>`(kicad_sch (uuid top) (paper "A4")
 (lib_symbols (symbol "Test" (symbol "Test_2_1" (pin passive line (at 2 1 0) (length 1) (name "Q") (number "9")))))
 (symbol (lib_id "Test") (at 9 5 90) (unit 2) (uuid own)
  (property "Reference" "OLD" (at 9 5 0))
  (instances (project "test" (path "/old" (reference "F1")) (path "/top" (reference "T9") (unit 2)) ${refs})))
 (wire (pts (xy 5 3) (xy 11 3))) (wire (pts (xy 7 2) (xy 7 4)))
 (label "SIDE" (at 7 2 0)) (label "SIDE" (at 20 15 0))
 ${extra})`
test('independent input, crossings, junctions, distant labels and ambiguous instance',()=>{
 const a=schematic(mock(),'test')
 assert.deepEqual(a.pins[0].at,[8,3])
 assert.equal(a.pins[0].ref,'T9')
 assert.equal(a.pins[0].group,a.wires[0].group)
 assert.notEqual(a.wires[0].group,a.wires[1].group)
 assert.equal(a.wires[1].group,a.labels[1].group)
 const b=schematic(mock('(junction (at 7 3))'),'test')
 assert.equal(b.wires[0].group,b.wires[1].group)
 assert.equal(schematic(mock('','(path "/top" (reference "F2"))'),'test').parts[0].ref,null)
 assert.equal(schematic(mock(),'other').parts[0].ref,null)
 assert.throws(()=>schematic(mock('(sheet (at 0 0))'),'test'))
 assert.throws(()=>schematic(mock().slice(0,-1),'test'))
})
