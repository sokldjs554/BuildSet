import {visitForms} from './board.mjs'
import {curve} from './copper.mjs'

const all=(a,k)=>a.filter(v=>Array.isArray(v)&&v[0]===k)
const one=(a,k)=>all(a,k)[0]||[]
const value=(a,k)=>one(a,k)[1]??''
const number=n=>{
 if(n==null||!Number.isFinite(+n)||Math.abs(+n)>1e6)throw Error('회로도 좌표 오류')
 return +n
}
const xy=(r,k='at')=>one(r,k).slice(1,3).map(number)
const degrees=r=>number(one(r,'at')[3]??0)
const unescapeText=s=>s.replace(/\\([nrt\\])/g,(_,a)=>({n:'\n',r:'\r',t:'\t','\\':'\\'})[a])
const round=v=>Math.round(v*1e6)/1e6
function transform(sym){
 const [cx,cy]=xy(sym),a=degrees(sym)*Math.PI/180
 const c=Math.cos(a),s=Math.sin(a),m=value(sym,'mirror')
 return ([x,y])=>[round(cx+(m==='y'?-1:1)*(c*x-s*y)),round(cy-(m==='x'?-1:1)*(s*x+c*y))]
}
const fontSize=r=>number(value(one(one(r,'effects'),'font'),'size')||1.27)
function label(r,text,at,vertical=false){
 const effects=one(r,'effects'),j=one(effects,'justify')
 return {text:unescapeText(text),at,vertical,size:fontSize(r),line:r.line,
  bold:one(effects,'font').includes('bold'),hidden:effects.includes('hide')||value(effects,'hide')==='yes',
  align:j.includes('left')?'left':j.includes('right')?'right':'center',
  base:j.includes('bottom')?'bottom':j.includes('top')?'top':'middle'}
}
function shape(r,map=p=>p){
 const kind=r[0],stroke=one(r,'stroke'),w=number(value(stroke,'width')||0)||.16
 const common={kind,w,fill:value(one(r,'fill'),'type'),style:value(stroke,'type'),line:r.line}
 const pt=k=>map(xy(r,k))
 if(kind==='circle')return {...common,center:pt('center'),radius:number(value(r,'radius'))}
 if(kind==='arc')return {...common,arc:curve(pt('start'),pt('mid'),pt('end')),points:[pt('start'),pt('end')]}
 if(kind==='rectangle')return {...common,points:[pt('start'),pt('end')]}
 if(kind==='bus_entry'){
  const [x,y]=pt('at'),[dx,dy]=xy(r,'size')
  return {...common,points:[[x,y],[x+dx,y+dy]]}
 }
 return {...common,points:all(one(r,'pts'),'xy').map(p=>map([number(p[1]),number(p[2])]))}
}
function instantiate(r,library,project,root){
 const lib=value(r,'lib_id'),def=library.get(lib)
 if(!def)throw Error('내장 기호 정의 누락 '+lib)
 const paths=all(one(r,'instances'),'project').filter(p=>p[1]===project)
  .flatMap(p=>all(p,'path')).filter(p=>p[1]==='/'+root)
 const instance=paths.length===1?paths[0]:[]
 const ref=value(instance,'reference').trim()||null
 const unit=number(value(instance,'unit')||value(r,'unit')||1)
 const props=all(r,'property'),prop=k=>props.find(p=>p[1]===k)?.[2]||''
 const origin=xy(r),map=transform(r),power=!!one(def,'power').length||!!ref?.startsWith('#PWR')
 const blocks=all(def,'symbol').filter(b=>{
  const [,u,style]=b[1].match(/_(\d+)_(\d+)$/)||[]
  return (+u===0||+u===unit)&&(+style===0||+style===+(value(r,'convert')||1))
 })
 const part={lib,unit,ref,raw:prop('Reference'),value:prop('Value'),uuid:value(r,'uuid'),origin,
  power,line:r.line,end:r.end,definition:def.line,shapes:[],texts:[],pins:[],bounds:[...origin,...origin]}
 const include=([x,y])=>{
  const z=part.bounds
  z[0]=Math.min(z[0],x);z[1]=Math.min(z[1],y);z[2]=Math.max(z[2],x);z[3]=Math.max(z[3],y)
 }
 const pn=one(def,'pin_names'),numbers=one(def,'pin_numbers')
 for(const block of blocks)for(const row of block.slice(2)){
  const kind=row[0]
  if(kind==='pin'){
   const [x,y]=xy(row),ang=degrees(row)*Math.PI/180,len=number(value(row,'length'))
   const at=map([x,y]),tip=map([x+len*Math.cos(ang),y+len*Math.sin(ang)])
   const pin=value(row,'number'),name=value(row,'name')
   const source=all(r,'pin').find(v=>v[1]===pin)
   part.pins.push({at,tip,pin,name,ref,unit,part,line:source?.line??r.line,definition:row.line,
    type:row[1],style:row[2],hidden:row.includes('hide'),numSize:fontSize(one(row,'number')),nameSize:fontSize(one(row,'name')),
    showNumber:!numbers.includes('hide'),showName:!pn.includes('hide')&&name!=='~',offset:number(value(pn,'offset')||0)})
   include(at);include(tip)
  }else if(kind==='text')part.texts.push(label(row,row[1],map(xy(row)),(degrees(row)+degrees(r))%180!==0))
  else if(['rectangle','circle','polyline','arc'].includes(kind)){
   const obj=shape(row,map)
   if(obj.center){
    for(const d of [-obj.radius,obj.radius])include(obj.center.map(v=>v+d))
   }else obj.points.forEach(include)
   part.shapes.push(obj)
  }
 }
 for(const p of props){
  const text=p[1]==='Reference'?(ref||'?'):p[2]
  if(!text)continue
  const item=label(p,text,xy(p),(degrees(p)+degrees(r))%180!==0)
  const orientation=(degrees(p)+degrees(r)+360)%360
  if((orientation>=180)!==(value(r,'mirror')===(item.vertical?'x':'y'))){
   item.align=({left:'right',right:'left'})[item.align]||item.align
  }
  if(!item.hidden)part.texts.push({...item,property:p[1]})
 }
 return part
}
// Union only coincident electrical contacts. A crossing alone is not a junction.
// Local labels, power symbols and global labels join distant portions of a net.
function connect(model){
 const parents=new Map()
 function find(k){
  if(!parents.has(k))parents.set(k,k)
  while(k!==parents.get(k)){parents.set(k,parents.get(parents.get(k)));k=parents.get(k)}
  return k
 }
 const join=(a,b)=>parents.set(find(b),find(a))
 const key=p=>p.map(round).join(',')
 const nodes=[...model.pins,...model.junctions,...model.labels.filter(l=>!l.bus)]
 const wires=model.wires
 for(const w of wires){
  const [a,b]=w.points
  w.at=a;join(key(a),key(b))
 }
 for(const item of nodes){
  const [x,y]=item.at
  const id=key(item.at)
  if(!parents.has(id)||item.kind==='junction'){
   for(const {points:[[a,b],[c,d]]} of wires){
    if(x<Math.min(a,c)||x>Math.max(a,c)||y<Math.min(b,d)||y>Math.max(b,d))continue
    if(Math.abs((x-a)*(d-b)-(y-b)*(c-a))<1e-7)join(id,key([a,b]))
   }
  }
  if(item.kind==='label'||item.kind==='global_label')item.nameKey=(item.kind==='label'?'/':'')+item.text
  if(item.type==='power_in'&&(item.hidden||item.part.power))item.nameKey=item.hidden?item.name:item.part.value
  if(item.nameKey)join(id,'name:'+item.nameKey)
 }
 const groups=new Map()
 for(const obj of [...nodes,...wires]){
  const root=find(key(obj.at))
  if(!groups.has(root))groups.set(root,{id:groups.size,names:new Set(),pins:[],wires:[],labels:[]})
  const g=groups.get(root)
  obj.group=g
  if(obj.nameKey)g.names.add(obj.nameKey)
  if(obj.part)g.pins.push(obj)
  else if(obj.kind==='wire')g.wires.push(obj)
  else if(obj.text)g.labels.push(obj)
 }
 for(const g of groups.values()){
  g.name=[...g.names].join(' · ')
  g.contacts=g.pins.filter(p=>!p.part.power&&p.ref)
 }
 model.groups=[...groups.values()]
}
export function schematic(text,project){
 if(!/^\s*\(kicad_sch\s/.test(text)||!project)throw Error('KiCad 회로도와 프로젝트 이름이 필요합니다.')
 const types=new Set('uuid paper title_block lib_symbols wire bus bus_entry junction no_connect label global_label symbol polyline rectangle text image sheet'.split(' '))
 const rows=[]
 visitForms(text,types,r=>rows.push(r))
 const root=value(rows,'uuid'),paper=one(rows,'paper')
 if(!root||one(rows,'sheet').length)throw Error('루트가 명시된 단일 시트만 지원합니다.')
 const lib=new Map(all(one(rows,'lib_symbols'),'symbol').map(r=>[r[1],r]))
 const parts=all(rows,'symbol').map(r=>instantiate(r,lib,project,root))
 const size=({A0:[1189,841],A1:[841,594],A2:[594,420],A3:[420,297],A4:[297,210]})[paper[1]]??[297,210]
 if(paper.includes('portrait'))size.reverse()
 const model={parts,pins:parts.flatMap(p=>p.pins),size,root,project,libraryCount:lib.size,
  wires:all(rows,'wire').map(r=>shape(r)),buses:rows.filter(r=>['bus','bus_entry'].includes(r[0])).map(r=>shape(r)),
  junctions:all(rows,'junction').map(r=>({at:xy(r),line:r.line,kind:'junction',radius:number(value(r,'diameter'))/2||.46})),
  noConnect:all(rows,'no_connect').map(r=>xy(r)),
  labels:rows.filter(r=>['label','global_label'].includes(r[0])).map(r=>({...label(r,r[1],xy(r),degrees(r)%180!==0),kind:r[0],bus:r[1].startsWith('{')})),
  notes:all(rows,'text').map(r=>label(r,r[1],xy(r),degrees(r)%180!==0)),
  images:all(rows,'image').map(r=>({at:xy(r),scale:number(value(r,'scale')||1),data:one(r,'data').slice(1).join('')})),
  shapes:rows.filter(r=>['rectangle','polyline'].includes(r[0])).map(r=>shape(r))}
 connect(model)
 return model
}
