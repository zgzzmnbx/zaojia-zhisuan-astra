import test from 'node:test';
import assert from 'node:assert/strict';
import {orbitSweepAngle,createOrbitSweep,normalizeOrbitMotion} from '../03-Src/studio/project-sandbox/orbit-motion.ts';
import {normalizeSandboxParameters,saveCurrentParameters,readPersonalParameters} from '../03-Src/studio/project-sandbox/parameter-settings.ts';

test('default motion preserves the approved cosine trajectory throughout multiple cycles',()=>{
 for(let t=0;t<120;t+=.037)assert(Math.abs(orbitSweepAngle(t,{speed:100,acceleration:100})-(1-Math.cos(t*.182))*Math.PI/12)<1e-12);
});
test('speed and acceleration are independent, with bounded and smooth turnarounds',()=>{
 const a={speed:50,acceleration:100},b={speed:100,acceleration:100},c={speed:100,acceleration:200};
 assert(Math.abs(orbitSweepAngle(.01,a)-orbitSweepAngle(.01,b))<1e-10);
 assert(orbitSweepAngle(.1,c)>orbitSweepAngle(.1,b)*1.99);
 for(const speed of [25,50,100,200])for(const acceleration of [25,100,300]){
  const m={speed,acceleration},dt=.01;let prev=0,velocity=0,max=0;
  for(let t=dt;t<110;t+=dt){const x=orbitSweepAngle(t,m),v=(x-prev)/dt;
   assert(x>=-1e-10&&x<=Math.PI/6+1e-10);assert(Math.abs(v-velocity)/dt<=15*.182**2*acceleration/100*Math.PI/180+1e-8);
   max=Math.max(max,Math.abs(v));prev=x;velocity=v;
  }
  assert(max<=2.73*speed/100*Math.PI/180+1e-8);
 }
});
test('visible-time stepping is frame-rate independent and settings changes do not jump',()=>{
 const a=createOrbitSweep(),b=createOrbitSweep(),m={speed:75,acceleration:150};let x=0,y=0;
 for(let i=0;i<1800;i++)x+=a.step(1/60,m);
 for(let i=0;i<720;i++)y+=b.step(1/24,m);
 assert(Math.abs(x-y)<1e-10);assert.equal(a.step(0,{speed:150,acceleration:50}),0);
 a.reset();assert.equal(a.step(0,m),0);
});
test('old profiles acquire defaults; sliders clamp and persist only with explicit save',()=>{
 assert.deepEqual(normalizeSandboxParameters({baked:{modelBrightness:80}}).baked.orbitMotion,{speed:100,acceleration:100});
 assert.deepEqual(normalizeOrbitMotion({speed:Infinity,acceleration:999}),{speed:100,acceleration:300});
 assert.deepEqual(normalizeOrbitMotion({speed:-2,acceleration:0}),{speed:25,acceleration:25});
 const values=new Map();globalThis.localStorage={getItem:k=>values.get(k)??null,setItem:(k,v)=>values.set(k,v)} as Storage;
 try{const p=normalizeSandboxParameters({baked:{orbitMotion:{speed:75,acceleration:200}}});assert.equal(values.size,0);assert(saveCurrentParameters(p));assert.deepEqual(readPersonalParameters()?.baked.orbitMotion,p.baked.orbitMotion);p.baked.orbitMotion.speed=120;assert.equal(readPersonalParameters()?.baked.orbitMotion.speed,75)}finally{delete globalThis.localStorage}
});
