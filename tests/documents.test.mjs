import {test} from 'node:test'
import assert from 'node:assert/strict'
import {extract} from '../web/ratings.mjs'
import {parseBoard,compareBoards} from '../web/board.mjs'

const table=[
 ['Operating Ranges',2,10],['SYMBOL',50,32],['CONDITIONS',100,32],
 ['MIN',150,38],['MAX',180,38],['UNIT',210,32],['Supply Voltage',2,56],
 ['VCC',50,56],['active',100,56],['2.3',150,56],['3.6',180,56],['V',210,56],
].map(([text,x,y])=>({text,x,y,width:10,height:8}))
test('candidate requires operating context, units, aligned bounds and a single row',()=>{
 const row=extract(table,3.5,0.05)
 assert.equal(row.comparison.margins.operating,-0.075)
 for(const text of ['V','MAX','SYMBOL','active','VCC','Operating Ranges','3.6']){
  assert.equal(extract(table.filter(i=>i.text!==text),3,0).comparison,undefined)
 }
 const wrong=table.map(i=>i.text==='3.6'?{...i,x:160}:i)
 assert.equal(extract(wrong,3,0).comparison,undefined)
 assert.equal(extract([...table,table[6]],3,0).comparison,undefined)
 const absolute=table.map(i=>i.text==='Operating Ranges'?{...i,text:'Absolute Maximum Ratings'}:i)
 assert.equal(extract(absolute,3,0).comparison,undefined)
})
const legacy='(module "Lib:P" (fp_text reference R9) (at 2 3) (tstamp abc) (path /abc) (pad "1" smd rect (net 1) (at 0 2)))'
const board='(kicad_pcb\n (net 1 "A")\n '+legacy+'\n (footprint "LOGO" (uuid art)))'
test('partial reports never link unbound rows',()=>{
 const rows=parseBoard(board)
 assert.equal(rows[0].start,3)
 const report=compareBoards(rows,parseBoard(board.replace('"A"','"B"')))
 assert.equal(report.unlinked.length,2)
 assert.equal(report.rows.length,1)
 assert.equal(report.coverage,'partial')
 assert.deepEqual(report.rows[0].ran,['electrical'])
 assert.equal(report.matches_full,true)
 for(const other of [board.replace('/abc','/other'),board.replace('abc','xyz'),board.replace('art','abc')]){
  assert.throws(()=>compareBoards(rows,parseBoard(other)))
 }
})
test('malformed or excessive source nesting is rejected',()=>{
 for(const source of [board+')',board.slice(0,-1),board+board,board.replace('"A"','"A'),'(kicad_pcb '+'('.repeat(101)+')'.repeat(102)])assert.throws(()=>parseBoard(source))
})

test('assembly flags invalidate only dependent outputs on addition and removal',()=>{
 const flags={dnp:['bom','electrical','placement','stencil'],exclude_from_bom:['bom'],exclude_from_pos_files:['placement'],smd:[]}
 const a=parseBoard(board)
 for(const [flag,expected] of Object.entries(flags)){
  const b=parseBoard(board.replace('(path /abc)',`(path /abc) (attr ${flag})`))
  for(const pair of [[a,b],[b,a]]){
   const report=compareBoards(...pair)
   assert.equal(report.matches_full,true)
   assert.deepEqual(report.rows[0].ran,expected)
   for(const c of Object.values(report.rows[0].checks))
    assert.ok(!c.missing.some(f=>f==='dnp_flag'||f.startsWith('exclude_from_')))
  }
 }
})

import {reconcile} from '../web/cells.mjs'
test('decimal loss, extra text, absent cells and worker errors require review',()=>{
 const compare=(value,err)=>reconcile('1.95',value,[0,0,10,10],null,err)
 assert.equal(compare('1.95').decision,'accept')
 for(const value of ['195','1.950','1.95 V','1,95','','-1.95',null])
  assert.equal(compare(value).decision,'review')
 assert.equal(compare('1.95','timeout').decision,'review')
 assert.equal(compare(null,'unavailable').errors.ocr,'unavailable')
})
