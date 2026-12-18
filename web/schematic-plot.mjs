// Drawing and hit testing share the transformed pin endpoints in millimetres.
const blue='#075fd9',ink='#78252b',wire='#197243',teal='#006d76',bus='#425991'
const dist=([x,y],[a,b],[c,d])=>{
 const u=c-a,v=d-b
 const f=Math.max(0,Math.min(1,((x-a)*u+(y-b)*v)/(u*u+v*v||1)))
 return Math.hypot(x-a-u*f,y-b-v*f)
}
export async function sheetPlot(canvas,m){
 const c=canvas.getContext('2d',{alpha:false})
 let view,hits=[]
 await Promise.all(m.images.map(async item=>{
  const img=new Image()
  img.src='data:image/png;base64,'+item.data
  await img.decode()
  // Eeschema stores bitmap scale relative to its 300 ppi image unit.
  item.img=img;item.mm=item.scale*25.4/300
 }))
 function paint(camera,selected,group,options){
  const a=canvas.clientWidth,b=canvas.clientHeight,s=camera.scale
  if(!a||!b||!s)return
  const ratio=Math.min(2.5,Math.max(1.4,devicePixelRatio||1))
  const width=Math.round(a*ratio),height=Math.round(b*ratio)
  if(canvas.width!==width||canvas.height!==height){canvas.width=width;canvas.height=height}
  const l=camera.x-a/(2*s),t=camera.y-b/(2*s),r=l+a/s,bot=t+b/s
  view={s,l,t};hits=[]
  const visible=([x,y],margin=3)=>x>=l-margin&&x<=r+margin&&y>=t-margin&&y<=bot+margin
  c.setTransform(1,0,0,1,0,0);c.fillStyle='#d6dfe9';c.fillRect(0,0,width,height)
  c.setTransform(s*ratio,0,0,s*ratio,-l*s*ratio,-t*s*ratio)
  c.fillStyle='#fffefa';c.fillRect(0,0,...m.size)
  c.lineCap='round';c.lineJoin='round'
  if(options.grid&&s>3){
   const step=s<12?2.54:1.27
   c.fillStyle='#c1cbda'
   for(let x=Math.ceil(l/step)*step;x<r;x+=step)for(let y=Math.ceil(t/step)*step;y<bot;y+=step)c.fillRect(x,y,1/s,1/s)
  }
  const stroke=(color,w)=>{c.strokeStyle=color;c.lineWidth=Math.max(.66/s,w);c.stroke()}
  const line=(p,q,color,w=.16)=>{c.beginPath();c.moveTo(...p);c.lineTo(...q);stroke(color,w)}
  const disk=(p,d,color)=>{c.beginPath();c.arc(...p,d,0,Math.PI*2);c.fillStyle=color;c.fill()}
  function shape(o,color,w=o.w){
   c.beginPath()
   if(o.center)c.arc(...o.center,o.radius,0,Math.PI*2)
   else if(o.arc)c.arc(...o.arc)
   else if(o.kind==='rectangle'){
    const [[x,y],[u,v]]=o.points;c.rect(x,y,u-x,v-y)
   }else for(const p of o.points)c.lineTo(...p)
   if(o.fill==='background'||o.fill==='outline'){c.fillStyle=o.fill==='outline'?color:'#fff4cb';c.fill()}
   if(o.style==='dash')c.setLineDash([1,.6])
   stroke(color,w)
   if(o.style==='dash')c.setLineDash([])
  }
  function text(o,color,owner=null){
   if(o.hidden||!o.text||o.size*s<1.65||!visible(o.at,75))return
   const [x,y]=o.at,h=o.size,lines=o.text.split('\n'),spacing=h*1.56
   const offset=o.base==='bottom'?-lines.length*spacing+.44*h:o.base==='top'?h:-(lines.length-1)*spacing/2
   c.save();c.translate(x,y)
   if(o.vertical)c.rotate(-Math.PI/2)
   c.fillStyle=color;c.textAlign=o.align;c.textBaseline='middle'
   c.scale(.001,.001)
   c.font=(o.bold?'bold ':'')+(h*1230)+'px Arial, sans-serif'
   for(const [i,str] of lines.entries()){
    const length=c.measureText(str).width/1000,dy=offset+i*spacing
    c.fillText(str,0,dy*1000)
    if(owner){
     const dx=o.align==='center'?-length/2:o.align==='right'?-length:0
     hits.push({x,y,dx,dy,length,h,vertical:o.vertical,owner})
    }
   }
   c.restore()
  }
  function pin(p){
   if(p.hidden)return
   const [x,y]=p.at,[u,v]=p.tip,dx=Math.sign(u-x),dy=Math.sign(v-y)
   const active=group&&p.group===group,color=active?blue:ink
   line(p.at,p.tip,color,active?.34:.16)
   if(p.style==='inverted'){disk([u-.38*dx,v-.38*dy],.38,color);disk([u-.38*dx,v-.38*dy],.24,'white')}
   if(p.style==='clock'){
    for(const j of [-1,1])line([u+j*dy*.6,v+j*dx*.6],[u+dx*.7,v+dy*.7],color)
   }
   if(active){disk(p.at,Math.max(.35,2.3/s),blue);disk(p.at,Math.max(.16,1/s),'white')}
   if(!options.pinText||s<1.5)return
   const vertical=!!dy
   if(p.showNumber&&p.pin)text({text:p.pin,size:p.numSize,at:[(x+u)/2-(vertical?.8:0),(y+v)/2-(vertical?0:.8)],vertical,align:'center'},color)
   if(p.showName&&p.name){
    const at=p.offset?[u+dx*p.offset,v+dy*p.offset]:[(x+u)/2,(y+v)/2-.78]
    text({text:p.name,size:p.nameSize,at,vertical,align:p.offset?(dx-dy>0?'left':'right'):'center'},active?blue:teal)
   }
  }
  if(options.notes){
   for(const im of m.images){
    const w=im.img.width*im.mm,h=im.img.height*im.mm
    c.drawImage(im.img,im.at[0]-w/2,im.at[1]-h/2,w,h)
   }
   for(const o of m.shapes)shape(o,'#495d85')
   for(const n of m.notes)text(n,'#334974')
  }
  for(const o of m.buses)shape(o,bus,o.kind==='bus'?.42:.2)
  for(const o of m.wires)shape(o,wire)
  if(group)for(const o of group.wires)shape(o,blue,Math.max(.38,2.4/s))
  for(const j of m.junctions)disk(j.at,j.radius,group===j.group?blue:wire)
  for(const [x,y] of m.noConnect)for(const d of [-.57,.57])line([x-.57,y-d],[x+.57,y+d],bus)
  for(const part of m.parts){
   const [x,y,u,v]=part.bounds
   if(u<l-22||x>r+22||v<t-22||y>bot+22)continue
   const chosen=part===selected
   for(const o of part.shapes)shape(o,chosen?blue:ink)
   for(const p of part.pins)pin(p)
   for(const o of part.texts)text(o,chosen?blue:teal,part)
   if(chosen){
    const pad=Math.max(.45,2/s)
    c.fillStyle='#1971ff12';c.fillRect(x-pad,y-pad,u-x+2*pad,v-y+2*pad)
    c.lineWidth=1.4/s;c.strokeStyle=blue;c.strokeRect(x-pad,y-pad,u-x+2*pad,v-y+2*pad)
   }
   if(options.off.includes(part.ref)){
    line([x,y],[u,v],'#ce3d28',.36);line([u,y],[x,v],'#ce3d28',.36)
   }
  }
  for(const o of m.labels){
   const active=group&&group===o.group
   if(o.kind==='global_label'){
    const [x,y]=o.at,d=o.align==='right'?-1:1,w=(o.text.length*.88+1.5)*o.size
    const pts=[[x,y],[x+d*1.2,y-1.3],[x+d*w,y-1.3],[x+d*w,y+1.3],[x+d*1.2,y+1.3],[x,y]]
    shape({points:pts,w:.16},active?blue:ink)
    text({...o,at:[x+d*1.6,y]},active?blue:ink,o)
   }else text(o,active?blue:o.bus?bus:'#192b46',o)
  }
 }
 function locate(px,py){
  if(!view)return
  const {l,t,s}=view,x=l+px/s,y=t+py/s,at=[x,y]
  let best=null,threshold=Math.min(1.05,Math.max(.2,5/s))
  for(const p of m.pins){
   const d=dist(at,p.at,p.tip)
   if(d<threshold){threshold=d;best=p}
  }
  if(best)return best
  for(const h of hits){
   const u=h.vertical?h.y-y:x-h.x,v=h.vertical?x-h.x:y-h.y
   if(u>=h.dx&&u<=h.dx+h.length&&Math.abs(v-h.dy)<h.h*.65)return h.owner
  }
  for(const w of m.wires){
   const d=dist(at,...w.points)
   if(d<threshold){threshold=d;best=w}
  }
  if(best)return best
  return m.parts.find(({bounds:[a,b,c,d]})=>x>=a-.24&&x<=c+.24&&y>=b-.24&&y<=d+.24)
 }
 return {paint,locate}
}
