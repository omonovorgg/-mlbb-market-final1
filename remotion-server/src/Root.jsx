import React from "react";
import {Composition} from "remotion";
import {Video} from "./Video.jsx";
export const RemotionRoot=()=> <Composition id="Main" component={Video} durationInFrames={150} fps={30} width={1080} height={1920} defaultProps={{title:"Hello from Remotion",subtitle:"Your render server is ready",background:"#101827"}} />;
