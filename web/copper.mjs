// All lengths are mm, in KiCad's top-down coordinate system.
import {visitBoard} from './board.mjs'
const all=(r,k)=>r.filter(x=>Array.isArray(x)&&x[0]===k)
const one=(r,k)=>r.find(x=>Array.isArray(x)&&x[0]===k)??[]
const field=(r,k)=>one(r,k)[1]??''
const num=v=>{
 const n=Number(v)
 if(!Number.isFinite(n)||Math.abs(n)>1e6)throw Error('KiCad 좌표 범위 오류')
 return n
}
const xy=(r,k)=>{const [,x,y]=one(r,k);return [num(x),num(y)]}
const angle=r=>-num(one(r,'at')[3]??0)*Math.PI/180
function bounds(points){
 let left=Infinity,top=Infinity,right=-Infinity,bottom=-Infinity
 for(const [x,y] of points){
  left=Math.min(left,x);top=Math.min(top,y);right=Math.max(right,x);bottom=Math.max(bottom,y)
 }
 return {left,top,right,bottom}
}
export function curve([x,y],[u,v],[a,b]){
 const dx=u-x,dy=v-y,ex=a-x,ey=b-y
 const det=2*(dx*ey-dy*ex)
 if(Math.abs(det)<1e-12)return null
 const p=dx*dx+dy*dy,q=ex*ex+ey*ey
 const cx=x+(ey*p-dy*q)/det,cy=y+(dx*q-ex*p)/det
 return [cx,cy,Math.hypot(cx-x,cy-y),Math.atan2(y-cy,x-cx),Math.atan2(b-cy,a-cx),det<0]
}
export function copper(text){
 const layers=[],parts=[],pads=[],tracks=[],vias=[],zones=[],edges=[],nets=new Map()
 let thickness=null
 const types=new Set(['general','layers','net','footprint','module','segment','arc','via','zone','gr_rect','gr_line','gr_arc'])
 visitBoard(text,types,r=>{
  const kind=r[0],layer=field(r,'layer'),line=r.line
  const net=nets.get(field(r,'net'))||one(r,'net')[2]||field(r,'net')||''
  if(kind==='general')thickness=num(field(r,'thickness'))
  else if(kind==='layers'){
   for(const [,name] of r.slice(1))if(name?.endsWith('.Cu'))layers.push(name)
  }else if(kind==='net')nets.set(r[1],r[2])
  else if(kind==='via'){
   const [x,y]=xy(r,'at'),ends=one(r,'layers').slice(1)
   vias.push({kind,x,y,size:num(field(r,'size')),drill:num(field(r,'drill')),net,line,ends})
  }else if(kind==='footprint'||kind==='module'){
   const [x,y]=xy(r,'at'),rad=angle(r),cos=Math.cos(rad),sin=Math.sin(rad)
   const prop=k=>all(r,'property').find(a=>a[1]===k)?.[2]??all(r,'fp_text').find(a=>a[1]===k.toLowerCase())?.[2]??''
   const part={kind,path:field(r,'path'),ref:prop('Reference'),value:prop('Value'),pkg:r[1],layer,x,y,line,index:parts.length,pads:[]}
   const points=[]
   for(const p of all(r,'pad')){
    const sides=one(p,'layers').slice(1)
    if(!sides.some(s=>s.endsWith('.Cu')))continue
    // Pad centers are relative to the footprint, pad angles already absolute.
    const [dx,dy]=xy(p,'at'),[w,h]=xy(p,'size'),rot=angle(p)
    const px=x+dx*cos-dy*sin,py=y+dx*sin+dy*cos
    const drill=one(p,'drill').slice(1).filter(d=>typeof d==='string'&&d!=='oval').map(num)
    const rx=(Math.abs(w*Math.cos(rot))+Math.abs(h*Math.sin(rot)))/2
    const ry=(Math.abs(w*Math.sin(rot))+Math.abs(h*Math.cos(rot)))/2
    const pad={x:px,y:py,w,h,rot,sides,drill,shape:p[3],pin:p[1],ref:part.ref,part:part.index,
     net:one(p,'net')[2]??nets.get(field(p,'net'))??field(p,'net'),line:p.line,kind:'pad',
     radius:num(field(p,'roundrect_rratio'))*Math.min(w,h)}
    points.push([px-rx,py-ry],[px+rx,py+ry])
    pads.push(pad);part.pads.push(pad)
   }
   parts.push({...part,...bounds(points.length?points:[[x,y]])})
  }else if(kind==='zone'){
   for(const f of all(r,'filled_polygon')){
    const points=all(one(f,'pts'),'xy').map(([,x,y])=>[num(x),num(y)])
    if(points.length>2)zones.push({kind,net,line:f.line,layer:field(f,'layer')||layer,points,...bounds(points)})
   }
  }else if(layer==='Edge.Cuts'||kind==='arc'||kind==='segment'){
   const start=xy(r,'start'),end=xy(r,'end')
   const arc=kind.endsWith('arc')?curve(start,xy(r,'mid'),end):null
   const box=arc?bounds([[arc[0]-arc[2],arc[1]-arc[2]],[arc[0]+arc[2],arc[1]+arc[2]]]):bounds([start,end])
   const w=num(field(r,'width')||field(one(r,'stroke'),'width'))
   const path={kind,net,layer,line,start,end,arc,w,...box}
   if(layer==='Edge.Cuts')edges.push(path)
   else tracks.push(path)
  }
 })
 if(!layers.length||!parts.length||!edges.length)throw Error('구리층, 부품 또는 외곽 누락')
 const box=bounds(edges.flatMap(e=>[[e.left,e.top],[e.right,e.bottom]]))
 return {layers,parts,pads,vias,tracks,zones,edges,box,thickness}
}
