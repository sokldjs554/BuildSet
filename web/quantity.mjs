// Shared by the browser and the local service. A rule describes observed
// document changes. No combination of rows proves a human's intent.
function groups(rows){
 const byLine=new Map()
 for(const [ref,r] of Object.entries(rows)){
  if(!byLine.has(r.line))byLine.set(r.line,[])
  byLine.get(r.line).push(ref)
 }
 return byLine
}
const numeric=s=>/^\d{1,12}(?:\.0+)?$/.test(s??'')?Number(s):null
const componentFields=['value','package','mpn']
function samePart(a,b){
 return componentFields.some(k=>a[k]?.trim())&&
  componentFields.every(k=>(a[k]??'').trim()===(b[k]??'').trim())
}
const actions={
 bom:['BOM','설계','원문 행의 참조 목록과 설계 수량을 대조하고 수량 열의 의미를 확인'],
 purchase:['발주서·자재 소요표','구매','이 BOM을 사용한 발주가 있다면 기판당 수량, 생산 대수와 여유분을 구분해 재산정'],
 change:['설계 변경서·회로도','설계','삭제·추가·재번호 부여 여부를 승인된 변경 명세 및 회로도와 대조'],
 cad:['PCB 원본','설계','해당 참조의 풋프린트와 심볼 연결을 확인하고 BOM 제외 설정 대조'],
 assembly:['조립 사양서·작업 지시서','생산','DNP 적용 판본과 실장 지시 확인'],
 placement:['실장 좌표·장비 프로그램','생산','누락·초과 참조와 배치 파일 생성 시점 대조'],
 aoi:['AOI 검사 목록','품질','실장 대상이 변경된 경우 검사 위치와 제외 목록 검토'],
 stencil:['스텐실·페이스트 도면','생산','패드 또는 개구부 변경이 확인된 경우 도면 판본 검토'],
 export:['내보내기 설정·이력','설계','동일한 CAD 판본과 사양에서 생성됐는지 확인하고 필터·수량 산식 대조']
}
const titles={
 invalid:'수량 형식 확인 필요',unknown:'수량과 참조 개수 불일치',qty_only:'참조는 같고 수량이 바뀜',
 retained:'참조 목록 변경 후 이전 수량 유지',split:'이전 행의 참조가 다른 행으로 이동',
 dnp:'미실장 조건 변경 동반',ambiguous:'이전 BOM 행 대응 불확실',prior_error:'이전 행의 수량도 불일치',
 retained_pcb:'BOM에서 빠진 참조가 현재 PCB에 존재',retained_pos:'BOM에서 빠진 참조가 배치 파일에 존재',
 current_gap:'현재 BOM 참조와 실장 자료의 차이 동반',changed_part:'부품 사양 변경 동반'
}
export function traceQuantity({bom,pos,previous=null,pcb=null,issues,sourceCount}){
 const current=new Map(Object.entries(bom)),placed=new Map(Object.entries(pos))
 const old=new Map(Object.entries(previous??{}))
 const nowLines=groups(bom),oldLines=groups(previous??{})
 const related=new Map(),footprints=new Map(),tasks=new Map()
 for(const r of pcb??[]){
  if(!footprints.has(r.ref))footprints.set(r.ref,[])
  footprints.get(r.ref).push(r.start)
 }
 for(const x of issues)if(x.reason!=='quantity'){
  if(!related.has(x.ref))related.set(x.ref,[])
  related.get(x.ref).push(x.reason)
 }
 // An old group split across rows must not be counted as multiple deletions.
 const destinations=new Map()
 for(const [ref,r] of old)if(current.has(ref)){
  if(!destinations.has(r.line))destinations.set(r.line,new Set())
  destinations.get(r.line).add(current.get(ref).line)
 }
 const traces=[]
 for(const issue of issues){
  if(issue.reason!=='quantity')continue
  const line=issue.bom_line,refs=nowLines.get(line)
  const declared=numeric(issue.bom_value)
  const ids=[...new Set(refs.filter(k=>old.has(k)).map(k=>old.get(k).line))].sort((a,b)=>a-b)
  const beforeLine=ids.length===1?ids[0]:null
  const targets=new Set(['bom','purchase'])
  const add=(...keys)=>keys.forEach(k=>targets.add(k))
  const observations=[],hypotheses=[]
  let code='unknown',before=null,removed=[],added=[],dnpChanges=[]
  const split=beforeLine!==null&&destinations.get(beforeLine).size>1
  if(previous){
   if(beforeLine===null){
    code='ambiguous'
    observations.push(ids.length?'현재 행이 여러 이전 행에 걸쳐 있습니다.':'이전 BOM에 공통 참조가 없습니다.')
    add('change')
   }else{
    const prior=oldLines.get(beforeLine)
    const q=old.get(prior[0]).qty??null
    before={line:beforeLine,declared:q,count:prior.length}
    added=refs.filter(k=>!old.has(k))
    const shared=refs.filter(k=>old.get(k)?.line===beforeLine)
    dnpChanges=shared.filter(k=>(old.get(k).dnp==='DNP')!==(current.get(k).dnp==='DNP'))
    const partMatch=shared.every(k=>samePart(old.get(k),current.get(k)))
    if(split){
     code='split'
     observations.push('이전 행이 여러 행으로 나뉘어 개별 삭제를 추정하지 않습니다.')
     add('change','export')
    }else{
     removed=prior.filter(k=>!current.has(k))
     if(!partMatch){
      const difference=shared.some(k=>componentFields.some(f=>(old.get(k)[f]??'').trim()!==(current.get(k)[f]??'').trim()))
      code=difference?'changed_part':'ambiguous'
      observations.push(difference?'동일 참조의 값·패키지·품번 중 변경된 항목이 있습니다.':'부품값·패키지·품번 근거가 부족합니다.')
      add('change','cad')
     }else if(q==null){
      code='ambiguous';observations.push('이전 BOM에 비교할 수량 열이 없습니다.')
     }else if(numeric(q)!==prior.length){
      code='prior_error';observations.push('이전 행에서도 설계 수량이 참조 개수와 다릅니다.')
      add('export')
     }else if(!removed.length&&!added.length&&!dnpChanges.length){
      code='qty_only'
      observations.push('두 행의 참조 집합과 부품 표기, DNP 상태가 일치합니다.')
      hypotheses.push('수량 편집, 집계 산식 또는 발주 단위 변환 이력을 확인하세요.')
      add('export')
     }else if(declared===numeric(q)&&!dnpChanges.length){
      code='retained'
      hypotheses.push('참조 변경 뒤 수량이 갱신되지 않았거나 참조가 잘못 편집됐을 수 있습니다.')
     }
    }
    if(removed.length||added.length)add('change','cad','placement','aoi')
    if(dnpChanges.length){
     code='dnp'
     observations.push('같은 참조의 DNP 상태가 달라졌습니다. 설계 참조 수에는 DNP도 포함됩니다.')
     add('assembly','placement','aoi')
    }
   }
  }
  const evidence=[...refs,...removed].map(ref=>{
   const item=current.get(ref),prior=old.get(ref),lines=footprints.get(ref)??[]
   return {ref,bom_line:item?.line??null,previous_line:prior?.line??null,
    current_dnp:item?item.dnp==='DNP':null,previous_dnp:prior?prior.dnp==='DNP':null,
    placement_line:placed.get(ref)?.line??null,pcb_lines:pcb?lines:null,issues:related.get(ref)??[]}
  })
  const gaps=evidence.filter(e=>e.issues.length)
  if(gaps.length){
   add('placement','assembly','aoi')
   if(code==='unknown')code='current_gap'
   if(gaps.some(e=>e.issues.includes('package')))add('cad','stencil')
   observations.push('관련 참조 중 '+gaps.length+'곳에 별도 배치 차이가 있습니다.')
  }
  if(refs.some(k=>current.get(k).dnp==='DNP'))add('assembly')
  if(removed.some(k=>placed.has(k))){
   if(code==='retained')code='retained_pos'
   observations.push('이전 참조가 현재 BOM에는 없고 배치 파일에는 남아 있습니다.')
   hypotheses.push('BOM 누락 또는 이전 배치 파일 재사용 가능성을 구분하세요.')
  }
  if(pcb){
   const missing=refs.filter(k=>!footprints.has(k))
   if(missing.length){observations.push('현재 PCB에서 BOM 참조 '+missing.length+'개를 찾지 못했습니다.');add('cad','change')}
   if(evidence.some(e=>e.pcb_lines.length>1)){
    observations.push('PCB에 중복 참조가 있어 단일 위치로 연결할 수 없습니다.');add('cad')
   }
   if(removed.some(k=>footprints.has(k))){
    if(code==='retained'||code==='retained_pos')code='retained_pcb'
    observations.push('BOM에서 빠진 참조가 현재 PCB에 남아 있습니다. 참조명만으로 동일 부품이나 실장 여부를 확정할 수 없습니다.')
    hypotheses.push('BOM 내보내기 누락 또는 의도적 제외 여부를 확인하세요.')
   }else if(removed.length)observations.push('빠진 참조는 현재 PCB에서도 찾지 못했습니다. 승인된 삭제인지 확인하세요.')
  }
  if(declared===null){code='invalid';add('export');hypotheses.length=0}
  if(!hypotheses.length)hypotheses.push(declared===null?'수량 열의 단위와 숫자 표기를 확인하세요.':'수량 오기, 참조 누락 및 집계 기준 차이를 현재 근거만으로 구분할 수 없습니다.')
  if(!previous){
   observations.push('이전 BOM이 없어 변경 시점을 알 수 없습니다. 같은 사양의 이전 BOM을 첨부해 대조하세요.')
   add('export')
  }
  if(sourceCount===1)add('export')
  for(const key of targets){
   if(!tasks.has(key)){
    const [document,owner,action]=actions[key]
    tasks.set(key,{key,document,owner,action,bom_lines:[]})
   }
   tasks.get(key).bom_lines.push(line)
  }
  traces.push({code,title:titles[code],cause_status:'unconfirmed',line,declared:issue.bom_value,count:refs.length,
   delta:declared===null?null:declared-refs.length,previous_lines:ids,before,removed,added,dnp_changes:dnpChanges,
   evidence,observations,hypotheses,review_keys:[...targets]})
 }
 return {basis:'design_references_including_dnp',traces,reviews:[...tasks.values()]}
}
