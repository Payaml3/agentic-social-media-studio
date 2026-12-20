import React from "react";
import { Composition } from "remotion";
import { MascotAR, Props } from "./MascotAR";

const empty: Props = { id: "", brandName: "Brand", palette: {}, fps: 30, duration: 3, words: [], amp: [], scenes: [{ kind: "end", at: 0 }], poses: {}, mix: "", posePrefix: "" };

export const Root: React.FC = () => (
  <Composition id="MascotAR" component={MascotAR} width={1080} height={1920} fps={30} durationInFrames={90} defaultProps={empty}
    calculateMetadata={({ props }) => ({ durationInFrames: Math.max(30, Math.round(props.duration * props.fps)), fps: props.fps })} />
);
