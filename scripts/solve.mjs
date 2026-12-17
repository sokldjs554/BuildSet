import {validate, resistance} from '../web/engine.mjs'
import {readFileSync} from 'node:fs'
const data=JSON.parse(readFileSync(new URL('../web/facts.json',import.meta.url)))
const {state,prior,custom,altLimit}=JSON.parse(readFileSync(0,'utf8'))
if(custom){
 const {parts,scope,bom}=custom
 for(const ref of scope.pulls) state.ohms[ref]=resistance(bom[ref].value)
 const {results}=validate({...data,parts,scope},state)
 const records=scope.pulls.map(ref=>{
  const design=resistance(parts[ref].board.value)
  const assembly=resistance(bom[ref].value)
  const result=results['pull/'+ref]
  return {...result,design,assembly,line:bom[ref].line,
   discrepancy:assembly==null||design==null?null:design!==assembly,
   status:assembly===null&&result.status!=='excluded'?'unknown':result.status}
 })
 process.stdout.write(JSON.stringify({records,mode:results.mode}))
}else{
 const cache=new Map(prior||[])
 const result=validate(data,state,cache,altLimit)
 process.stdout.write(JSON.stringify({result,memo:[...cache]}))
}
