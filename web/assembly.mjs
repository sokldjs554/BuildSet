// KiCad export coordinates in mm. Three's XY plane has +Y towards the top edge.
import * as T from './three.mjs'
const V=T.Vector3
const through=(p,layer)=>p.sides.includes('*.Cu')||p.sides.includes(layer)

export function placement({rot,scale,at},cx,cy){
 return new T.Matrix4().makeRotationAxis(new V(...rot).normalize(),rot[3])
  .scale(new V(...scale)).setPosition(at[0]-cx,at[1]+cy,at[2])
}
function meshData({points,triangles}){
 const g=new T.BufferGeometry(),rgb=new T.Color()
 const coords=new Float32Array(triangles.length*3),colors=new Float32Array(coords.length)
 triangles.forEach((index,i)=>{
  const j=index*4
  for(let k=0;k<3;k++)coords[3*i+k]=points[j+k]/10000
  rgb.setHex(points[j+3]).toArray(colors,3*i)
 })
 g.setAttribute('position',new T.Float32BufferAttribute(coords,3))
 g.setAttribute('color',new T.Float32BufferAttribute(colors,3))
 g.computeVertexNormals()
 g.computeBoundingBox()
 return g
}
async function surfaceMap(board,layer,svg,holes,width,height){
 const silk=new Image()
 silk.src=svg
 await silk.decode()
 const canvas=document.createElement('canvas'),s=24
 canvas.width=width*s;canvas.height=height*s
 const c=canvas.getContext('2d')
 c.fillStyle='#a40f20';c.fillRect(0,0,canvas.width,canvas.height)
 c.setTransform(s,0,0,s,-board.box.left*s,-board.box.top*s)
 c.lineCap='round'
 c.fillStyle='#be1726'
 for(const o of board.zones)if(o.layer===layer)c.fill(o.path,'evenodd')
 c.strokeStyle='#d82d36'
 for(const o of board.tracks)if(o.layer===layer){
  c.lineWidth=o.w;c.stroke(o.path)
 }
 c.fillStyle='#97202a'
 for(const via of board.vias)c.fill(via.path)
 c.drawImage(silk,0,0,297.0022,210.0072)
 c.fillStyle='#e6b45d'
 for(const p of board.pads)if(through(p,layer))c.fill(p.path)
 c.globalCompositeOperation='destination-out'
 for(const {x,y,dx,dy,rot} of holes){
  c.save();c.translate(x,y);c.rotate(rot)
  c.beginPath();c.roundRect(-dx/2,-dy/2,dx,dy,Math.min(dx,dy)/2);c.fill()
  c.restore()
 }
 const map=new T.CanvasTexture(canvas)
 map.colorSpace=T.SRGBColorSpace;map.anisotropy=4
 return map
}

