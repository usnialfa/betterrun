export function formatPace(secPerKm?: number | null): string {
  if (!secPerKm || secPerKm <= 0) return "--";
  const mins = Math.floor(secPerKm / 60);
  const secs = Math.round(secPerKm % 60);
  return `${mins}:${secs.toString().padStart(2, "0")} /km`;
}

export function formatDuration(sec?: number | null): string {
  if (!sec || sec <= 0) return "--";
  const hrs = Math.floor(sec / 3600);
  const mins = Math.floor((sec % 3600) / 60);
  if (hrs > 0) return `${hrs}j ${mins}m`;
  return `${mins}m`;
}

export function formatDistanceKm(meters?: number | null): string {
  if (!meters || meters <= 0) return "0.0 km";
  return `${(meters / 1000).toFixed(2)} km`;
}

export function formatSleepHours(sec?: number | null): string {
  if (!sec || sec <= 0) return "--";
  const hrs = Math.floor(sec / 3600);
  const mins = Math.round((sec % 3600) / 60);
  return `${hrs}j ${mins}m`;
}
