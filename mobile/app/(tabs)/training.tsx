import { useCallback, useEffect, useState } from "react";
import { FlatList, Pressable, RefreshControl, StyleSheet, Text, View } from "react-native";
import { useRouter } from "expo-router";
import { Ionicons } from "@expo/vector-icons";

import { Activity, api } from "@/api/client";
import { formatDistanceKm, formatDuration, formatPace } from "@/utils/format";

export default function TrainingScreen() {
  const router = useRouter();
  const [activities, setActivities] = useState<Activity[]>([]);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try {
      const rows = await api.getActivities(50);
      setActivities(rows);
    } finally {
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <FlatList
      style={styles.container}
      contentContainerStyle={styles.content}
      data={activities}
      keyExtractor={(item) => String(item.id)}
      refreshControl={
        <RefreshControl
          refreshing={refreshing}
          onRefresh={() => {
            setRefreshing(true);
            load();
          }}
          tintColor="#38BDF8"
        />
      }
      ListEmptyComponent={
        <Text style={styles.emptyText}>Belum ada aktivitas tersinkronisasi.</Text>
      }
      renderItem={({ item }) => (
        <Pressable
          style={({ pressed }) => [styles.card, pressed && { opacity: 0.78 }]}
          onPress={() => router.push(`/activity/${item.id}`)}
        >
          <View style={styles.rowHeader}>
            <Text style={styles.title}>{item.name}</Text>
            <Text style={styles.badge}>{item.primary_source.toUpperCase()}</Text>
            <Ionicons name="chevron-forward" size={16} color="#64748B" style={{ marginLeft: 4 }} />
          </View>
          <Text style={styles.dateText}>{new Date(item.start_time).toLocaleString()}</Text>

          <View style={styles.metricsRow}>
            <Stat label="Jarak" value={formatDistanceKm(item.distance_m)} />
            <Stat label="Durasi" value={formatDuration(item.duration_sec)} />
            <Stat label="Pace" value={formatPace(item.avg_pace_sec_km)} />
            <Stat label="Avg HR" value={item.avg_hr ? `${Math.round(item.avg_hr)} bpm` : "--"} />
          </View>

          <View style={styles.metricsRow}>
            <Stat label="Cadence" value={item.avg_cadence ? `${Math.round(item.avg_cadence)} spm` : "--"} />
            <Stat label="Power" value={item.avg_power_w ? `${Math.round(item.avg_power_w)} W` : "--"} />
            <Stat label="Load" value={item.training_load ? `${item.training_load.toFixed(0)}` : "--"} />
            <Stat label="Aer TE" value={item.training_effect_aerobic ? `${item.training_effect_aerobic.toFixed(1)}` : "--"} />
          </View>
        </Pressable>
      )}
    />
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <View style={{ flex: 1 }}>
      <Text style={styles.statLabel}>{label}</Text>
      <Text style={styles.statValue}>{value}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#0B0F17" },
  content: { padding: 16, gap: 12 },
  card: {
    backgroundColor: "#111827",
    borderRadius: 14,
    padding: 14,
    borderWidth: 1,
    borderColor: "#1F2937",
    gap: 8,
  },
  rowHeader: { flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
  title: { color: "#F8FAFC", fontSize: 16, fontWeight: "700", flex: 1, marginRight: 8 },
  badge: {
    color: "#38BDF8",
    fontSize: 10,
    fontWeight: "700",
    backgroundColor: "#0C4A6E",
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 6,
    overflow: "hidden",
  },
  dateText: { color: "#94A3B8", fontSize: 12 },
  metricsRow: { flexDirection: "row", gap: 8, marginTop: 4 },
  statLabel: { color: "#64748B", fontSize: 11 },
  statValue: { color: "#E2E8F0", fontSize: 13, fontWeight: "600", marginTop: 2 },
  emptyText: { color: "#94A3B8", textAlign: "center", marginTop: 40 },
});
