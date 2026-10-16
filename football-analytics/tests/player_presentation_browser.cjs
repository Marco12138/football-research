/* Read-only visual checks; no observations or practice answers are submitted. */
const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('node:fs');
(async()=>{
 const base='http://127.0.0.1:8027',out='var/decision-game-qa/presentation-v2';fs.mkdirSync(out,{recursive:true});
 const browser=await chromium.launch({headless:true,channel:'chrome'}),results=[];
 try{for(const viewport of [{width:1440,height:1000},{width:390,height:844}]){
  const page=await browser.newPage({viewport}),errors=[];page.on('pageerror',e=>errors.push(String(e)));page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});
  await page.goto(base+'/research/player-view?lang=zh-CN&case_id=sc-8_338',{waitUntil:'networkidle'});
  await page.waitForFunction(()=>window.__PLAYER_VIEW_QA__?.presentationVersion==='player-presentation-v2');
  await page.locator('#pv-pause-point').click();
  const before=await page.evaluate(()=>window.__PLAYER_VIEW_QA__);assert.equal(before.renderer,true);assert.ok(before.avatarRig.every(p=>p.bones===15));
  for(const mesh of before.meshPositions){const p=before.nativePositions.find(p=>p.id===mesh.id);assert.ok(Math.abs(p.x-mesh.x)<1e-10&&Math.abs(p.y-mesh.y)<1e-10);}
  const pixels=await page.locator('#pv-scene > canvas').first().evaluate(c=>{const s=document.createElement('canvas');s.width=160;s.height=90;const x=s.getContext('2d');x.drawImage(c,0,0,160,90);const a=x.getImageData(0,0,160,90).data;return new Set(Array.from({length:a.length/4},(_,i)=>`${a[i*4]},${a[i*4+1]},${a[i*4+2]}`)).size;});assert.ok(pixels>150);
  await page.screenshot({path:`${out}/view-${viewport.width}.png`,fullPage:true});
  await page.locator('#pv-look-ball').click();const ballView=await page.evaluate(()=>window.__PLAYER_VIEW_QA__);
  assert.deepEqual(ballView.nativePositions,before.nativePositions);assert.deepEqual(ballView.ball,before.ball);assert.deepEqual(ballView.camera,before.camera);assert.equal(ballView.inputHash,before.inputHash);
  await page.screenshot({path:`${out}/ball-${viewport.width}.png`,fullPage:true});
  await page.locator('#pv-direction').click();await page.locator('#pv-prev').click();const previous=await page.evaluate(()=>window.__PLAYER_VIEW_QA__);
  assert.notDeepEqual(previous.avatarRig,before.avatarRig);await page.locator('#pv-next').click();assert.deepEqual((await page.evaluate(()=>window.__PLAYER_VIEW_QA__)).avatarRig,before.avatarRig);
  const rig=await page.evaluate(async()=>{
    const {createPlayer,posePlayer,disposePresentation}=await import('/static/js/player-presentation.js');const T=await import('/static/vendor/three/0.180.0/three.module.js');const scene=new T.Scene(),p=createPlayer(0x126da1,14);scene.add(p.root);p.root.position.set(4,0,8);
    const weights=p.mesh.geometry.attributes.skinWeight;let error=0;for(let i=0;i<weights.count;i++)error=Math.max(error,Math.abs(weights.getX(i)+weights.getY(i)+weights.getZ(i)+weights.getW(i)-1));
    posePlayer(p,5,.8,true,false);scene.updateMatrixWorld(true);p.mesh.skeleton.update();const v=new T.Vector3();let finite=true;for(let i=0;i<p.mesh.geometry.attributes.position.count;i++){p.mesh.getVertexPosition(i,v);if(!v.toArray().every(Number.isFinite))finite=false;}
    const root=p.root.position.toArray();posePlayer(p,0,.8,false,true);const stopped=p.mesh.userData.pose.active===false,wire=p.mesh.material.wireframe;disposePresentation(scene);return {error,finite,root,stopped,wire};
  });assert.ok(rig.error<1e-6);assert.equal(rig.finite,true);assert.deepEqual(rig.root,[4,0,8]);assert.equal(rig.stopped,true);assert.equal(rig.wire,true);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);assert.deepEqual(errors,[]);
  const timings=[];for(let n=0;n<12;n++){await page.locator('#pv-prev').click();timings.push((await page.evaluate(()=>window.__PLAYER_VIEW_QA__)).renderMilliseconds);}
  const metrics=await page.evaluate(()=>window.__PLAYER_VIEW_QA__);assert.ok(metrics.drawCalls<240);assert.ok(metrics.triangles<600000);
  results.push({viewport,pixels,skinned_rig:true,native_positions:true,look_ball_no_data_mutation:true,drawCalls:metrics.drawCalls,triangles:metrics.triangles,medianRenderMilliseconds:timings.sort((a,b)=>a-b)[6],errors});await page.close();
 }
 fs.writeFileSync(`${out}/result.json`,JSON.stringify(results,null,2));console.log(JSON.stringify(results));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
