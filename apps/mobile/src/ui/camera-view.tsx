import { WebView } from "react-native-webview";

/**
 * Ölçüm sayfası (web ile aynı ekran). Yalnız kendi sunucumuzun adresi açılır; oturum jetonu ya da sporcu bilgisi verilmez.
 * Android'de kamera iznini WebView, sayfa kamerayı ilk istediğinde sorar.
 */
export function CameraView({ url, origin, title, background, onResult, onFail }: {
  url: string; origin: string; title: string; background: string; onResult: (raw: string) => void; onFail: () => void;
}) {
  const ours = (u: string) => u.startsWith(`${origin}/`);
  return (
    <WebView
      source={{ uri: url }} originWhitelist={[origin]} onShouldStartLoadWithRequest={(r) => ours(r.url)}
      onMessage={(e) => { if (ours(e.nativeEvent.url)) onResult(e.nativeEvent.data); }}
      onError={onFail} onHttpError={(e) => { if (e.nativeEvent.url.split("?")[0] === url.split("?")[0]) onFail(); }} onRenderProcessGone={onFail} onContentProcessDidTerminate={onFail}
      mediaCapturePermissionGrantType="grant" allowsInlineMediaPlayback mediaPlaybackRequiresUserAction={false}
      allowFileAccess={false} geolocationEnabled={false} setSupportMultipleWindows={false} thirdPartyCookiesEnabled={false}
      accessibilityLabel={title} startInLoadingState style={{ flex: 1, backgroundColor: background }}
    />
  );
}
