import React from 'react';
import {Composition} from 'remotion';
import {MLBBExplainer} from './MLBBExplainer';

export const RemotionRoot = () => (
  <Composition
    id="MLBBExplainer"
    component={MLBBExplainer}
    durationInFrames={2340}
    fps={30}
    width={2160}
    height={3840}
    defaultProps={{}}
  />
);
