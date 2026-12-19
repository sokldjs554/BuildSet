import test from 'node:test'
import assert from 'node:assert/strict'
import {sourceRows,parseCsv} from '../web/production.mjs'
import {voltageSpan,margin} from '../web/portable.mjs'

test('applied voltage interval and worst margin share exact decimal endpoints',()=>{
 for(const [v,t,a,b,m] of [[1.8,.05,1.71,1.89,.01],[1.8,.06,1.692,1.908,-.008],[2.2,0,2.2,2.2,-.25],[1.95,0,1.95,1.95,0],[1.7,0,1.7,1.7,0]]){
  assert.deepEqual(voltageSpan(v,t),[a,b])
  assert.equal(margin(v,t,1.7,1.95),m)
 }
 assert.deepEqual(voltageSpan(1.9,1e-8),[1.899999981,1.900000019])
 assert.throws(()=>voltageSpan(NaN))
 assert.throws(()=>voltageSpan(1,-.1))
})
test('source extraction handles blanks, grouped references, multiline CSV and escaped quotes',()=>{
 const text='References,Value,DNP\r\n\r\n"R1,R2","10k,\r\n""1%""",\r\nC1,1n,DNP'
 const parsed=parseCsv(text)
 assert.equal(parsed.R1.line,4)
 const rows=sourceRows(text,[parsed.R2.line,parsed.C1.line])
 assert.deepEqual(rows.get(4),{header:['References','Value','DNP'],cells:['R1,R2','10k,\n"1%"',''],start:3,end:4,raw:'"R1,R2","10k,\n""1%""",'})
 assert.equal(rows.get(5).raw,'C1,1n,DNP')
 for(const n of [1,2,3,6])assert.throws(()=>sourceRows(text,[n]))
})