export async function mount3D(canvas,board,pack,images,onPick){
 const {left,right,top,bottom}=board.box
 const w=right-left,h=bottom-top,t=board.thickness,cx=(left+right)/2,cy=(top+bottom)/2
 if(!t||board.edges.length!==1||board.edges[0].kind!=='gr_rect')throw Error('Unsupported board outline')
 const holes=board.vias.map(({x,y,drill})=>({x,y,dx:drill,dy:drill,rot:0}))
 for(const {x,y,rot,drill:[dx,dy=dx]} of board.pads)if(dx)holes.push({x,y,dx,dy,rot})
 const maps=await Promise.all(['F','B'].map(s=>surfaceMap(board,s+'.Cu',images[s+'_Silkscreen'],holes,w,h)))
 const renderer=new T.WebGLRenderer({canvas,antialias:true,alpha:true})
 renderer.setPixelRatio(Math.min(devicePixelRatio,2))
 const scene=new T.Scene(),camera=new T.PerspectiveCamera(31,1,.05,1500)
 camera.up.set(0,0,1)
 const controls=new T.OrbitControls(camera,canvas)
 controls.minDistance=1.5;controls.maxDistance=750;controls.zoomToCursor=true
 const add=(g,m,x,y,z)=>{
  const o=new T.Mesh(g,m)
  o.position.set(x,y,z);scene.add(o)
  return o
 }
 const faces=maps.map((map,i)=>{
  const o=add(new T.PlaneGeometry(w,h),new T.MeshStandardMaterial({
   map,roughness:.52,metalness:.08,alphaTest:.4,side:i?T.BackSide:0
  }),0,0,i?-t/2:t/2)
  o.receiveShadow=true
  return o
 })
 const edge=new T.MeshStandardMaterial({color:0xc29b68})
 for(const side of [-1,1]){
  add(new T.BoxGeometry(.05,h,t),edge,side*w/2,0,0)
  add(new T.BoxGeometry(w,.05,t),edge,0,side*h/2,0)
 }
 const walls=new T.InstancedMesh(new T.CylinderGeometry(1,1,t,16,1,true).rotateX(Math.PI/2),
  new T.MeshStandardMaterial({color:0x99613d,side:T.BackSide}),holes.length)
 holes.forEach(({x,y,rot,dx,dy},i)=>walls.setMatrixAt(i,new T.Matrix4().makeRotationZ(-rot)
  .scale(new V(dx/2,dy/2,1)).setPosition(x-cx,cy-y,0)))
 scene.add(walls)
 const room=new T.RoomEnvironment(),pmrem=new T.PMREMGenerator(renderer)
 scene.environment=pmrem.fromScene(room,.04).texture
 scene.environmentIntensity=.29
 room.dispose();pmrem.dispose()
 const regular=new T.MeshStandardMaterial({vertexColors:true,roughness:.42,metalness:.35,side:T.DoubleSide})
 const active=regular.clone()
 active.emissive.setHex(0x086fbe)
 const geometry=pack.geometry.map(meshData),models=new Map()
 for(const entry of pack.placed){
  const o=new T.Mesh(geometry[entry.id],regular)
  o.applyMatrix4(placement(entry,cx,cy))
  o.userData={...entry,side:board.parts.find(p=>p.ref===entry.ref).layer==='B.Cu'?-1:1}
  o.castShadow=true;o.receiveShadow=true
  scene.add(o);models.set(entry.ref,o)
 }
 const light=new T.DirectionalLight(0xfff6eb,1.72)
 light.position.set(-40,52,130)
 light.castShadow=true
 light.shadow.mapSize.set(2048,2048)
 Object.assign(light.shadow.camera,{left:-78,right:78,bottom:-78,top:78,near:40,far:235})
 light.shadow.normalBias=.035;light.shadow.bias=-.00012
 const fill=new T.DirectionalLight(0xe2eeff,1.55)
 fill.position.set(45,-60,-80)
 scene.add(light,fill,new T.HemisphereLight(0xffffff,0xe2eaff,1.03))
 renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFSoftShadowMap
 renderer.shadowMap.autoUpdate=false;renderer.shadowMap.needsUpdate=true
 // Studio backdrop follows the camera side. Soft contact shadow based on the outline.
 const shade=document.createElement('canvas')
 shade.width=(w+50)*4;shade.height=(h+50)*4
 const ctx=shade.getContext('2d')
 ctx.filter='blur(27px)';ctx.fillRect(100,100,w*4,h*4)
 const floor=add(new T.PlaneGeometry(w+50,h+50),new T.MeshBasicMaterial({
  map:new T.CanvasTexture(shade),transparent:true,opacity:.31,color:0x15202f,depthWrite:false
 }),2,-2,-5)
 const marker=new T.Box3Helper(new T.Box3(),0x00deff)
 marker.material.depthTest=false;marker.renderOrder=9;marker.visible=false
 scene.add(marker)
 let queued=false,mode='iso',selection=null,signature=''
 function paint(){
  if(queued)return
  queued=true
  requestAnimationFrame(()=>{
   queued=false
   if(!canvas.clientWidth)return
   floor.visible=camera.position.z>0&&mode!=='part'
   renderer.render(scene,camera)
  })
 }
 function bounds(part){
  const o=models.get(part.ref)
  if(o?.visible)return new T.Box3().setFromObject(o)
  const z=part.layer==='B.Cu'?-t/2:t/2
  return new T.Box3(new V(part.left-cx,cy-part.bottom,z-.05),new V(part.right-cx,cy-part.top,z+.05))
 }
 function fit(preset){
  mode=preset
  const part=preset==='part'&&selection
  const box=part?bounds(part):new T.Box3(new V(-w/2,-h/2,-3),new V(w/2,h/2,9))
  const target=box.getCenter(new V()),size=box.getSize(new V())
  if(part)size.addScalar(6)
  const side=part&&part.layer==='B.Cu'?-1:1
  const direction=(part?new V(.44,-.32,side*2):preset==='iso'?new V(-.49,-1,.97):
   new V(0,-.0001,preset==='back'?-1:1)).normalize()
  controls.target.copy(target)
  camera.position.copy(target).addScaledVector(direction,100)
  camera.lookAt(target)
  const inverse=camera.quaternion.clone().invert()
  let distance=0,leftBound=Infinity,rightBound=-Infinity,high=-Infinity,low=Infinity
  for(const x of [-.5,.5])for(const y of [-.5,.5])for(const z of [-.5,.5]){
   const q=new V(x,y,z).multiply(size).applyQuaternion(inverse)
   const f=1.065/Math.tan(camera.fov*Math.PI/360)
   high=Math.max(high,q.y*f+q.z);low=Math.min(low,q.y*f-q.z)
   rightBound=Math.max(rightBound,q.x*f/camera.aspect+q.z)
   leftBound=Math.min(leftBound,q.x*f/camera.aspect-q.z)
  }
  distance=Math.max(high-low,rightBound-leftBound)/2
  const k=Math.tan(camera.fov*Math.PI/360)/1.065
  target.add(new V((leftBound+rightBound)*k*camera.aspect/2,(high+low)*k/2,0).applyQuaternion(camera.quaternion))
  controls.target.copy(target)
  camera.position.copy(target).addScaledVector(direction,distance)
  controls.update();paint()
 }
 function resize(){
  const {clientWidth:x,clientHeight:y}=canvas
  if(!x||!y)return
  renderer.setSize(x,y,false);camera.aspect=x/y;camera.updateProjectionMatrix()
  if(mode)fit(mode)
  else paint()
 }
 function update(part,show,lift,off){
  selection=part
  const key=[show,lift,...off].join('/')
  for(const [ref,o] of models){
   o.material=part?.ref===ref?active:regular
   o.visible=show&&!off.includes(ref)
   o.position.z=o.userData.at[2]+o.userData.side*lift
  }
  if(key!==signature){
   renderer.shadowMap.needsUpdate=true;signature=key
  }
  marker.visible=!!part
  if(part)marker.box.copy(bounds(part)).expandByScalar(.12)
  if(mode==='part')fit(part?'part':'iso')
  paint()
 }
 const ray=new T.Raycaster(),hit=document.createElement('canvas').getContext('2d')
 let down
 canvas.addEventListener('pointerdown',e=>{down=e.isPrimary&&e.button===0?e:null})
 canvas.addEventListener('pointerup',e=>{
  if(!down||e.pointerId!==down.pointerId||Math.hypot(e.clientX-down.clientX,e.clientY-down.clientY)>4)return
  const rect=canvas.getBoundingClientRect()
  ray.setFromCamera(new T.Vector2((e.clientX-rect.x)/rect.width*2-1,1-(e.clientY-rect.y)/rect.height*2),camera)
  const pick=ray.intersectObjects([...faces,...Array.from(models.values()).filter(o=>o.visible)],false)[0]
  if(!pick)return
  const {object,point}=pick
  const layer=object===faces[1]?'B.Cu':'F.Cu'
  const ref=object.userData.ref||board.pads.find(p=>through(p,layer)&&hit.isPointInPath(p.path,point.x+cx,cy-point.y))?.ref
  if(ref)onPick(ref,e.detail>1)
 })
 controls.addEventListener('start',()=>{mode=null})
 controls.addEventListener('change',paint)
 new ResizeObserver(resize).observe(canvas)
 resize()
 return {fit,update,models}
}
