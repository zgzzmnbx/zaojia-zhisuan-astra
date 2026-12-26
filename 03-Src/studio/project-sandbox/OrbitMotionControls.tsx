import type {BakedSettings} from './baked-settings';

export function OrbitMotionControls({value,change,disabled}:{value:BakedSettings;change:(value:BakedSettings)=>void;disabled:boolean}){
 return <fieldset className="sandbox-orbit-motion" disabled={disabled}>
  <legend>0 秒往返环游</legend>
  <label>加速度 <output>{value.orbitMotion.acceleration}%</output><input className="range range-xs" aria-label="环游加速度" aria-valuetext={`${value.orbitMotion.acceleration}%`} type="range" min="25" max="300" step="5" value={value.orbitMotion.acceleration} onChange={e=>change({...value,orbitMotion:{...value.orbitMotion,acceleration:Number(e.target.value)}})}/></label>
  <label>速度 <output>{value.orbitMotion.speed}%</output><input className="range range-xs" aria-label="环游速度" aria-valuetext={`${value.orbitMotion.speed}%`} type="range" min="25" max="200" step="5" value={value.orbitMotion.speed} onChange={e=>change({...value,orbitMotion:{...value.orbitMotion,speed:Number(e.target.value)}})}/></label>
  <small>100% 为当前默认。速度为上限；加速度较低时，会提前减速转向。</small>
 </fieldset>;
}
