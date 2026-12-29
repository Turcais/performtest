/** Tarayıcı önizlemesinde sayfa yalnız gösterilir; sonuç iletisi uygulamanın WebView'ine özgüdür. */
export function CameraView({ url, title }: { url: string; origin: string; title: string; background: string; onResult: (raw: string) => void; onFail: () => void }) {
  return <iframe src={url} title={title} allow="camera" style={{ flex: 1, border: 0 }} />;
}
