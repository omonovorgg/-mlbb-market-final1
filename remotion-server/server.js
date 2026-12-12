import express from "express";
import os from "node:os";
import path from "node:path";
import fs from "node:fs/promises";
import {bundle} from "@remotion/bundler";
import {selectComposition,renderMedia} from "@remotion/renderer";
const app=express(); app.use(express.json({limit:"2mb"}));
const PORT=process.env.PORT||10000, OUT=process.env.RENDER_DIR||os.tmpdir();
let serveUrlPromise,rendering=false;
app.get("/",(_q,s)=>s.json({ok:true,service:"Remotion Render API",endpoints:["GET /health","GET /status","POST /render"]}));
app.get("/health",(_q,s)=>s.json({ok:true,service:"remotion-render-server"}));
app.get("/status",(_q,s)=>s.json({ok:true,rendering,chrome:process.env.PUPPETEER_EXECUTABLE_PATH||"/usr/bin/chromium"}));
app.post("/render",async(q,s)=>{
 if(rendering)return s.status(409).json({ok:false,error:"A render is already running"});
 const {title,subtitle,background,width=1080,height=1920,fps=30,durationInFrames=150}=q.body||{};
 if(!Number.isInteger(width)||!Number.isInteger(height)||!Number.isInteger(fps)||!Number.isInteger(durationInFrames)||width<16||height<16||width>1920||height>1920||fps<1||fps>60||durationInFrames<1||durationInFrames>1800)return s.status(400).json({ok:false,error:"Invalid settings. Max duration 60 seconds."});
 rendering=true; const started=Date.now(),file=`remotion-${Date.now()}.mp4`,outputLocation=path.join(OUT,file);
 try{
  serveUrlPromise ||= bundle({entryPoint:path.join(process.cwd(),"src/index.jsx")});
  const serveUrl=await serveUrlPromise,inputProps={title,subtitle,background};
  const composition=await selectComposition({serveUrl,id:"Main",inputProps});
  await renderMedia({composition:{...composition,width,height,fps,durationInFrames},serveUrl,codec:"h264",outputLocation,inputProps,chromiumOptions:{executablePath:process.env.PUPPETEER_EXECUTABLE_PATH||"/usr/bin/chromium",args:["--no-sandbox","--disable-setuid-sandbox"]}});
  s.download(outputLocation,file,async()=>fs.rm(outputLocation,{force:true}).catch(()=>{}));
 }catch(e){console.error(e);if(!s.headersSent)s.status(500).json({ok:false,error:e?.message||"Render failed"});await fs.rm(outputLocation,{force:true}).catch(()=>{});}
 finally{rendering=false;console.log("Render ms:",Date.now()-started);}
});
app.listen(PORT,"0.0.0.0",()=>console.log("Remotion API listening on "+PORT));
