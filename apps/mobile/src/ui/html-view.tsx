import { WebView } from "react-native-webview";

/**
 * Sunucuda üretilen belge (rapor, test görseli). Betik kapalı, dış adrese gidilemez; belge zaten kendi başınadır.
 */
export function HtmlView({ html, title, background }: { html: string; title: string; background: string }) {
  return (
    <WebView
      source={{ html }} originWhitelist={["about:*"]} javaScriptEnabled={false} domStorageEnabled={false} allowFileAccess={false}
      setSupportMultipleWindows={false} incognito cacheEnabled={false} accessibilityLabel={title} textZoom={100}
      onShouldStartLoadWithRequest={(r) => r.url.startsWith("about:")}
      style={{ flex: 1, backgroundColor: background }}
    />
  );
}
