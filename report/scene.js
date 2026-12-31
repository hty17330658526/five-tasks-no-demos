/* Geometry comes from the scoring model. Arm sleeves and cube stickers are decorative. */
const mul = (a,k)=>a.map(x=>x*k)
const add = (a,b)=>a.map((x,i)=>x+b[i])
const sub = (a,b)=>a.map((x,i)=>x-b[i])
const norm = v=>mul(v,1/(Math.hypot(...v)||1))
const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2]
const cross=([a,b,c],[p,q,r])=>[b*r-c*q,c*p-a*r,a*q-b*p]
const I=[1,0,0,0], O=[0,0,0]
function rotate(q,v){
 const t=q.slice(1),s=mul(cross(t,v),2)
 return add(v,add(mul(s,q[0]),cross(t,s)))
}
const shade=h=>[1,3,5].map(i=>parseInt(h.slice(i,i+2),16)/255)
const lightBlue='#397f9e', sea='#0a9584', ink='#293e54', white='#f5f9fd'
const letters=['#196dcb','#159c80','#dc6142','#eea124']
const TAU=2*Math.PI

function meshes(scene){
 const parts=Array.from({length:scene.nbody},()=>[])
 // Bake the primitive transforms in the corresponding rigid body's coordinates.
 function piece(id,type,pos,q,size,color){
  const out=parts[id],c=shade(color)
  function vertex(p,n){return [...add(rotate(q,p),pos),...rotate(q,n),...c]}
  function quad(a,b,c,d){out.push(...a,...b,...c,...a,...c,...d)}
  if(type===6){
   for(let i=0;i<3;i++)for(let sign of [-1,1]){
    let n=[0,0,0]; n[i]=sign
    const face=(x,y)=>{
     const v=mul(n,size[i]); v[(i+1)%3]=x*size[(i+1)%3];v[(i+2)%3]=y*size[(i+2)%3]
     return vertex(v,n)
    }
    quad(face(-1,-1),face(1,-1),face(1,1),face(-1,1))
   }
  } else {
   const [r,h,z]=size, steps=24
   if(type===5){
    for(let i=0;i<steps;i++){
     let a=TAU*i/steps,b=TAU*(i+1)/steps
     function cylinder(t,s,cap){
      const x=Math.cos(t),y=Math.sin(t)
      return vertex([r*x,r*y,s*h],cap?[0,0,s]:[x,y,0])
     }
     quad(cylinder(a,1),cylinder(a,-1),cylinder(b,-1),cylinder(b,1))
     for(let s of [-1,1])out.push(...vertex([0,0,s*h],[0,0,s]),...cylinder(a,s,true),...cylinder(b,s,true))
    }
   } else {
    const rings=[]
    for(let j=-6;j<=6;j++){
     let v=j*TAU/24
     const ring=offset=>Array.from({length:steps+1},(_,i)=>{
      let u=i*TAU/steps
      const f=[Math.cos(v)*Math.cos(u),Math.cos(v)*Math.sin(u),Math.sin(v)]
      if(type===4)return vertex(f.map((a,k)=>a*size[k]),norm(f.map((a,k)=>a/size[k])))
      return vertex(add(mul(f,r),[0,0,offset]),f)
     })
     if(type===3&&j===0)rings.push(ring(-h))
     rings.push(ring(j>=0?h:-h))
    }
    for(let k=1;k<rings.length;k++)for(let i=0;i<steps;i++){
     const a=rings[k-1],b=rings[k]
     quad(a[i],a[i+1],b[i+1],b[i])
    }
   }
  }
 }
 const box=(id,p,size,c,q=I)=>piece(id,6,p,q,size,c)
 const cyl=(id,p,r,h,c,q=I)=>piece(id,5,p,q,[r,h,0],c)
 const mark=(id,p,r,c)=>piece(id,4,p,I,[r,r,r],c)
 for(const [name,id,type,size,p,q] of scene.geoms){
  if(name==='table')continue
  if(/^[LR]link/.test(name)){
   const accent=name[0]==='L'?lightBlue:sea
   const k=Number(name.at(-1)),r=size[0],h=size[1]
   const where=z=>add(p,rotate(q,[0,0,z]))
   if(k===0){
    cyl(id,p,.050,h,ink,q);cyl(id,where(h*.65),.0505,.006,accent,q)
    cyl(id,where(h),.043,.009,white,q)
   } else {
    piece(id,type,p,q,[k===6?.029:r,h,0],k===6?ink:'#dbe5ec')
    if(k===2||k===3){
     cyl(id,p,r+.0003,h*.55,'#f5f8fc',q)
     cyl(id,where(h*.49),r+.0009,h*.04,accent,q)
     mark(id,where(h),.034,ink)
    }
    if(k===6){
     cyl(id,where(.023),.030,.005,accent,q)
     box(id,[0,0,.065],[.018,.052,.012],ink)
     box(id,[0,0,.066],[.019,.029,.008],accent)
    }
   }
   continue
  }
  if(/^[LR][78]$/.test(name)){
   piece(id,type,p,q,size,'#334b60')
   box(id,add(p,rotate(q,[0,0,-size[2]*.70])),[size[0]+.0002,size[1]*.74,size[2]*.4],name[0]==='L'?lightBlue:sea,q)
   continue
  }
  if(name==='core'||name==='slab'){
   // Both pieces follow the MuJoCo hinge; no independent sticker animation.
   box(id,p,size,'#172836',q)
   for(const x of name==='core'?[-.02,0]:[.0202]){
    for(let y of [-.02,0,.02])for(let z of [-.02,0,.02]){
     const X=name==='core'?x:0
     if(y)box(id,[X,Math.sign(y)*.0302,z],[.0089,.00045,.0089],y<0?'#09ac80':'#1871ca')
     if(z)box(id,[X,y,Math.sign(z)*.0302],[.0089,.0089,.00045],z<0?'#eab841':'#fdfdf3')
     if(x)box(id,[X+Math.sign(x)*.0101,y,z],[.0004,.0089,.0089],x<0?'#ff8226':'#ed4246')
    }
   }
   continue
  }
  let color='#c9d5df'
  if(name.startsWith('letter'))color=letters[Number(name[6])]
  else if(name.startsWith('foot'))color='#50687f'
  else if(/^cap|^grip|^clip/.test(name))color=name.endsWith('0')?'#2263b4':'#df5536'
  else if(name.startsWith('pen'))color='#e8edf2'
  else if(/^rim|floor/.test(name))color='#1d9a88'
  else if(name==='stand')color='#98aabb'
  else if(/^stem|earpiece|band/.test(name))color='#f2a924'
  else if(name==='contact')color='#8b4e26'
  else if(/^well|liner/.test(name))color='#48637f'
  else if(/^socket|side|end|lid|rest/.test(name))color='#3989ba'
  piece(id,type,p,q,size,color)
 }
 if(scene.record.task.startsWith('jepa')){
  for(let [x,y] of scene.goals){
   for(let sign of [-1,1]){
    box(0,[x+sign*.035,y,.00010],[.00065,.045,.00006],'#99b1bc')
    box(0,[x,y+sign*.045,.00010],[.035,.00065,.00006],'#99b1bc')
   }
  }
 }
 return parts.map(raw=>new Float32Array(raw))
}

