/** Yalnız geliştirme önizlemesi. */
export function HtmlView({ html, title, background }: { html: string; title: string; background: string }) {
  return <iframe title={title} sandbox="" srcDoc={html} style={{ flex: 1, border: 0, width: "100%", height: "100%", background }} />;
}
