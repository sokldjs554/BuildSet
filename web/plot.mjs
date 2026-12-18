// PCB paths are cached in board units. Hit tests use the same paths as painting.
const colors={
 'F.Cu':['#df5c57','#633036'],'B.Cu':['#639ef8','#253c68'],
 'In1.Cu':['#ae7ede','#402c54'],'In2.Cu':['#58cab2','#1d4a48']
}
function pathFor(o){
 const p=new Path2D()
 if(o.points){
  for(const [x,y] of o.points)p.lineTo(x,y)
  p.closePath()
 }else if(o.kind==='gr_rect')p.rect(o.left,o.top,o.right-o.left,o.bottom-o.top)
 else if(o.arc)p.arc(...o.arc)
 else if(o.start){p.moveTo(...o.start);p.lineTo(...o.end)}
 else if(o.kind==='via')p.arc(o.x,o.y,o.size/2,0,Math.PI*2)
 else{
  const {w,h,rot,x,y}=o
  const shape=new Path2D()
  shape.roundRect(-w/2,-h/2,w,h,['circle','oval'].includes(o.shape)?Math.min(w,h)/2:o.radius)
  p.addPath(shape,new DOMMatrix().translate(x,y).rotate(rot*180/Math.PI))
 }
 return p
}
function stamp(ctx,text,x,y,s,size,color,outline=true){
 ctx.font='600 '+size/s+'px ui-monospace,monospace'
 if(outline){
  ctx.lineWidth=3/s;ctx.strokeStyle='#111722'
  ctx.strokeText(text,x,y)
 }
 ctx.fillStyle=color;ctx.fillText(text,x,y)
}
export function createPlot(canvas,board){
 const ctx=canvas.getContext('2d',{alpha:false}),hit=document.createElement('canvas').getContext('2d')
 const {tracks,vias,zones,pads,parts,edges,layers,box}=board
 for(const list of [tracks,vias,zones,pads,edges])for(const item of list)item.path=pathFor(item)
 const byLayer=new Map(layers.map((name,i)=>[name,{
  tracks:tracks.filter(o=>o.layer===name),zones:zones.filter(o=>o.layer===name),
  parts:parts.filter(o=>o.layer===name),
  pads:pads.filter(o=>o.sides.includes(name)||o.sides.includes('*.Cu')),
  vias:vias.filter(o=>layers.indexOf(o.ends[0])<=i&&i<=layers.indexOf(o.ends.at(-1)))
 }]))
 let scene
 function paint(camera,layer,net,ref,options){
  const {scale:s,x,y}=camera,ratio=Math.min(3,window.devicePixelRatio||1)
  const a=canvas.clientWidth,b=canvas.clientHeight
  if(!a||!b||!s)return
  const width=Math.round(a*ratio),height=Math.round(b*ratio)
  if(canvas.width!==width||canvas.height!==height){canvas.width=width;canvas.height=height}
  const l=x-a/(2*s),t=y-b/(2*s),r=x+a/(2*s),bot=y+b/(2*s)
  const inside=o=>o.right>=l-1&&o.left<=r+1&&o.bottom>=t-1&&o.top<=bot+1
  const point=o=>o.x>=l-4&&o.x<=r+4&&o.y>=t-4&&o.y<=bot+4
  const raw=byLayer.get(layer)
  scene={s,l,t,tracks:raw.tracks.filter(inside),pads:raw.pads.filter(point),
   vias:raw.vias.filter(point),parts:raw.parts.filter(inside),zones:options.fill?raw.zones.filter(inside):[]}
  ctx.setTransform(1,0,0,1,0,0)
  ctx.fillStyle='#0c111b';ctx.fillRect(0,0,width,height)
  ctx.setTransform(ratio*s,0,0,ratio*s,-l*ratio*s,-t*ratio*s)
  ctx.lineCap='round';ctx.lineJoin='round';ctx.textAlign='center';ctx.textBaseline='middle'
  const [trace,fill]=colors[layer]??colors['F.Cu']
  const active=o=>net&&o.net===net
  const gold='#ffda50'
  ctx.fillStyle='#191f2c';ctx.fillRect(box.left,box.top,box.right-box.left,box.bottom-box.top)
  function wires(list){
   for(const o of list){
    ctx.strokeStyle=active(o)?gold:trace
    ctx.lineWidth=o.w
    ctx.stroke(o.path)
   }
  }
  for(const o of scene.zones){
   ctx.fillStyle=active(o)?'#b28634':fill
   ctx.fill(o.path,'evenodd')
  }
  if(options.grid){
   const step=s<6?5:s<28?1:s<80?.5:.1
   ctx.fillStyle='#cedcf13d'
   for(let u=Math.ceil(l/step)*step;u<r;u+=step)
    for(let v=Math.ceil(t/step)*step;v<bot;v+=step)ctx.fillRect(u,v,1.2/s,1.2/s)
  }
  wires(scene.tracks)
  if(net)wires(scene.tracks.filter(active))
  for(const o of scene.vias){
   ctx.fillStyle=active(o)?gold:'#5bbda5';ctx.fill(o.path)
  }
  for(const o of scene.pads){
   ctx.fillStyle=active(o)?gold:o.drill.length?'#d6af74':'#dfa978'
   ctx.fill(o.path)
   if(s>10){ctx.strokeStyle=active(o)?'#fff9af':'#ffdfa9';ctx.lineWidth=.65/s;ctx.stroke(o.path)}
  }
  ctx.fillStyle='#080d16'
  for(const v of scene.vias){
   ctx.beginPath();ctx.arc(v.x,v.y,v.drill/2,0,Math.PI*2);ctx.fill()
  }
  for(const o of scene.pads){
   if(o.drill.length){
    const [w,h=w]=o.drill
    ctx.save();ctx.translate(o.x,o.y);ctx.rotate(o.rot)
    ctx.fillStyle='#080d16';ctx.beginPath();ctx.roundRect(-w/2,-h/2,w,h,Math.min(w,h)/2);ctx.fill();ctx.restore()
   }
   const size=Math.min(11,Math.floor(Math.min(o.w*1.35/Math.max(o.pin.length,1),o.h*.8)*s))
   if(options.pins&&size>=8&&o.pin){
    const label=o.pin+'  '+o.net
    if(o.net&&!o.drill.length&&Math.max(o.w,o.h)*s>label.length*size*.7+6){
     ctx.save();ctx.translate(o.x,o.y)
     ctx.rotate(o.rot+(o.w<o.h?Math.PI/2:0))
     if(ctx.getTransform().a<-.001)ctx.rotate(Math.PI)
     stamp(ctx,label,0,0,s,size,'#251914',false);ctx.restore()
    }else stamp(ctx,o.pin,o.x,o.y,s,size,o.drill.length?'white':'#251914',false)
   }
  }
  ctx.strokeStyle='#eac769'
  for(const o of edges){ctx.lineWidth=Math.max(o.w,1/s);ctx.stroke(o.path)}
  // Place labels only when they fit. Leave the actual silk at its original angle.
  const occupied=[]
  for(const o of [...scene.parts].sort((a,b)=>Number(b.ref===ref)-Number(a.ref===ref))){
   const chosen=o.ref===ref,off=options.off.includes(o.ref)
   if(!o.ref)continue
   const left=o.left-.14,top=o.top-.14,w=o.right-o.left+.28,h=o.bottom-o.top+.28
   if(chosen||off){
    ctx.strokeStyle=off?'#ff9988':gold;ctx.lineWidth=1.6/s
    ctx.strokeRect(left,top,w,h)
    if(off){ctx.beginPath();ctx.moveTo(left,top);ctx.lineTo(left+w,top+h);ctx.moveTo(left+w,top);ctx.lineTo(left,top+h);ctx.stroke()}
   }
   if(!chosen&&(!options.refs||s<5||Math.max(w,h)*s<24||!o.pads.length))continue
   const size=chosen?12:Math.min(13,Math.round(9+s*.09))
   const tx=left+w/2,dy=chosen?14:10
   const ty=chosen||h*s<44||w*s<size*o.ref.length*.7+7||o.pads.length===2?top-dy/s:top+h/2
   const box=[tx*s,ty*s,o.ref.length*size*.34+4]
   if(occupied.some(([x,y,d])=>Math.abs(x-box[0])<d+box[2]&&Math.abs(y-box[1])<15))continue
   occupied.push(box)
   stamp(ctx,o.ref,tx,ty,s,size,chosen?gold:'#cad8e9')
  }
 }
 function locate(px,py){
  if(!scene)return
  const {s,l,t}=scene,x=l+px/s,y=t+py/s
  const solid=o=>hit.isPointInPath(o.path,x,y)
  hit.lineCap='round'
  const wire=o=>{hit.lineWidth=o.w+3/s;return hit.isPointInStroke(o.path,x,y)}
  return scene.pads.find(solid)||scene.vias.find(solid)||scene.tracks.find(wire)||
   scene.parts.find(o=>x>=o.left&&x<=o.right&&y>=o.top&&y<=o.bottom)||
   scene.zones.find(o=>hit.isPointInPath(o.path,x,y,'evenodd'))
 }
 return {paint,locate}
}
