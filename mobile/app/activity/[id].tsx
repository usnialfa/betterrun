import { useCallback, useEffect, useState } from "react";
import {
  ActivityIndicator,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { useLocalSearchParams, Stack } from "expo-router";

import { ActivityDetail, ActivityInsightPoint, api } from "@/api/client";
import { formatDistanceKm, formatDuration, formatPace } from "@/utils/format";

const STATUS_COLORS: Record<ActivityInsightPoint["status"], string> = {
  positive: "#22C55E",
  info: "#38BDF8",
  caution: "#F59E0B",
  alert: "#EF4444",
};

export default function ActivityDetailScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const [data, setData] = useState<ActivityDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!id) return;
    try {
      setError(null);
      const res = await api.getActivityDetail(id);
      setData(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Gagal memuat detail aktivitas");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [id]);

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

  if (error || !data) {
    return (
      <View style={styles.center}>
        <Text style={styles.errorText}>{error || "Aktivitas tidak ditemukan"}</Text>
      </View>
    );
  }

  const ev = data.evaluation;

  return (
    <>
      <Stack.Screen options={{ title: data.name }} />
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
        {/* Header Summary */}
        <View style={styles.headerCard}>
          <View style={styles.rowBetween}>
            <Text style={styles.sportTag}>{data.sport_type.toUpperCase()}</Text>
            <Text style={styles.sourceBadge}>{data.primary_source.toUpperCase()}</Text>
          </View>
          <Text style={styles.title}>{data.name}</Text>
          <Text style={styles.muted}>{new Date(data.start_time).toLocaleString()}</Text>

          <View style={styles.heroStats}>
            <HeroStat label="Jarak" value={formatDistanceKm(data.distance_m)} />
            <HeroStat label="Durasi" value={formatDuration(data.duration_sec)} />
            <HeroStat label="Avg Pace" value={formatPace(data.avg_pace_sec_km)} />
          </View>
        </View>

        {/* Evaluation Hero */}
        <Text style={styles.sectionTitle}>Evaluasi & Insight Sesi</Text>
        <View style={styles.evalCard}>
          <View style={styles.rowBetween}>
            <Text style={styles.evalType}>{ev.session_type}</Text>
            <Text style={styles.zonePill}>{ev.intensity_zone}</Text>
          </View>
          <Text style={styles.headline}>{ev.headline}</Text>

          <View style={styles.evalMetaRow}>
            <MetaPill label="Effort Score" value={ev.effort_score != null ? `${ev.effort_score}/100` : "--"} />
            <MetaPill label="Est. Recovery" value={`${ev.recovery_hours_estimate} jam`} />
            <MetaPill
              label="Efficiency"
              value={
                ev.efficiency_factor != null
                  ? `${ev.efficiency_factor.toFixed(2)}${ev.efficiency_vs_30d_pct != null ? ` (${ev.efficiency_vs_30d_pct > 0 ? "+" : ""}${ev.efficiency_vs_30d_pct}%)` : ""}`
                  : "--"
              }
            />
          </View>

          <View style={styles.recBox}>
            <Text style={styles.recLabel}>REKOMENDASI LATIHAN BERIKUTNYA</Text>
            <Text style={styles.recText}>{ev.next_session_recommendation}</Text>
          </View>
        </View>

        {/* Highlight Insights */}
        {ev.highlights.map((h, idx) => (
          <View
            key={`${h.label}-${idx}`}
            style={[styles.highlightCard, { borderLeftColor: STATUS_COLORS[h.status] || "#38BDF8" }]}
          >
            <Text style={styles.highlightLabel}>{h.label}</Text>
            <Text style={styles.highlightDetail}>{h.detail}</Text>
          </View>
        ))}

        {/* Complete Metrics Grid */}
        <Text style={styles.sectionTitle}>Metrik Lengkap</Text>
        <View style={styles.grid}>
          <MetricTile label="Avg HR" value={data.avg_hr ? `${Math.round(data.avg_hr)} bpm` : "--"} />
          <MetricTile label="Max HR" value={data.max_hr ? `${data.max_hr} bpm` : "--"} />
          <MetricTile label="Moving Time" value={formatDuration(data.moving_time_sec ?? data.duration_sec)} />
          <MetricTile label="Elevasi" value={data.elevation_gain_m != null ? `${Math.round(data.elevation_gain_m)} m` : "--"} />
          <MetricTile label="Kalori" value={data.calories != null ? `${data.calories} kcal` : "--"} />
          <MetricTile label="Cadence" value={data.avg_cadence ? `${Math.round(data.avg_cadence)} spm` : "--"} />
          <MetricTile label="Avg Power" value={data.avg_power_w ? `${Math.round(data.avg_power_w)} W` : "--"} />
          <MetricTile label="Training Load" value={data.training_load != null ? `${data.training_load.toFixed(0)}` : "--"} />
          <MetricTile label="Aerobic TE" value={data.training_effect_aerobic != null ? `${data.training_effect_aerobic.toFixed(1)}` : "--"} />
          <MetricTile label="Anaerobic TE" value={data.training_effect_anaerobic != null ? `${data.training_effect_anaerobic.toFixed(1)}` : "--"} />
          <MetricTile label="Relative Effort" value={data.relative_effort != null ? `${data.relative_effort.toFixed(0)}` : "--"} />
          <MetricTile label="VO2max Est." value={data.vo2max_estimate != null ? `${data.vo2max_estimate.toFixed(1)}` : "--"} />
          <MetricTile label="Stride Length" value={data.stride_length_cm != null ? `${data.stride_length_cm.toFixed(1)} cm` : "--"} />
          <MetricTile label="Ground Contact" value={data.ground_contact_time_ms != null ? `${Math.round(data.ground_contact_time_ms)} ms` : "--"} />
          <MetricTile label="Vert. Oscillation" value={data.vertical_oscillation_cm != null ? `${data.vertical_oscillation_cm.toFixed(1)} cm` : "--"} />
        </View>
      </ScrollView>
    </>
  );
}

function HeroStat({ label, value }: { label: string; value: string }) {
  return (
    <View style={{ flex: 1 }}>
      <Text style={styles.muted}>{label}</Text>
      <Text style={styles.heroValue}>{value}</Text>
    </View>
  );
}

function MetaPill({ label, value }: { label: string; value: string }) {
  return (
    <View style={styles.metaPill}>
      <Text style={styles.metaLabel}>{label}</Text>
      <Text style={styles.metaValue}>{value}</Text>
    </View>
  );
}

function MetricTile({ label, value }: { label: string; value: string }) {
  return (
    <View style={styles.tile}>
      <Text style={styles.tileLabel}>{label}</Text>
      <Text style={styles.tileValue}>{value}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#0B0F17" },
  content: { padding: 16, paddingBottom: 40, gap: 12 },
  center: { flex: 1, justifyContent: "center", alignItems: "center", backgroundColor: "#0B0F17", padding: 24 },
  errorText: { color: "#FCA5A5", textAlign: "center" },
  headerCard: {
    backgroundColor: "#111827",
    borderRadius: 16,
    padding: 16,
    borderWidth: 1,
    borderColor: "#1F2937",
    gap: 6,
  },
  rowBetween: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: 8 },
  sportTag: { color: "#38BDF8", fontSize: 11, fontWeight: "700", letterSpacing: 1 },
  sourceBadge: {
    color: "#38BDF8",
    fontSize: 10,
    fontWeight: "700",
    backgroundColor: "#0C4A6E",
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 6,
    overflow: "hidden",
  },
  title: { color: "#F8FAFC", fontSize: 20, fontWeight: "800" },
  muted: { color: "#94A3B8", fontSize: 12 },
  heroStats: { flexDirection: "row", marginTop: 10, gap: 8 },
  heroValue: { color: "#F8FAFC", fontSize: 18, fontWeight: "700", marginTop: 2 },
  sectionTitle: { color: "#F8FAFC", fontSize: 17, fontWeight: "700", marginTop: 6 },
  evalCard: {
    backgroundColor: "#111827",
    borderRadius: 16,
    padding: 16,
    borderWidth: 1,
    borderColor: "#1E3A5F",
    gap: 10,
  },
  evalType: { color: "#38BDF8", fontSize: 16, fontWeight: "800", flex: 1 },
  zonePill: {
    color: "#E2E8F0",
    fontSize: 11,
    fontWeight: "600",
    backgroundColor: "#1E293B",
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 8,
    overflow: "hidden",
  },
  headline: { color: "#F8FAFC", fontSize: 14, lineHeight: 20 },
  evalMetaRow: { flexDirection: "row", gap: 8 },
  metaPill: {
    flex: 1,
    backgroundColor: "#0B0F17",
    borderRadius: 10,
    padding: 10,
    borderWidth: 1,
    borderColor: "#1F2937",
  },
  metaLabel: { color: "#94A3B8", fontSize: 10 },
  metaValue: { color: "#F8FAFC", fontSize: 13, fontWeight: "700", marginTop: 2 },
  recBox: {
    backgroundColor: "#0C4A6E33",
    borderRadius: 10,
    padding: 12,
    borderWidth: 1,
    borderColor: "#0369A1",
    gap: 4,
  },
  recLabel: { color: "#38BDF8", fontSize: 10, fontWeight: "700", letterSpacing: 0.8 },
  recText: { color: "#E0F2FE", fontSize: 13, lineHeight: 19 },
  highlightCard: {
    backgroundColor: "#111827",
    borderRadius: 12,
    padding: 14,
    borderLeftWidth: 4,
    gap: 4,
  },
  highlightLabel: { color: "#F8FAFC", fontSize: 14, fontWeight: "700" },
  highlightDetail: { color: "#CBD5E1", fontSize: 13, lineHeight: 19 },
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
  tileValue: { color: "#F8FAFC", fontSize: 17, fontWeight: "700", marginTop: 4 },
});
