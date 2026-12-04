"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { Toaster } from "sonner";

export function Providers({ children, dir }: { children: ReactNode; dir: "ltr" | "rtl" }) {
  const [client] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: { staleTime: 30_000, retry: 1, refetchOnWindowFocus: false },
          mutations: { retry: 0 },
        },
      }),
  );
  return (
    <QueryClientProvider client={client}>
      {children}
      <Toaster
        dir={dir}
        position={dir === "rtl" ? "bottom-left" : "bottom-right"}
        toastOptions={{
          classNames: {
            toast: "!rounded-xl !border !border-border !bg-raised !text-fg !shadow-lg !text-sm !font-sans",
            description: "!text-muted",
          },
        }}
      />
    </QueryClientProvider>
  );
}
