import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {defaults,validate} from '../web/engine.mjs'
const data=JSON.parse(readFileSync('web/facts.json'))
const base=defaults(data)
test('conditions, strict inequality, independent mode warning',()=>{
 for(const [ohm,expected] of [[49999,'conflict'],[50000,'conflict'],[50001,'within']]){
  const a=validate(data,{...base,drive:'open-drain',ohms:{R26:ohm},mount:{R27:'off'}})
  assert.equal(a.results['pull/R26'].status,expected)
  assert.equal(a.results['pull/R27'].status,'excluded')
  assert.equal(a.results.mode.status,'discouraged')
 }
})
test('nominal rail, two separate ratings, effective dates and no assumption of field repair',()=>{
 const a=validate(data,{...base,lot:'2024-02-29'})
 assert.equal(a.results.lot.status,'affected')
 assert.equal(a.results.lot.asBuilt,null)
 for(const ref of Object.keys(data.voltage.pins)){
  assert.deepEqual(a.results['supply/'+ref].margins.map(x=>x.margin),[-.8,-1.35])
 }
 assert.equal(validate(data,{...base,lot:'2024-03-01'}).results.lot.status,'later')
 assert.equal(validate(data,{...base,lot:'2024-02-12',rev:'B'}).results.lot.status,'outside')
})
test('scope and production controls',()=>{
 const r=validate(data,base).results
 assert.deepEqual(r.options,['excluded','fitted'])
 assert.deepEqual(r.scope,['outside','match'])
 for(const k of ['dbase','dfull']){
  const x=r['production/'+k+'bom']
  assert.deepEqual([x.missing,x.extra,x.independent],[[],[],1])
 }
 const d=structuredClone(data)
 delete d.outputs.dbasepos.J1
 assert.deepEqual(validate(d,base).results['production/dbasebom'].missing,['J1'])
})
test('renamed hardware, removed connection, new relationship, invalidation',()=>{
 const d=structuredClone(data),cache=new Map()
 d.parts.Z101=d.parts.R26;delete d.parts.R26
 d.scope.pulls[0]='Z101';d.parts.Z101.board.ref='Z101'
 const run=()=>validate(d,base,cache)
 assert.equal(run().results['pull/Z101'].status,'conflict')
 const pin=d.parts.Z101.board.pads.pop()
 const a=run()
 assert.equal(a.results['pull/Z101'].status,'unknown')
 assert.deepEqual(a.ran,['pull/Z101'])
 d.parts.Z101.board.pads.push(pin)
 assert.deepEqual(run().results,validate(d,base).results)
 d.scope.pulls.shift()
 assert.deepEqual(run().results,validate(d,base).results)
 assert.ok(!cache.has('pull/Z101'))
})
test('incremental vs full, 108 transitions including unknown states',()=>{
 const cache=new Map()
 for(const drive of ['open-drain','push-pull','unknown'])
 for(const R26 of ['off','on','unknown'])
 for(const R27 of ['on','off','unknown'])
 for(const supply of [1.7,1.95,1.951,3.3]){
  const s={...base,drive,mount:{R26,R27},supply}
  assert.deepEqual(validate(data,s,cache).results,validate(data,s).results)
 }
})
test('standalone nominal limits preserve tiny violations and reject unsupported tolerance',()=>{
 const row=validate(data,{...base,supply:1.95000001}).results['supply/U2']
 assert.equal(row.status,'conflict')
 assert.equal(row.margins.find(m=>m.kind==='operating').margin,-0.000001)
 assert.throws(()=>validate(data,{...base,tolerance:0.01}),/공차/)
})
test('strict and inclusive boundaries invalidate the pull check; ambiguous evidence abstains',()=>{
 const d=structuredClone(data),cache=new Map(),state={...base,ohms:{R26:50000}}
 const run=()=>validate(d,state,cache).results['pull/R26']
 assert.equal(run().status,'conflict')
 const rules=d.scope.source.rows
 rules[0]={...rules[0],op:'>=',quote:'at least 50 kΩ'}
 assert.equal(run().status,'within')
 rules.push({...rules[0]})
 assert.equal(run().status,'unknown')
})
test('missing lineage keeps both artifacts and raises a review task',()=>{
 const d=structuredClone(data)
 delete d.origins.dbasepos
 d.outputs.dbasepos.C22=d.outputs.dbasepos.C1
 delete d.outputs.dbasepos.C1
 const report=validate(d,base)
 const pair=report.results['production/dbasebom']
 assert.equal(pair.source_count,null)
 assert.deepEqual(pair.missing,['C1'])
 assert.deepEqual(pair.extra,['C22'])
 assert.ok(report.todo.some(item=>item.includes('dbasebom')))
})
