import {validate} from '../web/engine.mjs'
import {readFileSync} from 'node:fs'
const data=JSON.parse(readFileSync(new URL('../web/facts.json',import.meta.url)))
const {state,prior,custom,altLimit,pulls,pullContext,production,applicability}=JSON.parse(readFileSync(0,'utf8'))
if(custom){
 const {parts,scope,bom}=custom
 const {results}=validate({...data,parts,scope},state,new Map(),undefined,pulls,undefined,applicability)
 const records=scope.pulls.map(ref=>{
  const {design,ohms:assembly,discrepancy,notation}=pulls[ref]
  const result=results['pull/'+ref]
  return {...result,design,assembly,notation,line:bom[ref].line,
   discrepancy,
   status:assembly===null&&result.status!=='excluded'?'unknown':result.status}
 })
 process.stdout.write(JSON.stringify({records,mode:results.mode}))
}else{
 const cache=new Map(prior||[])
 // Evaluate and cite the same source snapshot used by the Python comparator.
 const active=pullContext?{...data,parts:pullContext.parts,scope:pullContext.scope}:data
 const result=validate(active,state,cache,altLimit,pulls,production,pullContext?.applicability)
 process.stdout.write(JSON.stringify({result,memo:[...cache]}))
}
