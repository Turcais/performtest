import { onlineManager } from "@tanstack/react-query";
import { useSyncExternalStore } from "react";

export const useOnline = () => useSyncExternalStore((fn) => onlineManager.subscribe(fn), () => onlineManager.isOnline());