function decode(clip){
 const stream=atob(clip.raw)
 const data=new Int16Array(Uint8Array.from(stream,c=>c.charCodeAt(0)).buffer)
 if(data.length!==clip.frames*clip.nbody*7)throw Error('轨迹长度校验失败')
 return time=>{
  let t=Math.min(clip.frames-1,Math.max(0,time/clip.step_ms)),k=Math.floor(t),a=t-k
  return Array.from({length:clip.nbody},(_,j)=>{
   const b=7*(k*clip.nbody+j),c=k===clip.frames-1?b:b+7*clip.nbody
   const xyz=[0,1,2].map(i=>((1-a)*data[b+i]+a*data[c+i])/10000)
   const s=[3,4,5,6].reduce((v,i)=>v+data[b+i]*data[c+i],0)<0?-1:1
   return [xyz,norm([3,4,5,6].map(i=>(1-a)*data[b+i]+s*a*data[c+i]))]
  })
 }
}

function renderer(canvas){
 const gl=canvas.getContext('webgl',{alpha:false,antialias:true,preserveDrawingBuffer:true,stencil:true})
 if(!gl)return null
 const vert=`
 attribute vec3 pos,nrm,rgb;
 uniform vec4 quat;
 uniform vec3 trans,target,axisX,axisY,axisZ;
 uniform vec2 scale;
 uniform mediump int mode;
 varying vec3 color,normal,world;
 vec3 rot(vec3 p){return p+2.*cross(quat.yzw,quat.x*p+cross(quat.yzw,p));}
 void main(){
  vec3 pt=rot(pos)+trans;
  normal=rot(nrm);
  color=rgb;
  world=pt;
  if(mode==1){pt.xy+=vec2(.22,.125)*pt.z;pt.z=.00004;}
  vec3 d=pt-target;
  gl_Position=vec4(dot(axisX,d)*scale.x,dot(axisY,d)*scale.y,-.5*dot(axisZ,d),1.);
 }`
 const frag=`
 precision highp float;
 varying vec3 color,normal,world;
 uniform vec3 axisZ;
 uniform vec2 scale;
 uniform mediump int mode;
 void main(){
  if(mode==0){
   vec2 cell=abs(fract(world.xy*20.+.5)-.5);
   float edge=1.-smoothstep(.003,.012+0.018/scale.x,min(cell.x,cell.y));
   float dotp=1.-smoothstep(.012,.032,length(cell));
   vec3 bg=mix(vec3(.932,.953,.968),vec3(.84,.878,.905),min(.7,length(world.xy)*.55));
   gl_FragColor=vec4(bg-.039*edge-.063*dotp,1.);return;
  }
  if(mode==1){gl_FragColor=vec4(.04,.13,.21,.125);return;}
  vec3 n=normalize(normal);
  vec3 sun=normalize(vec3(-.52,-.43,1.));
  float direct=max(0.,dot(n,sun));
  float hemi=.69+.12*n.z+.24*direct+.08*max(0.,dot(n,vec3(.9,.1,.4)));
  float gloss=pow(max(0.,dot(normalize(axisZ+sun),n)),34.);
  vec3 base=color*hemi+vec3(.1*gloss);
  base+=.045*pow(1.-max(dot(axisZ,n),0.),3.);
  gl_FragColor=vec4(base,1.);
 }`
 const shader=(type,src)=>{
  let h=gl.createShader(type);gl.shaderSource(h,src);gl.compileShader(h)
  if(!gl.getShaderParameter(h,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(h))
  return h
 }
 let program=gl.createProgram()
 gl.attachShader(program,shader(gl.VERTEX_SHADER,vert))
 gl.attachShader(program,shader(gl.FRAGMENT_SHADER,frag))
 gl.linkProgram(program)
 if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program))
 gl.useProgram(program)
 const U={}
 for(let n of ['target','axisX','axisY','axisZ','scale','trans','quat','mode'])U[n]=gl.getUniformLocation(program,n)
 const att=['pos','nrm','rgb'].map(k=>gl.getAttribLocation(program,k))
 for(const a of att)gl.enableVertexAttribArray(a)
 function buffer(x){
  const b=gl.createBuffer()
  gl.bindBuffer(gl.ARRAY_BUFFER,b);gl.bufferData(gl.ARRAY_BUFFER,x,gl.STATIC_DRAW)
  return {b,n:x.length/9}
 }
 const ground=buffer(new Float32Array([[-8,-8],[8,-8],[-8,8],[-8,8],[8,-8],[8,8]].flatMap(a=>[...a,0,0,0,1,0,0,0])))
 function draw(obj,loc){
  if(!obj.n)return
  gl.bindBuffer(gl.ARRAY_BUFFER,obj.b)
  att.forEach((a,i)=>gl.vertexAttribPointer(a,3,gl.FLOAT,false,36,i*12))
  gl.uniform3fv(U.trans,loc[0]);gl.uniform4fv(U.quat,loc[1])
  gl.drawArrays(gl.TRIANGLES,0,obj.n)
 }
 let bodies=[]
 function load(clip){
  bodies.forEach(x=>gl.deleteBuffer(x.b))
  bodies=meshes(clip).map(buffer)
 }
 function paint(poses,view){
  const {width,height}=canvas
  gl.viewport(0,0,width,height)
  const {x,y,z,center,span}=view
  gl.uniform3fv(U.axisX,x);gl.uniform3fv(U.axisY,y);gl.uniform3fv(U.axisZ,z)
  gl.uniform3fv(U.target,center);gl.uniform2f(U.scale,2/span,2*width/span/height)
  gl.clearColor(.92,.94,.97,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT|gl.STENCIL_BUFFER_BIT)
  gl.enable(gl.DEPTH_TEST);gl.disable(gl.BLEND);gl.depthFunc(gl.LESS)
  gl.uniform1i(U.mode,0);draw(ground,[O,I])
  gl.uniform1i(U.mode,1);gl.disable(gl.DEPTH_TEST);gl.enable(gl.BLEND);gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA)
  gl.enable(gl.STENCIL_TEST);gl.stencilFunc(gl.EQUAL,0,255);gl.stencilOp(gl.KEEP,gl.KEEP,gl.INCR)
  bodies.forEach((mesh,i)=>{if(i>0)draw(mesh,poses[i])})
  gl.disable(gl.STENCIL_TEST);gl.enable(gl.DEPTH_TEST);gl.disable(gl.BLEND)
  gl.uniform1i(U.mode,2);bodies.forEach((mesh,i)=>draw(mesh,poses[i]))
 }
 return {load,paint}
}

