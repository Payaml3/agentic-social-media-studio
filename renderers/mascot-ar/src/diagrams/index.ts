// Diagrams a scene can name. Add one file per diagram and register it here.
import React from "react";
import { Panes } from "./Panes";
import { Repeats } from "./Repeats";

export const DIAGRAMS: Record<string, React.FC<any>> = { panes: Panes, repeats: Repeats };
