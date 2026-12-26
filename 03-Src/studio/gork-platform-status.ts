export type GorkPlatform={state:'checking'|'offline'|'paused'|'connected'|'error';message:string;checked_at:number;worker_running?:boolean;robot_connected?:boolean;notifications_enabled?:boolean};
export function gorkPlatformPresentation(value:GorkPlatform|null,failed:number|boolean=0,now=Date.now()){
 if(failed===true||Number(failed)>=2)return {tone:'error',label:'Gork 连接检测连续失败，正在自动重试'};
 if(failed)return {tone:'offline',label:'正在重新确认 Gork 连接'};
 if(!value)return {tone:'offline',label:'正在自动连接 Gork'};
 if(value.state==='checking')return {tone:'offline',label:value.message};
 if(!value.worker_running||now-value.checked_at*1000>40000)return {tone:'error',label:'Gork 连接状态异常，正在自动恢复'};
 if(now-value.checked_at*1000>20000)return {tone:'offline',label:'Gork 状态待更新，正在重新确认连接'};
 if(value.state==='offline'||value.state==='paused')return {tone:'offline',label:value.message};
 if(value.state!=='connected')return {tone:'error',label:value.message};
 if(value.notifications_enabled===false)return {tone:'offline',label:'Gork 已连接 · 阶段通知已关闭'};
 return {tone:'connected',label:'Gork 已连接 · '+(value.robot_connected?'Watch 已连接':'Watch 未连接')+' · '+(value.notifications_enabled?'阶段通知已开启':'阶段通知已关闭')};
}
