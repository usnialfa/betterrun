import { useCallback, useEffect, useState } from "react";
import {
  ActivityIndicator,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { useRouter } from "expo-router";

import { api, InsightItem, TodayDashboard } from "@/api/client";
import { formatDistanceKm, formatPace, formatSleepHours } from "@/utils/format";

const SEVERITY_COLORS: Record<InsightItem["severity"], string> = {
  positive: "#22C55E",
  info: "#38BDF8",
  caution: "#F59E0B",
  alert: "#EF4444",
};

export default function TodayScreen() {
  const router = useRouter();
  const [data, setData] = useState<TodayDashboard | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setError(null);
      const res = await api.getTodayDashboard();
      setData(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Gagal terhubung ke backend");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  if (loading) {
    return (
      <View style={styles.center}>
        <ActivityIndicator size="large" color="#38BDF8" />
      </View>
    );
  }

  const h = data?.health;
  const tl = data?.training_load;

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
      {error && (
        <View style={styles.errorBox}>
          <Text style={styles.errorText}>{error}</Text>
          <Text style={styles.mutedText}>Pastikan FastAPI backend berjalan & EXPO_PUBLIC_API_URL benar.</Text>
        </View>
      )}

      {/* Hero Readiness Card */}
      <View style={styles.heroCard}>
        <View>
          <Text style={styles.label}>READINESS INDEX</Text>
          <Text style={styles.heroScore}>{tl?.readiness_index ?? h?.training_readiness ?? "--"}</Text>
          <Text style={styles.mutedText}>
            Status: {h?.training_status ?? "Menunggu data"} · {data?.as_of_date ?? ""}
          </Text>
        </View>
        <View style={styles.heroRight}>
          <Text style={styles.smallStat}>CTL {tl?.ctl?.toFixed(1) ?? "--"}</Text>
          <Text style={styles.smallStat}>ATL {tl?.atl?.toFixed(1) ?? "--"}</Text>
          <Text style={styles.smallStat}>ACWR {tl?.acwr?.toFixed(2) ?? "--"}</Text>
        </View>
      </View>

      {/* Insights Section */}
      <Text style={styles.sectionTitle}>Daily Insights</Text>
      {data?.insights?.length ? (
        data.insights.map((ins) => (
          <View
            key={ins.id}
            style={[styles.insightCard, { borderLeftColor: SEVERITY_COLORS[ins.severity] || "#38BDF8" }]}
          >
            <Text style={styles.insightTitle}>{ins.title}</Text>
            <Text style={styles.insightSummary}>{ins.summary}</Text>
            <Text style={styles.insightRec}>Saran: {ins.recommendation}</Text>
          </View>
        ))
      ) : (
        <View style={styles.card}>
          <Text style={styles.mutedText}>Belum ada insight. Jalankan sync atau seed demo data.</Text>
        </View>
      )}

      {/* Comprehensive Daily Health Metrics */}
      <Text style={styles.sectionTitle}>Daily Health Metrics</Text>
      <View style={styles.grid}>
        <MetricTile label="HRV Semalam" value={h?.hrv_overnight_ms ? `${h.hrv_overnight_ms} ms` : "--"} sub={h?.hrv_status ?? ""} />
        <MetricTile label="Resting HR" value={h?.resting_hr ? `${h.resting_hr} bpm` : "--"} sub={`Min ${h?.min_hr ?? "-"} / Max ${h?.max_hr ?? "-"}`} />
        <MetricTile label="Tidur" value={formatSleepHours(h?.sleep_duration_sec)} sub={`Score ${h?.sleep_score ?? "--"}`} />
        <MetricTile label="Body Battery" value={h?.body_battery_highest ? `${h.body_battery_highest}` : "--"} sub={`+${h?.body_battery_charged ?? 0} / -${h?.body_battery_drained ?? 0}`} />
        <MetricTile label="Stress Avg" value={h?.stress_avg ? `${h.stress_avg}` : "--"} sub={`Max ${h?.stress_max ?? "--"}`} />
        <MetricTile label="VO2max" value={h?.vo2max ? `${h.vo2max}` : "--"} sub="mL/kg/min" />
        <MetricTile label="Steps" value={h?.steps ? h.steps.toLocaleString() : "--"} sub={`Floors ${h?.floors_climbed ?? 0}`} />
        <MetricTile label="SpO2 / Resp" value={h?.avg_spo2 ? `${h.avg_spo2}%` : "--"} sub={h?.avg_respiration_rpm ? `${h.avg_respiration_rpm} brpm` : ""} />
        <MetricTile label="Active Cal" value={h?.active_calories ? `${h.active_calories} kcal` : "--"} sub={`BMR ${h?.bmr_calories ?? "--"}`} />
        <MetricTile
          label="Intensity Min"
          value={
            h?.moderate_intensity_min != null || h?.vigorous_intensity_min != null
              ? `${(h?.moderate_intensity_min ?? 0) + (h?.vigorous_intensity_min ?? 0) * 2}m`
              : "--"
          }
          sub={`Mod ${h?.moderate_intensity_min ?? 0} / Vig ${h?.vigorous_intensity_min ?? 0}`}
        />
      </View>

      {/* Latest Activity Snapshot */}
      <Text style={styles.sectionTitle}>Aktivitas Terbaru</Text>
      {data?.recent_activities?.slice(0, 3).map((act) => (
        <Pressable
          key={act.id}
          style={({ pressed }) => [styles.activityRow, pressed && { opacity: 0.78 }]}
          onPress={() => router.push(`/activity/${act.id}`)}
        >
          <View style={{ flex: 1 }}>
            <Text style={styles.actTitle}>{act.name}</Text>
            <Text style={styles.mutedText}>
              {formatDistanceKm(act.distance_m)} · {formatPace(act.avg_pace_sec_km)} · HR {act.avg_hr?.toFixed(0) ?? "--"}
            </Text>
          </View>
          <Text style={styles.sourceBadge}>{act.primary_source.toUpperCase()}</Text>
        </Pressable>
      ))}
    </ScrollView>
  );
}

