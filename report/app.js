const $=id=>document.getElementById(id)
const content=JSON.parse($('content').textContent)
const {clips,policy,bytes,source,stats,blind}=content
const paired=content.paired
const explanations={
 jepa_perturb:['放好一块后不再重查整排','不再检查已经放好的字母，被推走的字母会留在目标区外。','每次放下字母后检查整排，找到被推走的字母再抓取。'],
 airpods_insert:['耳机入槽前不修正水平偏差','耳机与手腕的相对位置有微小变化。取消补偿后，下降时很容易卡在盒沿。','悬停 140 毫秒，观察耳机的实际位置，再据此修正手腕的落点。'],
 rubiks_turn:['把魔方抓取点固定在支架中心','双臂只按标称中心抓取，忽略了魔方的初始水平偏移。','根据观测到的起点夹紧，转动前先向支架中心移动一段，转完再对中。']
}
const reasons={'letter pose':'字母未归位','stem not touching well floor':'耳机未触及槽底','earbud not seated':'耳机未入座','not settled':'物体未静止','unstable base':'魔方底座失稳','face turn or bimanual grip':'转面或夹持不合格','right layer not restored':'右层角度超差','arm touched case':'手臂碰到耳机盒','timeout':'超时','not released':'夹爪未完全松开','missing two-finger lift':'双指抬升不足'}
const titles=['排列字母','受扰复位','插入白板笔','耳机入槽','转动魔方']
const tasks=['jepa_arrange','jepa_perturb','marker_insert','airpods_insert','rubiks_turn']
const pretty=n=>n.toLocaleString('en-US')
const pct=(x,n=2)=>(100*x).toFixed(n)+'%'
const char=i=>'JEPA'[i]
let cv=$('canvas')
let gl
try{gl=renderer(cv)}catch(e){console.warn(e);const clean=cv.cloneNode(false);cv.replaceWith(clean);cv=clean}
if(!gl)gl=fallback(cv)
let id=1,clip,poses,ms=0,end=1,playing=false,mark=0,aspect=1
let variant=''
let camera='work',yaw=0,tilt=1,zoom=1,focus=[0,0,.1],span=.9
const display=(text,color='')=>{ $('phase').textContent=text }
function resetView(name){
 camera=name
 const kind=clip.record.task,lettersTask=id<3
 $('views').querySelectorAll('button[data-view]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.view===name))
 let goal=clip.goals[0],home=kind==='rubiks_turn'?.17:.08
 zoom=1
 if(name==='wide'){
  yaw=.21;tilt=.62;span=lettersTask?1.17:1.67
  focus=[0,.028,.23]
 }else if(name==='top'){
  yaw=0;tilt=Math.PI/2;span=lettersTask?.65:id===3?.87:id===4?.54:.33
  focus=[0,lettersTask?-.046:0,.1]
 }else{
  yaw=[-.18,-.16,.12,.25,-.36,.58][id]
  tilt=[1.1,1.12,1.03,.69,.53,.48][id]
  span=[.78,.78,.78,.91,.50,.30][id]
  focus=[0,lettersTask?-.048:0,lettersTask?.075:home]
 }
}
function view(){
 const e=Math.sin(yaw),f=Math.cos(yaw),g=Math.sin(tilt),h=Math.cos(tilt)
 return {x:[f,e,0],y:[-e*g,f*g,h],z:[e*h,-f*h,g],center:focus,span:span*zoom*Math.max(1,aspect/1.79)}
}
function phaseName(){
 const v=clip.events, rec=clip.record
 let k=0
 while(k+1<v.length&&ms>=v[k+1][0])k++
 const [,name,i]=v[k]
 const states={approach:'靠近',pinch:'夹取',up:'抬起',carry:'搬运',guide:'对准盒口',level:'悬停测量',insert:'校正落点',down:'落位',open:'松开',hold:'双臂夹持',shift:'平移',turn:'转动右层',seat:'放回支架',back:'退出',align:'双臂对准',recover:'退回重试',done:'稳定检查'}
 let label=states[name]||(v[k-1]?.[1]==='approach'?'下探':'收臂')
 $('phase').classList.toggle('miss',ms>=end-2&&!rec.passed)
 if(ms>=end-2)label=rec.passed?'本局通过':'本局未通过'
 else if(id<3&&name!=='done')label+=' · '+char(i)
 else if(id===3&&name!=='done')label+=i===0?' · 蓝笔':' · 红笔'
 display(label)
 let push=rec.push_step*2
 $('callout').hidden=!(push>=0&&ms>=push&&ms<push+1150)
 if(!$('callout').hidden)$('callout').textContent=char(rec.push_index)+' 被推开 '+rec.push_mm.toFixed(2)+' mm'
}
function paint(){
 if(!poses)return
 gl.paint(poses(ms),view())
 if(variant==='miss'&&$('joint')){
  const k=Math.max(0,Math.min(clip.turn_deg.length-1,Math.round(ms/clip.turn_dt_ms)-1))
  $('joint').textContent=(ms===0?0:clip.turn_deg[k]).toFixed(3)+'°'
 }
 $('clock').textContent=(ms/1000).toFixed(2)+' / '+(end/1000).toFixed(2)+' s'
 $('time').value=ms
 phaseName()
}
function fit(){
 const w=cv.clientWidth,h=cv.clientHeight
 if(!w||!h)return
 aspect=w/h
 let r=Math.min(devicePixelRatio||1,2)
 if(gl.soft)r=Math.min(r,900/w,600/h)
 cv.width=Math.round(w*r);cv.height=Math.round(h*r)
 paint()
}
let last=0,frameId=0
function state(on){
 playing=on
 $('play').textContent=on?'暂停':ms>=end?'重播':'播放'
 cancelAnimationFrame(frameId)
 last=performance.now()
 if(playing)frameId=requestAnimationFrame(tick)
}
function tick(now){
 if(!playing)return
 ms=Math.min(end,ms+Math.min(now-last,160)*Number($('rate').value))
 last=now
 paint()
 if(ms>=end)state(false)
 else frameId=requestAnimationFrame(tick)
}
function jump(t=mark){
 if(id===4||id===5){resetView('work');focus=id===4?[...clip.goals[0].slice(0,2),.064]:[0,0,.17];span=id===4?.215:.235}
 ms=Math.max(t-550,0);$('rate').value='0.5';paint();state(true)
}
function change(index,play=true,mode='',offset=0){
 id=index;variant=mode
 const missed=mode==='miss'
 clip=missed?content.miss:mode?paired.clips[clips[index].record.task][mode]:clips[index]
 const rec=clip.record
 const a=tasks.indexOf(rec.task)
 document.querySelectorAll('#tabs button').forEach((b,i)=>b.setAttribute('aria-pressed',i===a))
 $('types').hidden=a!==1||!!mode
 $('variants').hidden=!mode||missed
 $('returnDemo').hidden=!missed
 $('with').setAttribute('aria-pressed',mode==='on')
 $('without').setAttribute('aria-pressed',mode==='off')
 $('sample').textContent=mode?'训练对照 · '+(mode==='on'?'完整策略':'关闭反馈'):'验证集回放'
 $('sample').classList.toggle('warm',mode==='off'||missed)
 $('origin').textContent=(mode?'两版来自同一训练场景。切换时保留仿真时间，若已到末尾则对比最终状态。':'回放取自验证集，每项取该组第一个开局，受扰拼字按两类推力分别取第一局。')+'每 32 毫秒采样物理引擎的刚体位姿，机械臂外壳及魔方贴纸为展示用简化外观。'
 $('active').setAttribute('aria-pressed',id===1)
 $('placed').setAttribute('aria-pressed',id===2)
 const descriptions=[
  ['把四块字母排成 JEPA','夹住每块字母的一段直笔画，搬运时转正。按字母目标位置放下，直到四块都在容差内。','看第一个字母落位','down'],
  ['抓取点变了','夹爪接近 '+char(rec.push_index)+' 时，外力将字母推开。机械臂发现抓取点已变化，先撤回，再按新位置抓取。','慢放推力与重试','recover'],
  ['放好的字母又被推开','字母 '+char(rec.push_index)+' 已经就位，后来受力移出目标区。机械臂检查整排字母，只补抓偏离目标的部分。','慢放外力扰动','recover'],
  ['两支笔依次竖直入杯','两支笔起初平放。两臂分别抓住笔身，在搬运中转成竖直姿态，先蓝后红插入杯中。','看第一支笔入杯','down'],
  ['先对准，再下降','手腕旋转后，耳机实际位置可能偏离计划落点。机械臂在槽口上方停 140 毫秒，读取水平误差后再次对准。','放大对准过程','level'],
  ['双臂协作转动一层','左臂固定主体，右臂将可旋转层转动约 90°。两只夹爪保持接触，完成后把魔方放回支架。','放大转面过程','turn']
 ][id]
 $('ctitle').textContent=mode?titles[a]+' · '+(rec.passed?'通过':(reasons[rec.reason]||rec.reason)):descriptions[0]
 $('why').textContent=mode?explanations[rec.task][mode==='on'?2:1]:descriptions[1]
 if(missed){
  $('sample').textContent='主测试 · 失败'
  $('ctitle').textContent='比门槛少了 0.014°'
  $('why').textContent='右层一度转到 '+Math.max(...clip.turn_deg).toFixed(3)+'°。松爪后回落至 '+rec.degrees.toFixed(3)+'°，低于 90° 的最终判定门槛。'
  $('origin').textContent='这是主测试中唯一未通过的开局，已独立复跑并核对评分。当前转角取自每 2 毫秒的关节读数，物体外观按 32 毫秒采样的刚体位姿绘制。'
 }
 $('jump').textContent='▷  '+(missed?'慢放松爪后的回落':descriptions[2])
 $('seed').textContent='seed  '+rec.seed
 const measures=[]
 if(rec.push_target)measures.push(['推开距离',rec.push_mm.toFixed(2)+' mm'])
 if(id===5&&rec.degrees!=null)measures.push(['转动量',rec.degrees.toFixed(3)+'°'],['双臂共同夹持', (rec.dual_steps*.002).toFixed(3)+' s'])
 else if(id===4&&rec.tilt_deg!=null)measures.push(['最终倾角',rec.tilt_deg.toFixed(3)+'°'])
 else if(rec.min_lift_mm!=null)measures.push(['最小抬升高度',rec.min_lift_mm.toFixed(2)+' mm'])
 if(rec.max_error_mm!=null)measures.push(['最大位置误差',rec.max_error_mm.toFixed(3)+' mm'])
 measures.push(['仿真时长',rec.seconds.toFixed(2)+' s'])
 $('detail').innerHTML=measures.map(([name,v])=>'<div class="stat"><span>'+name+'</span><strong>'+v+'</strong></div>').join('')
 if(missed){
  $('detail').firstElementChild.firstElementChild.textContent='当前转角'
  $('detail').querySelector('strong').id='joint'
 }
 poses=decode(clip);gl.load(clip)
 end=Math.round(rec.seconds*1000);ms=Math.min(end,offset)
 mark=rec.push_step!=null?2*rec.push_step:(clip.events.find(e=>e[1]===descriptions[3])?.[0]??Math.max(0,end-450))
 if(missed)mark=clip.events.find(e=>e[1]==='open')[0]
 $('pin').style.left=(mark/end*100)+'%';$('time').max=end;$('rate').value='2'
 resetView('work');fit();state(play&&!matchMedia('(prefers-reduced-motion: reduce)').matches)
}
titles.forEach((title,i)=>{
 let b=document.createElement('button')
 b.innerHTML='<b>0'+(i+1)+'</b>'+title;b.onclick=()=>change([0,1,3,4,5][i])
 $('tabs').appendChild(b)
})
$('active').onclick=()=>change(1);$('placed').onclick=()=>change(2)
$('back').onclick=()=>change(id,false)
$('returnDemo').onclick=()=>change(5,false)
$('seeMiss').onclick=()=>{
 change(5,false,'miss',Infinity)
 $('tabs').scrollIntoView({block:'start'})
 $('jump').focus({preventScroll:true})
}
function swap(mode){
 const position=ms>=end?Infinity:ms
 const speed=$('rate').value
 change(id,false,mode,position)
 $('rate').value=speed
}
$('with').onclick=()=>swap('on')
$('without').onclick=()=>swap('off')
$('play').onclick=()=>{if(ms>=end)ms=0;state(!playing);paint()}
$('jump').onclick=()=>jump()
$('time').oninput=e=>{ms=Number(e.target.value);state(false);paint()}
$('views').querySelectorAll('button').forEach(b=>b.onclick=()=>{resetView(b.dataset.view||'work');paint()})
document.addEventListener('keydown',e=>{
 if(e.target!==cv&&e.target!==document.body)return
 if(e.key===' '){e.preventDefault();$('play').click()}
 if(['ArrowLeft','ArrowRight'].includes(e.key)){
  e.preventDefault();ms=Math.max(0,Math.min(end,ms+(e.key==='ArrowLeft'?-250:250)));state(false);paint()
 }
})
let drag
cv.onpointerdown=e=>{drag=[e.clientX,e.clientY];cv.setPointerCapture(e.pointerId)}
cv.onpointermove=e=>{
 if(!drag)return
 yaw-=(e.clientX-drag[0])*.008
 tilt=Math.min(Math.PI/2,Math.max(.18,tilt+(e.clientY-drag[1])*.008))
 drag=[e.clientX,e.clientY];paint()
}
cv.onlostpointercapture=cv.onpointerup=cv.onpointercancel=()=>drag=null
cv.addEventListener('wheel',e=>{
 if(e.ctrlKey)return
 e.preventDefault();zoom=Math.min(3.2,Math.max(.23,zoom*Math.exp(.0015*e.deltaY)));paint()
},{passive:false})
document.addEventListener('visibilitychange',()=>{if(document.hidden)state(false)})
new ResizeObserver(fit).observe(cv)
$('download').onclick=()=>{
 const a=document.createElement('a')
 const link=URL.createObjectURL(new Blob([source],{type:'text/plain;charset=utf-8'}))
 a.href=link;a.download='policy.py';a.click();setTimeout(()=>URL.revokeObjectURL(link),1000)
}
$('copy').onclick=async()=>{
 try{await navigator.clipboard.writeText(source);$('copy').textContent='已复制'}
 catch(e){
  const sel=getSelection(),r=document.createRange();r.selectNodeContents($('source'));sel.removeAllRanges();sel.addRange(r)
  $('copy').textContent='已选中，可手动复制'
 }
}
$('source').textContent=source
$('hash').textContent='policy.py  ·  '+pretty(bytes)+' 字节  ·  SHA-256  '+policy
$('intro').textContent='一个 '+pretty(bytes)+' 字节的 Python 控制器，完成五项桌面操作。按真实仿真轨迹回放，可拖动视角或慢放关键动作。'
const extra=content.extra
$('versions').hidden=!extra?.upstream
const fmt=(v,showBound)=>{
 const small=showBound?'<span class="bound">下界 '+pct(v.lower95_simultaneous,3)+'</span>':''
 const wide=showBound?'<td class="wideonly">'+pct(v.lower95_simultaneous,3)+'</td>':''
 return '<td class="'+(v.ok*100>v.n*99?'pass':'fail')+'">'+pretty(v.ok)+' / '+pretty(v.n)+'<small>'+pct(v.ok/v.n)+'</small>'+small+'</td>'+wide
}
function table(which){
 const primary=which==='primary',hard=which==='stress'
 const rows=primary?stats:hard?extra.stress8:extra.upstream
 const total=Object.values(rows).reduce((n,v)=>n+v.n,0)
 const hits=Object.values(rows).filter(v=>v.ok*100>v.n*99).length
 const version=which==='upstream'?'4.2.0':'3.15.0'
 $('versions').querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',b.id===which))
 $('tabletitle').textContent=blind?(hard?'扩大初始偏移后的表现':(primary?'主测试':'上游版本复核')+' · '+hits+' / 10 组成功率超过 99%'):'验证集结果'
 $('caption').textContent=blind?
  'MuJoCo '+version+'，共 '+pretty(total)+' 个独立开局。'+(hard?'每件可移动物体的水平起点都额外移动 8 毫米，支架、杯子和目标不动。这批压力测试单独统计。':
  '每个任务各测两组。第一组按环境原有方式随机摆放，第二组在此基础上给每件物体独立增加随机方向的 5 毫米水平偏移。'):
  '以下 '+pretty(total)+' 局来自独立验证集，展示冻结策略在正式测试前的表现。'
 const column=blind?'<th class="wideonly">成功率下界</th>':''
 const header=hard?'<th>偏移 8 mm</th><th>失败局数</th>':'<th>常规开局</th>'+column+'<th>偏移 5 mm</th>'+column
 $('score').innerHTML='<thead><tr><th>任务</th>'+header+'</tr></thead><tbody>'+
  tasks.map((t,i)=>{
   const s=rows[t+' 8mm']
   const cols=hard?fmt(s,false)+'<td>'+pretty(s.n-s.ok)+'</td>':fmt(rows[t+' 0mm'],blind)+fmt(rows[t+' 5mm'],blind)
   return '<tr><td>'+titles[i]+'</td>'+cols+'</tr>'
  }).join('')+'</tbody>'
 const notes=[]
 if(hard){
  for(let [key,value] of Object.entries(rows)){
   const fail=Object.entries(value.failures)
   if(fail.length)notes.push(titles[tasks.indexOf(key.split(' ')[0])]+'有 '+fail.map(([k,v])=>v+' 局'+(reasons[k]||k)).join('、')+'。')
  }
  notes.push('加大偏移的结果只用于说明工作范围，不计入主测试。')
 }else if(blind){
  notes.push('下界采用单侧 Clopper–Pearson 精确二项法，每个版本各对十组做 Bonferroni 校正，同时置信水平为 95%。')
  const pushed=['active','placed'].map(t=>[0,5].map(mm=>rows['jepa_perturb '+mm+'mm'].pushes[t][1]).reduce((a,b)=>a+b,0))
  notes.push('受扰拼字中，抓取前被推 '+pretty(pushed[0])+' 局，放好后被推 '+pretty(pushed[1])+' 局。')
 }else notes.push('验证阶段每项每组 200 局。')
 $('statsnote').textContent=notes.join(' ')
 $('coverage').hidden=!(extra&&primary)
 $('failure').hidden=!(content.miss&&primary)
 $('scatter').hidden=!(content.directions&&hard)
 if(extra&&primary){
  const amount=Object.values(extra.coverage).reduce((n,v)=>n+v.distinct_xy,0)
  const lowest=Math.min(...Object.values(extra.coverage).filter(v=>v.left_to_right).map(v=>Object.keys(v.left_to_right).length))
  const rep=extra.replication
  $('coverage').textContent='冻结策略后再抽取测试种子。重建了 '+pretty(amount)+' 个初始布局，各任务内没有重复，也未与训练或验证开局重合。四组拼字均覆盖环境允许的 '+lowest+' 种乱序。在独立目录复跑 '+rep.n+' 局，'+rep.identical+' 局的所有评分字段完全一致。'
 }
}
for(const name of ['primary','upstream','stress'])$(name).onclick=()=>table(name)
table('primary')
if(content.directions){
 const {sectors,half_planes,rows}=content.directions
 const axis=[]
 for(const k of [-10,-5,0,5,10]){
  const a=166+k*11,b=122-k*11
  axis.push('<path d="M'+a+' 12v220 M56 '+b+'h220" stroke="'+(k?'#e4ebee':'#8ca4af')+'"/>')
  axis.push('<text x="'+a+'" y="248" text-anchor="middle">'+k+'</text><text x="48" y="'+(b+4)+'" text-anchor="end">'+k+'</text>')
 }
 const dots=rows.slice().sort((a,b)=>b.passed-a.passed).map(r=>{
  const p=' transform="translate('+(166+r.x_mm*11).toFixed(2)+' '+(122-r.y_mm*11).toFixed(2)+')"'
  const name='<title>'+(r.passed?'通过':'失败')+' · '+r.x_mm.toFixed(2)+', '+r.y_mm.toFixed(2)+' mm · seed '+r.seed+'</title>'
  return r.passed?'<circle class="mark dot" r="1.75"'+p+'>'+name+'</circle>':'<path class="mark cross" d="M-2 -2L2 2 M-2 2L2 -2"'+p+'>'+name+'</path>'
 })
 $('positions').innerHTML='<g fill="#495f70">'+axis.join('')+'<text x="288" y="248">X/mm</text><text text-anchor="middle" transform="translate(14 122) rotate(-90)">Y/mm</text></g>'+dots.join('')
 $('directionText').textContent='额外向左偏移的 '+half_planes.negative_x_n+' 局中有 '+half_planes.negative_x_failed+' 局失败，向右偏移的 '+half_planes.positive_x_n+' 局全部通过。与正左方夹角小于 22.5° 的 '+sectors.left.n+' 局都因底座失稳而失败。'
 const controls=$('scatter').querySelectorAll('button')
 controls.forEach(b=>b.onclick=()=>{
  controls.forEach(other=>other.setAttribute('aria-pressed',b===other))
  $('positions').dataset.show=b.dataset.show
 })
}
if(paired){
 $('counterfactual').hidden=false
 const html=Object.entries(paired.summary).map(([task,s])=>{
  const link=paired.clips[task]?'<button data-task="'+task+'" aria-label="查看'+titles[tasks.indexOf(task)]+'的配对回放">对照</button>':'—'
  return '<tr><td>'+explanations[task][0]+'</td><td>'+s.baseline+' / '+s.n+'</td><td>'+s.ablated+' / '+s.n+'</td><td>'+link+'</td></tr>'
 })
 $('contrasts').innerHTML='<thead><tr><th>单项改动</th><th>完整策略</th><th>关闭反馈</th><th>回放</th></tr></thead><tbody>'+html.join('')+'</tbody>'
 $('contrasts').querySelectorAll('button').forEach(button=>{
  button.onclick=()=>{
   const key=button.dataset.task
   const index=key==='jepa_perturb'?(paired.clips[key].on.record.push_target==='placed'?2:1):key==='airpods_insert'?4:5
   change(index,false,'off',Infinity)
   $('tabs').scrollIntoView({block:'start'})
   $('with').focus({preventScroll:true})
  }
 })
}
change(1,false)
ms=Math.max(0,mark-450);paint()
