import {Context} from '@deepseek-ai/cordis'
import {SessionDataService} from '@deepseek-ai/dsh-session-data'
import Projections from '@deepseek-ai/dsh-session-projection'
import Prompt from '@deepseek-ai/dsh-system-prompt'
import Tools from '@deepseek-ai/dsh-tools'
import * as bridge from '@deepseek-ai/dsh-mcp-client'
import {Client} from '@modelcontextprotocol/sdk/client/index.js'
import {StreamableHTTPClientTransport} from '@modelcontextprotocol/sdk/client/streamableHttp.js'
import assert from 'node:assert/strict'
const {HUB_URL:url,FINDINGHUB_USERNAME:user,FINDINGHUB_PASSWORD:password,PROJECT_ID:project_id}=process.env
assert(user && password && project_id && new URL(url).hostname==='127.0.0.1')
const headers={Authorization:'Basic '+Buffer.from(user+':'+password).toString('base64'),'X-Client':'DSH'}
async function session(run){
 const ctx=new Context()
 try {
 for(const service of [SessionDataService,Projections,Prompt,Tools])ctx.plugin(service)
 ctx.plugin(bridge,{serverName:'findinghub',transport:'streamable-http',url,headers,toolLoading:'eager',failOnStartupError:true})
 const lookup=name=>ctx.tools?.registrations.get('mcp__findinghub__'+name)
 for(let i=0;i<120&&!lookup('search_findings');i++)await new Promise(r=>setTimeout(r,50))
 assert(lookup('get_context')&&lookup('search_findings'),'DSH tool registration')
 const call=async(name,args)=> (await lookup(name).execute(args,{signal:AbortSignal.timeout(8000)})).structuredContent
 assert((await call('get_context',{})).user)
 return await run(call)
 } finally {await ctx.fiber.dispose()}
}
const row=await session(call=>call('create_finding',{project_id,content:'fictional DSH material',idempotency_key:crypto.randomUUID()}))
await session(async call=>{
 const page=await call('search_findings',{project_id,keyword:'DSH material'})
 assert(page.items.some(x=>x.id===row.id))
 assert.equal((await call('get_finding',{project_id,finding_id:row.id})).content,'fictional DSH material')
})
await session(async call=>{
 const write=(name,params)=>call(name,{project_id,...params,idempotency_key:crypto.randomUUID()})
 const another=await write('create_finding',{content:'separate fictional finding'})
 const batch=await write('create_report',{name:'DSH status check',purpose:'regular',finding_ids:[row.id,another.id]})
 const updated=await write('update_report_items',{report_id:batch.id,expected_version:batch.version,items:[{finding_id:row.id,status:'drafted'}]})
 const result=await call('get_report',{project_id,report_id:batch.id})
 assert.equal(result.version,updated.version)
 assert.deepEqual(result.items.map(i=>[i.finding_id,i.status]),[[row.id,'drafted'],[another.id,'planned']])
 const review=await call('search_findings',{project_id,report_id:batch.id,queue:'review'})
 assert.deepEqual(review.items.map(item=>item.id),[row.id])
})
const client=new Client({name:'findinghub-integration',version:'1'})
try{
 await client.connect(new StreamableHTTPClientTransport(new URL(url),{requestInit:{headers}}))
 const result=await client.callTool({name:'get_finding',arguments:{project_id,finding_id:row.id}})
 assert.equal(result.structuredContent.content,'fictional DSH material')
}finally{await client.close()}
console.log('DSH Cordis sessions and JS SDK passed')
