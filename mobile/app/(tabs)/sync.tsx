import { useCallback, useEffect, useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Keyboard,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import * as WebBrowser from "expo-web-browser";

import { api, API_BASE, ProviderStatus } from "@/api/client";

export default function SyncScreen() {
  const [statuses, setStatuses] = useState<ProviderStatus[]>([]);
  const [garminKey, setGarminKey] = useState("");
  const [busy, setBusy] = useState(false);

  const loadStatus = useCallback(async () => {
    try {
      const res = await api.getSyncStatus();
      setStatuses(res);
    } catch {
      // ignore if backend offline
    }
  }, []);

  useEffect(() => {
    loadStatus();
  }, [loadStatus]);

  const handleSaveGarmin = async () => {
    Keyboard.dismiss();
    if (!garminKey.trim()) {
      Alert.alert("Key Kosong", "Masukkan Garmin Personal API Key terlebih dahulu.");
      return;
    }
    setBusy(true);
    try {
      await api.saveGarminKey(garminKey.trim());
      setGarminKey("");
      Alert.alert("Berhasil", "Garmin Personal API Key tersimpan.");
      await loadStatus();
    } catch (e) {
      Alert.alert("Gagal Menyimpan", e instanceof Error ? e.message : "Tidak dapat terhubung ke backend");
    } finally {
      setBusy(false);
    }
  };

  const handleConnectStrava = async () => {
    try {
      const { authorize_url } = await api.getStravaAuthUrl();
      await WebBrowser.openBrowserAsync(authorize_url);
      await loadStatus();
    } catch (e) {
      Alert.alert("Strava OAuth", e instanceof Error ? e.message : "Pastikan STRAVA_CLIENT_ID sudah diisi di backend .env");
    }
  };

  const handleSyncNow = async () => {
    setBusy(true);
    try {
      await api.syncNow();
      Alert.alert("Sync Selesai", "Data recent Garmin & Strava serta insights telah diperbarui.");
      await loadStatus();
    } catch (e) {
      Alert.alert("Gagal Sync", e instanceof Error ? e.message : "Error");
    } finally {
      setBusy(false);
    }
  };

  const handleBackfill = async (days: number) => {
    setBusy(true);
    try {
      const res = await api.triggerBackfill("all", days);
      Alert.alert("Historical Backfill", res.message);
    } catch (e) {
      Alert.alert("Gagal", e instanceof Error ? e.message : "Error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <ScrollView
      style={styles.container}
      contentContainerStyle={styles.content}
      keyboardShouldPersistTaps="handled"
    >
      <View style={styles.card}>
        <Text style={styles.muted}>Backend API: {API_BASE}</Text>
        {busy && <ActivityIndicator size="small" color="#38BDF8" />}
      </View>

      <Text style={styles.sectionTitle}>Status Koneksi</Text>
      {statuses.map((s) => (
        <View key={s.provider} style={styles.card}>
          <View style={styles.row}>
            <Text style={styles.providerName}>{s.provider.toUpperCase()}</Text>
            <Text style={[styles.pill, { color: s.is_connected ? "#22C55E" : "#F59E0B" }]}>
              {s.is_connected ? "CONNECTED" : "NOT CONNECTED"}
            </Text>
          </View>
          <Text style={styles.muted}>
            Last sync: {s.last_synced_at ? new Date(s.last_synced_at).toLocaleString() : "Belum pernah"}
          </Text>
          {!!s.last_error && <Text style={styles.errorText}>{s.last_error}</Text>}
        </View>
      ))}

      <Text style={styles.sectionTitle}>Garmin Personal API</Text>
      <View style={styles.card}>
        <TextInput
          style={styles.input}
          placeholder="Tempel Garmin Personal API Key"
          placeholderTextColor="#64748B"
          secureTextEntry
          value={garminKey}
          onChangeText={setGarminKey}
        />
        <Pressable style={styles.button} onPress={handleSaveGarmin} disabled={busy}>
          <Text style={styles.buttonText}>Simpan Garmin Key</Text>
        </Pressable>
      </View>

      <Text style={styles.sectionTitle}>Strava OAuth</Text>
      <Pressable style={[styles.button, { backgroundColor: "#FC4C02" }]} onPress={handleConnectStrava} disabled={busy}>
        <Text style={styles.buttonText}>Hubungkan Akun Strava</Text>
      </Pressable>

      <Text style={styles.sectionTitle}>Sinkronisasi Data</Text>
      <Pressable style={styles.button} onPress={handleSyncNow} disabled={busy}>
        <Text style={styles.buttonText}>Sync Recent Sekarang (7 Hari)</Text>
      </Pressable>

      <View style={styles.row}>
        <Pressable style={[styles.secondaryBtn, { flex: 1 }]} onPress={() => handleBackfill(30)} disabled={busy}>
          <Text style={styles.secondaryText}>Backfill 30H</Text>
        </Pressable>
        <Pressable style={[styles.secondaryBtn, { flex: 1 }]} onPress={() => handleBackfill(90)} disabled={busy}>
          <Text style={styles.secondaryText}>Backfill 90H</Text>
        </Pressable>
        <Pressable style={[styles.secondaryBtn, { flex: 1 }]} onPress={() => handleBackfill(365)} disabled={busy}>
          <Text style={styles.secondaryText}>Backfill 1Th</Text>
        </Pressable>
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#0B0F17" },
  content: { padding: 16, gap: 12, paddingBottom: 40 },
  sectionTitle: { color: "#F8FAFC", fontSize: 16, fontWeight: "700", marginTop: 8 },
  card: {
    backgroundColor: "#111827",
    borderRadius: 12,
    padding: 14,
    borderWidth: 1,
    borderColor: "#1F2937",
    gap: 8,
  },
  row: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: 8 },
  providerName: { color: "#F8FAFC", fontSize: 15, fontWeight: "700" },
  pill: { fontSize: 12, fontWeight: "700" },
  muted: { color: "#94A3B8", fontSize: 12 },
  errorText: { color: "#FCA5A5", fontSize: 12 },
  input: {
    backgroundColor: "#0B0F17",
    color: "#F8FAFC",
    borderRadius: 8,
    padding: 12,
    borderWidth: 1,
    borderColor: "#334155",
  },
  button: {
    backgroundColor: "#0284C7",
    borderRadius: 10,
    padding: 14,
    alignItems: "center",
  },
  buttonText: { color: "#F8FAFC", fontWeight: "700", fontSize: 14 },
  secondaryBtn: {
    backgroundColor: "#1E293B",
    borderRadius: 10,
    padding: 12,
    alignItems: "center",
    borderWidth: 1,
    borderColor: "#334155",
  },
  secondaryText: { color: "#E2E8F0", fontWeight: "600", fontSize: 13 },
});
