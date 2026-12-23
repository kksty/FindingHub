import {Context} from '@deepseek-ai/cordis'
import {SessionDataService} from '@deepseek-ai/dsh-session-data'
import Projections from '@deepseek-ai/dsh-session-projection'
import Prompt from '@deepseek-ai/dsh-system-prompt'
import Tools from '@deepseek-ai/dsh-tools'
import * as bridge from '@deepseek-ai/dsh-mcp-client'
import {Client} from '@modelcontextprotocol/sdk/client/index.js'
import {StreamableHTTPClientTransport} from '@modelcontextprotocol/sdk/client/streamableHttp.js'
import assert from 'node:assert/strict'
const {HUB_URL:url,FINDINGHUB_TOKEN:token,PROJECT_ID:project_id}=process.env
assert(token && project_id && new URL(url).hostname==='127.0.0.1')
const headers={Authorization:'Bearer '+token}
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
const client=new Client({name:'findinghub-integration',version:'1'})
try{
 await client.connect(new StreamableHTTPClientTransport(new URL(url),{requestInit:{headers}}))
 const result=await client.callTool({name:'get_finding',arguments:{project_id,finding_id:row.id}})
 assert.equal(result.structuredContent.content,'fictional DSH material')
}finally{await client.close()}
console.log('DSH Cordis sessions and JS SDK passed')
