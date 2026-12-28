import { ApiError } from "@performetre/api-client";
import { Directory, File, Paths } from "expo-file-system";
import * as Sharing from "expo-sharing";
import { API_URL, authHeader } from "./api";

const folder = () => new Directory(Paths.cache, "reports");

/** İndirilen raporlar telefonda kalmaz: her yeni indirmede, çıkışta ve açılışta silinir. */
export function clearReports(): void {
  try {
    const d = folder();
    if (d.exists) d.delete();
  } catch {
    // önbellek klasörünü sistem de silebilir
  }
}

/** PDF'i oturum başlığıyla indirir ve telefonun paylaşım penceresini açar (WhatsApp, e-posta, dosyalar…). */
export async function sharePdf(path: string, filename: string, title: string): Promise<void> {
  clearReports();
  const dir = folder();
  dir.create({ intermediates: true, idempotent: true });
  let file: File;
  try {
    file = await File.downloadFileAsync(`${API_URL}${path}`, new File(dir, filename), { headers: { ...authHeader(), Accept: "application/pdf" }, idempotent: true });
  } catch (e) {
    throw new ApiError(500, "reports.pdf_failed", e instanceof Error ? e.message : "indirilemedi");
  }
  await Sharing.shareAsync(file.uri, { mimeType: "application/pdf", UTI: "com.adobe.pdf", dialogTitle: title });
}
