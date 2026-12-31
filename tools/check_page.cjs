// Optional local HTML check. Uses playwright installed by the workstation runtime.
const fs=require('fs'),path=require('path'),url=require('url'),assert=require('node:assert/strict'),os=require('os')
const {chromium}=require('playwright')
const shell=process.env.CHROMIUM_SHELL
const target=path.resolve(process.argv[2] || 'report/index.html')
const noGL=process.argv.includes('--cpu')
async function test(){
 const browser=await chromium.launch({headless:true,executablePath:shell||undefined,args:noGL?['--disable-webgl']:[]})
 try{
  const page=await browser.newPage({viewport:{width:1280,height:1024},offline:true,reducedMotion:'reduce'})
  const errors=[]
  page.on('pageerror',e=>{console.log(e);errors.push(e)})
  page.on('console',m=>{if(m.type()==='error'||m.type()==='warning')console.log(m.text().slice(0,220))})
  await page.goto(url.pathToFileURL(target).href)
  const dir=process.env.CHECK_DIR||fs.mkdtempSync(path.join(os.tmpdir(),'jepa-check-'))
  console.log('QA directory',dir)
  await page.screenshot({path:path.join(dir,'intro.png'),fullPage:true})
  assert.equal(errors.length,0)
  assert.equal(await page.locator('#score tbody tr').count(),5)
  assert.equal(await page.locator('#tabs button').count(),5)
  const byteLength=await page.locator('#source').evaluate(el=>new TextEncoder().encode(el.textContent).length)
  assert.equal(byteLength,fs.statSync('sim/policy.py').size)
  assert.equal(await page.locator('#source').textContent(),fs.readFileSync('sim/policy.py','utf8'))
  console.log('Policy bytes',byteLength)
  const frames=[3200,6260,2650,4190,2790]
  for(let idx=0;idx<5;idx++){
   await page.locator('#tabs button').nth(idx).click()
   const setTime=async time=>page.locator('#time').evaluate((e,x)=>{e.value=x;e.dispatchEvent(new Event('input'))},time)
   await setTime(frames[idx])
   const stage=page.locator('.stage')
   await stage.screenshot({path:path.join(dir,'task'+idx+'.png')})
   console.log(await page.locator('#ctitle').innerText(),await page.locator('#phase').innerText(),await page.locator('#clock').innerText())
   if(idx===1){
    await page.locator('#placed').click()
    assert.equal(await page.locator('#placed').getAttribute('aria-pressed'),'true')
    await setTime(17900)
    await stage.screenshot({path:path.join(dir,'placed.png')})
   }
   await page.locator('#jump').click()
   await page.waitForTimeout(220)
   assert.equal(await page.locator('#play').textContent(),'暂停')
   await page.locator('#play').click()
   assert.equal(await page.locator('#play').textContent(),'播放')
   await page.locator('[data-view=top]').click()
   await page.locator('[data-view=wide]').click()
   await page.locator('#reset').click()
   await setTime(50000)
   assert.equal(await page.locator('#phase').innerText(),'本局通过')
  }
  const supplemental=await page.locator('#versions').isVisible()
  if(supplemental){
   for(const key of ['upstream','stress','primary']){
    await page.locator('#'+key).click()
    assert.equal(await page.locator('#'+key).getAttribute('aria-pressed'),'true')
    assert.equal(await page.locator('#score tbody tr').count(),5)
    assert.equal(await page.locator('#scatter').isVisible(),key==='stress')
    if(key==='stress'){
     assert.equal(await page.locator('#positions .mark').count(),500)
     await page.locator('button[data-show=fail]').click()
     assert.equal(await page.locator('#positions .mark:visible').count(),121)
     await page.locator('button[data-show=pass]').click()
     assert.equal(await page.locator('#positions .mark:visible').count(),379)
     await page.locator('button[data-show=all]').click()
     await page.locator('#scatter').screenshot({path:path.join(dir,'scatter.png')})
    }
    console.log(key,await page.locator('#tabletitle').innerText())
   }
  }
  if(await page.locator('#failure').isVisible()){
   await page.locator('#seeMiss').click()
   assert.equal(await page.locator('#phase').innerText(),'本局未通过')
   assert.equal(await page.locator('#joint').innerText(),'89.986°')
   await page.locator('#time').evaluate(e=>{e.value=3000;e.dispatchEvent(new Event('input'))})
   const degrees=parseFloat(await page.locator('#joint').innerText())
   assert(degrees>0 && degrees<90)
   await page.locator('#returnDemo').click()
   assert.equal(await page.locator('#sample').innerText(),'验证集回放')
   assert.equal(await page.locator('#contrasts tbody tr').count(),3)
   const count=await page.locator('#contrasts button').count()
   for(let i=0;i<count;i++){
    await page.locator('#contrasts button').nth(i).click()
    assert.equal(await page.locator('#phase').innerText(),'本局未通过')
    const seed=await page.locator('#seed').innerText()
    await page.locator('#with').click()
    assert.equal(await page.locator('#phase').innerText(),'本局通过')
    assert.equal(await page.locator('#seed').innerText(),seed)
    await page.locator('#without').click()
    assert.equal(await page.locator('#phase').innerText(),'本局未通过')
    await page.locator('#back').click()
    assert.equal(await page.locator('#sample').innerText(),'验证集回放')
   }
   console.log(count,'paired training replays passed')
  }
  await page.locator('details summary').click()
  const [download]=await Promise.all([page.waitForEvent('download'),page.locator('#download').click()])
  assert.deepEqual(fs.readFileSync(await download.path()),fs.readFileSync('sim/policy.py'))
  await page.locator('details summary').click()
  await page.setViewportSize({width:390,height:844})
  await page.locator('#tabs button').nth(1).click()
  await page.screenshot({path:path.join(dir,'phone.png'),fullPage:true})
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),true)
  assert.equal(await page.locator('#score').evaluate(e=>e.scrollWidth<=e.parentElement.clientWidth+1),true)
  assert.equal(errors.length,0)
  console.log('All playback checks passed')
 }finally{await browser.close()}
}
test().catch(e=>{console.error(e);process.exitCode=1})
