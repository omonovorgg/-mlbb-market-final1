import React from "react";
import {AbsoluteFill, interpolate, useCurrentFrame} from "remotion";
export const Video = ({title="Hello from Remotion",subtitle="Render server is online",background="#101827"}) => {
 const frame=useCurrentFrame();
 const opacity=interpolate(frame,[0,18],[0,1],{extrapolateRight:"clamp"});
 const y=interpolate(frame,[0,24],[45,0],{extrapolateRight:"clamp"});
 return <AbsoluteFill style={{background,color:"white",justifyContent:"center",alignItems:"center",fontFamily:"Arial,sans-serif",padding:80}}>
  <div style={{opacity,transform:`translateY(${y}px)`,textAlign:"center"}}>
   <div style={{fontSize:76,fontWeight:800,lineHeight:1.12}}>{title}</div>
   <div style={{fontSize:32,marginTop:28,color:"#a8b4c7"}}>{subtitle}</div>
  </div>
  <div style={{position:"absolute",bottom:36,fontSize:18,color:"#77849a"}}>POWERED BY REMOTION</div>
 </AbsoluteFill>;
};
