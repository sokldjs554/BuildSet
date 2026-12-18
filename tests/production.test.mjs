import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {parseCsv,comparePair,trainingPair} from '../web/production.mjs'
const data=JSON.parse(readFileSync('web/facts.json'))
const origins={bom:'export',placement:'export'}
test('quoted grouped references preserve source lines and prototype-like keys',()=>{
 const b=parseCsv('References,Value,Footprint\r\n"R2, R3","2""k\n2",R\r\n__proto__,1,C')
 assert.equal(b.R2.line,3)
 assert.equal(b.R3.value,'2"k\n2')
 assert.equal(b.__proto__.line,4)
 for(const csv of ['Ref\nR2\nR2','Ref,Ref\nx,x','Ref\n"R2','Ref,dnp\nR2,','Ref,DNP\nR2,Y','Ref,Val\nR2'])assert.throws(()=>parseCsv(csv))
})
test('equal placement totals do not conceal swapped references',()=>{
 const x=trainingPair(data)
 const a=comparePair(parseCsv(x.bom),parseCsv(x.placement,true),origins)
 assert.equal(a.count,a.placed)
 assert.equal(a.source_count,1)
 assert.deepEqual(a.missing,[x.removed])
 assert.deepEqual(a.extra,[x.added])
 assert.equal(a.status,'review')
})
test('both MicroDuck exports retain discrepancy detection within each source',()=>{
 for(const {bom,placement} of data.production_pairs){
  const b=data.outputs[bom],p=data.outputs[placement]
  assert.equal(comparePair(b,p,origins).status,'match')
  for(const ref of Object.keys(p)){
   const copy={...p}
   delete copy[ref]
   const report=comparePair(b,copy,origins)
   assert.deepEqual(report.missing,[ref])
   assert.equal(report.source_count,1)
   for(const key of ['value','package']){
    copy[ref]={...p[ref],[key]:'changed'}
    const diff=comparePair(b,copy,origins)
    assert.deepEqual(diff.issues.map(i=>[i.ref,i.reason]),[[ref,key]])
    assert.equal(diff.status,'review')
    assert.equal(diff.source_count,1)
   }
  }
 }
})
test('unknown or cyclic provenance still flags mismatches',()=>{
 for(const ids of [{bom:null,placement:null},{bom:'placement',placement:'bom'}]){
  const a=comparePair({R9:{}},{},ids)
  assert.equal(a.source_count,null)
  assert.deepEqual(a.missing,['R9'])
 }
})
test('quantity is the per-row design count, independent of placement',()=>{
 for(const qty of ['2','2.0','2.5','','3','-1','2e0']){
  const issues=[]
  parseCsv('Quantity,Ref,DNP\n'+qty+',R1 R2,\n1,R3,DNP',false,issues)
  assert.deepEqual(issues.map(x=>[x.reason,x.bom_line]),['2','2.0'].includes(qty)?[]:[['quantity',2]])
 }
 assert.throws(()=>parseCsv('Qty,Count,Ref\n1,1,R1'))
})
