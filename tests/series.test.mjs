import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {createHash} from 'node:crypto'
import {advanceSeries,parseBoard} from '../web/board.mjs'

test('A custom DNP annotation reopens checks without overriding the native flag',()=>{
 const board=v=>parseBoard('(kicad_pcb (footprint "X" (path "/x") (uuid A) (property "DNP" "'+v+'") (fp_poly (pts (xy 0 0))) (pad "1" smd rect (at 1 2) (net 1 "VDD"))))',true)
 const pending=new Map(),a=board('DNP'),b=board('')
 assert.equal(a[0].dnp_flag,false)
 assert.equal(a[0].pads[0].net,'VDD')
 assert.equal(advanceSeries(a,b,pending,2).changed,4)
 assert.equal(advanceSeries(b,b,pending,3).pending,4)
})

test('Five pinned boards agree with the Python ledger',{skip:!process.env.DEEP_RAW},()=>{
 const data=JSON.parse(readFileSync('data/deep.json'))
 const {steps}=JSON.parse(readFileSync('reports/deep/history.json'))
 const pending=new Map()
 let last
 for(const [i,s] of steps.entries()){
  const bytes=readFileSync(process.env.DEEP_RAW+'/'+s.source)
  assert.equal(createHash('sha256').update(bytes).digest('hex'),data[s.source].sha256)
  const parts=parseBoard(bytes.toString(),true)
  if(last){
   const row=advanceSeries(last,parts,pending,i+1)
   assert.equal(row.pending,s.pending)
   assert.equal(row.changed,s.pair_only)
   assert.deepEqual(row.notes,s.note_changes)
   assert.deepEqual(row.counts,s.counts)
  }
  last=parts
 }
})
