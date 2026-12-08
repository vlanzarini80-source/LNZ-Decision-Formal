import {solveRealRoots} from '../../helpers/solveRealRoots';
export async function handle(request:Request){try{const body=await request.text();const result=solveRealRoots(body);return Response.json(result)}catch(e){return Response.json({error:String(e)},{status:400})}}
