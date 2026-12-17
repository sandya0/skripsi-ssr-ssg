import https from 'node:https';
import http2 from 'node:http2';
const BASE='https://skripsi-ssr-ssrg.vercel.app';
const HDR={accept:'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8','accept-encoding':'br, gzip','sec-fetch-dest':'document','sec-fetch-mode':'navigate','user-agent':'skripsi-cek-103/1.0 (penelitian SSR vs SSG)'};
function h1(p){return new Promise(ok=>{const t0=performance.now();const info=[];const r=https.get(BASE+p,{agent:false,headers:HDR},res=>{const t=performance.now()-t0;res.resume();res.on('end',()=>ok({p,proto:'h1',info,final:+t.toFixed(1),status:res.statusCode,cache:res.headers['x-vercel-cache']}))});r.on('information',i=>info.push({status:i.statusCode,t:+(performance.now()-t0).toFixed(1),link:i.headers.link}));});}
function h2(sesi,p){return new Promise(ok=>{const t0=performance.now();const info=[];const s=sesi.request({':path':p,...HDR});s.on('headers',h=>info.push({t:+(performance.now()-t0).toFixed(1),h}));s.on('response',h=>{const t=performance.now()-t0;s.resume();s.on('end',()=>ok({p,proto:'h2',info,final:+t.toFixed(1),status:h[':status'],cache:h['x-vercel-cache']}))});});}
const sesi=http2.connect(BASE);
for(let i=0;i<1;i++) for(const p of ['/ssr/produk-001','/ssg/produk-001']){console.log(JSON.stringify(await h1(p)));console.log(JSON.stringify(await h2(sesi,p)));}
sesi.close();
