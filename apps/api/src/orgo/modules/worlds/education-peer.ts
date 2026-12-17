/** Local qualification only. No public HTTP headers, no standalone write authority.
 * The operator provisions the frozen Worlds store and a dedicated mTLS peer first.
 */
import { createServer } from 'node:https';
import { readFileSync } from 'node:fs';
import { TLSSocket } from 'node:tls';
import { z } from 'zod';
import type { WorldsService } from './worlds.service';

const query = z.object({
  organizationId:z.string().uuid(), worldId:z.string().uuid(), releaseId:z.string().uuid(),
  actorUserId:z.string().uuid(), participantIds:z.array(z.string().uuid()).max(40),
  teacher:z.boolean(), nonce:z.string().uuid(),
}).strict();
const env = (key:string) => { const v=process.env[key]; if(!v) throw Error('Missing '+key); return v; };
export async function startEducationPeer(worlds:WorldsService) {
  const port=Number(env('ORGO_EDU_PEER_PORT'));
  const fingerprint=env('ORGO_EDU_CLIENT_FINGERPRINT').toUpperCase();
  if(!Number.isInteger(port)||port<1024||port>65535||!/^([0-9A-F]{2}:){31}[0-9A-F]{2}$/.test(fingerprint)) throw Error('Invalid education peer configuration');
  const server=createServer({
    key:readFileSync(env('ORGO_EDU_PEER_KEY')), cert:readFileSync(env('ORGO_EDU_PEER_CERT')),
    ca:readFileSync(env('ORGO_EDU_PEER_CA')), requestCert:true, rejectUnauthorized:true, minVersion:'TLSv1.3',
  }, async (req,res)=>{
    res.setHeader('Cache-Control','no-store');res.setHeader('Content-Type','application/json');
    const deny=()=>{res.statusCode=403;res.end(JSON.stringify({ok:false}));};
    const socket=req.socket as TLSSocket;
    if(!socket.authorized||socket.getPeerCertificate().fingerprint256!==fingerprint||
      req.method!=='POST'||req.url!=='/education/scope') {deny();return;}
    try {
      let size=0;const chunks:Buffer[]=[];
      for await(const chunk of req){size+=chunk.length;if(size>8192){req.destroy();return;}chunks.push(Buffer.from(chunk));}
      const q=query.parse(JSON.parse(Buffer.concat(chunks).toString('utf8')));
      const check=(actorUserId:string, teacher=false)=>{
        const scoped=worlds.readTandemEducationScopeInternal({...q,actorUserId});
        return !!scoped && scoped.worldStatus==='active'&&scoped.releaseStatus==='current'&&
          scoped.currentReleaseId===q.releaseId&&scoped.membership?.active===true&&
          (teacher?['owner','maintainer'].includes(scoped.membership.role):['owner','maintainer','member'].includes(scoped.membership.role));
      };
      if(!check(q.actorUserId,q.teacher)||!q.participantIds.every(id=>check(id))){deny();return;}
      res.end(JSON.stringify({ok:true,nonce:q.nonce,organizationId:q.organizationId,worldId:q.worldId,releaseId:q.releaseId}));
    }catch{deny();}
  });
  server.requestTimeout=4000;server.headersTimeout=3000;
  await new Promise<void>((resolve,reject)=>{server.once('error',reject);server.listen(port,'127.0.0.1',resolve);});
  return server;
}