function MetricTile({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <View style={styles.tile}>
      <Text style={styles.tileLabel}>{label}</Text>
      <Text style={styles.tileValue}>{value}</Text>
      {!!sub && <Text style={styles.tileSub}>{sub}</Text>}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#0B0F17" },
  content: { padding: 16, paddingBottom: 40, gap: 12 },
  center: { flex: 1, justifyContent: "center", alignItems: "center", backgroundColor: "#0B0F17" },
  heroCard: {
    backgroundColor: "#111827",
    borderRadius: 16,
    padding: 18,
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    borderWidth: 1,
    borderColor: "#1F2937",
  },
  label: { color: "#38BDF8", fontSize: 11, fontWeight: "700", letterSpacing: 1 },
  heroScore: { color: "#F8FAFC", fontSize: 44, fontWeight: "800", marginVertical: 2 },
  heroRight: { alignItems: "flex-end", gap: 4 },
  smallStat: { color: "#CBD5E1", fontSize: 13, fontWeight: "600" },
  sectionTitle: { color: "#F8FAFC", fontSize: 17, fontWeight: "700", marginTop: 8 },
  card: { backgroundColor: "#111827", borderRadius: 12, padding: 14, borderWidth: 1, borderColor: "#1F2937" },
  insightCard: {
    backgroundColor: "#111827",
    borderRadius: 12,
    padding: 14,
    borderLeftWidth: 4,
    gap: 4,
  },
  insightTitle: { color: "#F8FAFC", fontSize: 15, fontWeight: "700" },
  insightSummary: { color: "#CBD5E1", fontSize: 13, lineHeight: 19 },
  insightRec: { color: "#38BDF8", fontSize: 12, marginTop: 4, fontWeight: "600" },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: 10 },
  tile: {
    width: "48.3%",
    backgroundColor: "#111827",
    borderRadius: 12,
    padding: 12,
    borderWidth: 1,
    borderColor: "#1F2937",
  },
  tileLabel: { color: "#94A3B8", fontSize: 12 },
  tileValue: { color: "#F8FAFC", fontSize: 20, fontWeight: "700", marginTop: 4 },
  tileSub: { color: "#64748B", fontSize: 11, marginTop: 2 },
  activityRow: {
    backgroundColor: "#111827",
    borderRadius: 12,
    padding: 14,
    flexDirection: "row",
    alignItems: "center",
    borderWidth: 1,
    borderColor: "#1F2937",
  },
  actTitle: { color: "#F8FAFC", fontSize: 15, fontWeight: "600" },
  sourceBadge: {
    color: "#38BDF8",
    fontSize: 10,
    fontWeight: "700",
    backgroundColor: "#0C4A6E",
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 6,
    overflow: "hidden",
  },
  errorBox: { backgroundColor: "#450A0A", padding: 12, borderRadius: 10, gap: 4 },
  errorText: { color: "#FCA5A5", fontWeight: "600" },
  mutedText: { color: "#94A3B8", fontSize: 12 },
});
