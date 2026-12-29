import type { CatalogVisual } from "@performetre/api-client";
import { useEffect, useRef, useState } from "react";
import { StyleSheet, View } from "react-native";
import { WebView } from "react-native-webview";

/**
 * Üç boyutlu sporcu: web'deki sahne oynatıcısı (`/<dil>/figure`) kart içinde açılır. Sahneyi uygulama verir; oturum jetonu
 * ve sporcu bilgisi verilmez. Çizim hazır olana dek görünmez, altındaki düz çizim görünür; olmazsa o kalır.
 */
export function FigureView({ url, origin, title, stage, animated, run, onEnd, onFail }: {
  url: string; origin: string; title: string; stage: NonNullable<CatalogVisual["stage"]>; animated: boolean; run: number; onEnd: () => void; onFail: () => void;
}) {
  const view = useRef<WebView<object>>(null);
  const [ready, setReady] = useState(false);
  const [shown, setShown] = useState(false);
  const ours = (u: string) => u.startsWith(`${origin}/`);
  useEffect(() => {
    // `<` kaçışlı: veri sayfada yalnız veri olarak kalır.
    if (ready) view.current?.injectJavaScript(`window.performetreFigure&&window.performetreFigure(${JSON.stringify({ stage, animated, run }).replace(/</g, "\\u003c").replace(/\u2028/g, "\\u2028").replace(/\u2029/g, "\\u2029")});true;`);
  }, [ready, stage, animated, run]);
  return (
    <View style={[StyleSheet.absoluteFill, { opacity: shown ? 1 : 0 }]} pointerEvents="none">
      <WebView<object>
        ref={view} source={{ uri: url }} originWhitelist={[origin]} onShouldStartLoadWithRequest={(r) => ours(r.url)}
        onMessage={(e) => {
          if (!ours(e.nativeEvent.url)) return;
          const type = /^\{"type":"figure-(ready|shown|ended|failed)"\}$/.exec(e.nativeEvent.data)?.[1];
          if (type === "ready") setReady(true);
          else if (type === "shown") setShown(true);
          else if (type === "ended") onEnd();
          else if (type === "failed") onFail();
        }}
        onError={onFail} onHttpError={(e) => { if (e.nativeEvent.url.split("?")[0] === url.split("?")[0]) onFail(); }} onRenderProcessGone={onFail} onContentProcessDidTerminate={onFail}
        allowFileAccess={false} geolocationEnabled={false} setSupportMultipleWindows={false} thirdPartyCookiesEnabled={false} scrollEnabled={false}
        accessibilityLabel={title} style={{ flex: 1, backgroundColor: "transparent" }}
      />
    </View>
  );
}
