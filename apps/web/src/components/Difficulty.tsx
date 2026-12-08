const COLOR: Record<string, string> = {
  Easy: "text-good",
  Medium: "text-active",
  Hard: "text-bad",
};

export function Difficulty({ level }: { level: string }) {
  return <span className={`text-xs font-semibold ${COLOR[level] ?? "text-muted"}`}>{level}</span>;
}
