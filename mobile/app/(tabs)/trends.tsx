import { useCallback, useEffect, useState } from "react";
import { RefreshControl, ScrollView, StyleSheet, Text, View } from "react-native";

import { api, TrainingLoadPoint } from "@/api/client";

export default function TrendsScreen() {
  const [points, setPoints] = useState<TrainingLoadPoint[]>([]);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try {
      const res = await api.getLoadTrends(30);
      setPoints(res);
    } finally {
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const latest = points[points.length - 1];
  const recent14 = points.slice(-14);
  const maxLoad = Math.max(10, ...recent14.map((p) => p.daily_load));

  return (
    <ScrollView
      style={styles.container}
      contentContainerStyle={styles.content}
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
    >
      <Text style={styles.sectionTitle}>Fitness · Fatigue · Form</Text>
      <View style={styles.row}>
        <SummaryCard label="CTL (Fitness)" value={latest ? latest.ctl.toFixed(1) : "--"} color="#38BDF8" />
        <SummaryCard label="ATL (Fatigue)" value={latest ? latest.atl.toFixed(1) : "--"} color="#F59E0B" />
        <SummaryCard label="TSB (Form)" value={latest ? `${latest.tsb >= 0 ? "+" : ""}${latest.tsb.toFixed(1)}` : "--"} color="#22C55E" />
      </View>

      <View style={styles.row}>
        <SummaryCard label="ACWR" value={latest?.acwr ? latest.acwr.toFixed(2) : "--"} color="#A78BFA" />
        <SummaryCard label="Volume 7H" value={latest ? `${latest.weekly_volume_km.toFixed(1)} km` : "--"} color="#38BDF8" />
        <SummaryCard
          label="HRV 7d / 28d"
          value={latest?.hrv_7d_avg ? `${latest.hrv_7d_avg.toFixed(0)} / ${latest.hrv_28d_avg?.toFixed(0) ?? "-"}` : "--"}
          color="#34D399"
        />
      </View>

      <Text style={styles.sectionTitle}>Beban Latihan 14 Hari Terakhir</Text>
      <View style={styles.chartCard}>
        <View style={styles.barsRow}>
          {recent14.map((p) => {
            const heightPct = Math.max(4, Math.round((p.daily_load / maxLoad) * 100));
            return (
              <View key={p.metric_date} style={styles.barWrap}>
                <View style={[styles.bar, { height: `${heightPct}%` }]} />
                <Text style={styles.barLabel}>{p.metric_date.slice(8)}</Text>
              </View>
            );
          })}
        </View>
      </View>
    </ScrollView>
  );
}

function SummaryCard({ label, value, color }: { label: string; value: string; color: string }) {
  return (
    <View style={styles.card}>
      <Text style={styles.cardLabel}>{label}</Text>
      <Text style={[styles.cardValue, { color }]}>{value}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#0B0F17" },
  content: { padding: 16, gap: 12 },
  sectionTitle: { color: "#F8FAFC", fontSize: 17, fontWeight: "700", marginTop: 4 },
  row: { flexDirection: "row", gap: 10 },
  card: {
    flex: 1,
    backgroundColor: "#111827",
    borderRadius: 12,
    padding: 12,
    borderWidth: 1,
    borderColor: "#1F2937",
  },
  cardLabel: { color: "#94A3B8", fontSize: 11 },
  cardValue: { fontSize: 19, fontWeight: "700", marginTop: 4 },
  chartCard: {
    backgroundColor: "#111827",
    borderRadius: 14,
    padding: 16,
    height: 200,
    borderWidth: 1,
    borderColor: "#1F2937",
  },
  barsRow: { flex: 1, flexDirection: "row", alignItems: "flex-end", gap: 6 },
  barWrap: { flex: 1, height: "100%", justifyContent: "flex-end", alignItems: "center", gap: 4 },
  bar: { width: "75%", backgroundColor: "#38BDF8", borderRadius: 4 },
  barLabel: { color: "#64748B", fontSize: 10 },
});
