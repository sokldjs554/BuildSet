import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {defaults,resolveDevice} from '../web/engine.mjs'
import {evaluate} from '../web/portable.mjs'

const read=p=>JSON.parse(readFileSync(p))
const data=read('web/facts.json'), cases=read('tests/device_cases.json')
test('PCB model cases use the same reviewed document and labels as the local API',()=>{
 const d=structuredClone(data),cache=new Map()
 for(const {label,allow} of [...cases,{label:'\ufeffTXB0108',allow:false},{label:'\u0085TXB0108',allow:true}]){
  d.parts.U5.board.value=label
  const state={...defaults(d),drive:'open-drain'}
  const result=evaluate(d,state,cache)
  assert.deepEqual(result.results,evaluate(d,state,new Map()).results)
  assert.equal(result.applicability.status,allow?'matched':'review')
  assert.equal(result.results.mode.status,allow?'discouraged':'unknown')
  assert.deepEqual(result.conflicts,allow?['R26','R27']:[])
  assert.equal('quote' in result.results['pull/R26'],allow)
 }
})
test('a new PDF fingerprint invalidates cached conditions even when labels are unchanged',()=>{
 const d=structuredClone(data),cache=new Map(),state=defaults(d)
 evaluate(d,state,cache)
 d.sources.g3.sha256='0'.repeat(64)
 const result=evaluate(d,state,cache)
 assert.equal(result.applicability.reason,'unregistered_document')
 assert.deepEqual(result.ran,['pull/R26','pull/R27','mode'])
 assert.deepEqual(result.conflicts,[])
 assert.equal(evaluate(data,state,cache).conflicts.length,2)
 d.sources.g3.sha256=data.sources.g3.sha256
 d.device_rules.push(d.device_rules[0])
 assert.equal(resolveDevice(d).reason,'ambiguous_document')
})