// Software orthographic rasterization for file viewers without WebGL.
function fallback(canvas){
 const ctx=canvas.getContext('2d',{alpha:false})
 let geo,mesh=[],depth,frame,pixels
 function load(clip){
  geo=meshes(clip)
  mesh=geo.map(raw=>new Float32Array(raw.length/3))
 }
 function paint(poses,v){
  const w=canvas.width,h=canvas.height,scale=w/v.span
  if(!frame||frame.width!==w||frame.height!==h){
   frame=ctx.createImageData(w,h)
   pixels=new Uint32Array(frame.data.buffer)
   depth=new Float32Array(w*h)
  }
  pixels.fill(0xfff3efeb);depth.fill(-Infinity)
  const grid=Math.max(6,Math.round(scale*.05))
  for(let j=grid/2|0;j<h;j+=grid)for(let i=grid/2|0;i<w;i+=grid)pixels[j*w+i]=0xffd7d0ca
  geo.forEach((raw,id)=>{
   const out=mesh[id]
   const [pos,rot]=poses[id],t=sub(pos,v.center)
   const qi=[rot[0],-rot[1],-rot[2],-rot[3]]
   const X=mul(rotate(qi,v.x),scale),Y=mul(rotate(qi,v.y),-scale),Z=rotate(qi,v.z)
   const L=rotate(qi,[-.35,-.36,.86])
   const u=w/2+dot(v.x,t)*scale,b=h/2-dot(v.y,t)*scale,d=dot(v.z,t)
   for(let i=0,k=0;i<raw.length;i+=9,k+=3){
    const x=raw[i],y=raw[i+1],z=raw[i+2]
    out[k]=x*X[0]+y*X[1]+z*X[2]+u
    out[k+1]=x*Y[0]+y*Y[1]+z*Y[2]+b
    out[k+2]=x*Z[0]+y*Z[1]+z*Z[2]+d
   }
   for(let i=0,j=0;i<out.length;i+=9,j+=27){
    const x=out[i],y=out[i+1],z=out[i+2],p=out[i+3],q=out[i+4],r=out[i+6],s=out[i+7]
    const left=Math.max(0,Math.ceil(Math.min(x,p,r))),right=Math.min(w-1,Math.max(x,p,r)|0)
    const top=Math.max(0,Math.ceil(Math.min(y,q,s))),bottom=Math.min(h-1,Math.max(y,q,s)|0)
    if(left>right||top>bottom)continue
    const det=(p-x)*(s-y)-(r-x)*(q-y)
    if(Math.abs(det)<1e-8)continue
    const a=(s-y)/det,bb=(x-r)/det,c=(y-q)/det,dd=(p-x)/det
    const z1=out[i+5]-z,z2=out[i+8]-z
    let l=0
    for(let k=3;k<=21;k+=9)l+=L[0]*raw[j+k]+L[1]*raw[j+k+1]+L[2]*raw[j+k+2]
    const f=255*(.78+.085*Math.max(-1.3,l))
    const rgb=0xff000000|Math.min(255,f*raw[j+6])|(Math.min(255,f*raw[j+7])<<8)|(Math.min(255,f*raw[j+8])<<16)
    for(let iy=top;iy<=bottom;iy++){
     let v1=a*(left-x)+bb*(iy-y),v2=c*(left-x)+dd*(iy-y)
     for(let ix=left;ix<=right;ix++,v1+=a,v2+=c){
      if(v1<0||v2<0||v1+v2>1)continue
      const idx=iy*w+ix,val=z+v1*z1+v2*z2
      if(val>=depth[idx]){depth[idx]=val;pixels[idx]=rgb}
     }
    }
   }
  })
  ctx.putImageData(frame,0,0)
 }
 return {load,paint,soft:true}
}
