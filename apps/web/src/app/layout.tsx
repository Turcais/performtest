import type { ReactNode } from "react";
import "./globals.css";

// <html> ve <body> dile bağlı olduğu için [locale]/layout.tsx içinde.
export default function RootLayout({ children }: { children: ReactNode }) {
  return children;
}
