import { ChevronDown } from "lucide-react";
import { forwardRef, type InputHTMLAttributes, type SelectHTMLAttributes } from "react";
import { cn } from "@/lib/cn";

const fieldBase = [
  "h-11 w-full rounded-md border border-border bg-surface px-3 text-sm text-fg shadow-xs",
  "placeholder:text-subtle transition-[border-color,box-shadow] duration-150",
  "hover:border-border-strong focus-visible:border-primary focus-visible:outline-none",
  "focus-visible:ring-[3px] focus-visible:ring-primary/20",
  "disabled:cursor-not-allowed disabled:bg-sunken disabled:opacity-70",
  "aria-[invalid=true]:border-danger aria-[invalid=true]:focus-visible:ring-danger/20",
].join(" ");

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(function Input(
  { className, ...props },
  ref,
) {
  return <input ref={ref} className={cn(fieldBase, className)} {...props} />;
});

export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement>>(function Select(
  { className, children, ...props },
  ref,
) {
  // Genişlik/yerleşim sınıfları sarmalayıcıya, görünüm sınıfları select'e.
  return (
    <div className={cn("relative", className)}>
      <select ref={ref} className={cn(fieldBase, "cursor-pointer appearance-none pe-10")} {...props}>
        {children}
      </select>
      <ChevronDown
        className="pointer-events-none absolute end-3 top-1/2 size-4 -translate-y-1/2 text-subtle"
        aria-hidden="true"
      />
    </div>
  );
});
