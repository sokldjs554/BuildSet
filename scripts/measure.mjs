import {readFileSync,writeFileSync} from "node:fs";
import {validate,defaults} from "../web/engine.mjs";
import {isDeepStrictEqual} from "node:util";
const facts=JSON.parse(readFileSync("web/facts.json"));
const cache=new Map(), rows=[];
for(const drive of ['unknown','push-pull','open-drain'])
for(const R26 of ['unknown','on','off'])
for(const R27 of ['unknown','on','off'])
for(const supply of [1.7,1.95,1.951,3.3]){
 const state={...defaults(facts),drive,mount:{R26,R27},supply}
 const start=performance.now(), full=validate(facts,state), t=performance.now()
 const sel=validate(facts,state,cache), end=performance.now()
 rows.push({drive,R26,R27,supply,executed:sel.ran,all:full.ran.length,match:isDeepStrictEqual(full.results,sel.results),fullMs:t-start,incrementalMs:end-t})
}
const r=validate(facts,defaults(facts)).results
const controls=[
 {name:'Separate board',expected:'outside',actual:r.scope[0]},
 {name:'Matched scope',expected:'match',actual:r.scope[1]},
 {name:'NA with quantity',expected:'excluded',actual:r.options[0]},
 {name:'Other option',expected:'fitted',actual:r.options[1]},
 ...['dfullbom','dbasebom'].map(name=>{
   const p=r['production/'+name]
   return {name,expected:0,actual:p.missing.length+p.extra.length}
 })
]
const supply=Object.entries(r).filter(([id])=>id.startsWith('supply/'))
const paths=facts.scope.pulls.map(id=>r['pull/'+id].paths[0])
const report={node:process.version,peakKiB:process.resourceUsage().maxRSS,rows,controls,paths,supply:supply.map(([id,p])=>[id,p.status,p.margins.map(l=>l.margin)]),artifacts:r.fab.outputs,origins:r['production/dfullbom'].independent}
writeFileSync('reports/engine.json',JSON.stringify(report,null,1)+'\n')
if(rows.some(a=>!a.match)||controls.some(x=>x.expected!==x.actual))process.exitCode=1

