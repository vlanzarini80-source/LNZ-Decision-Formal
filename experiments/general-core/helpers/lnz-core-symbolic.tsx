import {runAutonomous} from './lnz-core-runtime';
import {createWorkerClient} from './lnz-core-worker-client';
export function symbolicGenerator(){
 const seen=new Set<string>();
 return async (statement:string,diagnostics:readonly string[])=>{
 const last=diagnostics.at(-1)||'';
 const base=['rfl','simp','omega','ring','norm_num','linarith','aesop','tauto','constructor <;> aesop','intro <;> omega','intro <;> simp','intro <;> ring'];
 const ranked=/unsolved goals|no goals|type mismatch/i.test(last)?['constructor <;> aesop','intro <;> omega','intro <;> simp','intro <;> ring',...base]:base;
 const tactic=ranked.find(t=>!seen.has(t));if(!tactic)throw Error('STRATEGIES_EXHAUSTED');seen.add(tactic);
 return {statement,proof:'by\n  '+tactic};
 };
}
export async function runSymbolic(statement:string,budget:number){
 const env=process.env as Record<string,string|undefined>;
 const url=env.LNZ_LEAN_WORKER_URL,token=env.LNZ_LEAN_WORKER_TOKEN;
 return runAutonomous(statement,budget,url&&token?createWorkerClient(url,token):null,symbolicGenerator());
}

