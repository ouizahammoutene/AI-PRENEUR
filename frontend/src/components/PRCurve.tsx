import { CartesianGrid, Legend, Line, LineChart, ReferenceDot, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { SystemMetrics } from "../api/types";
import { CH } from "../lib/chart";
import { SYSTEM_FR } from "../lib/format";

const COLORS = CH.series;

/** Courbes précision-rappel (jeu de test) ; point = seuil REVIEW retenu sur la validation. */
export default function PRCurve({ systems, show }: { systems: Record<string, SystemMetrics>; show: string[] }) {
  return (
    <div className="h-80" data-testid="pr-curve">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart margin={{ top: 10, right: 20, bottom: 25, left: 10 }}>
          <CartesianGrid strokeDasharray="3 3" stroke={CH.grid} />
          <XAxis tick={CH.axis} type="number" dataKey="recall" domain={[0, 1]} tickFormatter={(v) => v.toFixed(1)} label={{ value: "Rappel (fraudes attrapées)", position: "bottom", offset: 5, fontSize: 12, fill: "#8a99b0" }} />
          <YAxis tick={CH.axis} type="number" dataKey="precision" domain={[0, 1]} tickFormatter={(v) => v.toFixed(1)} label={{ value: "Précision", angle: -90, position: "insideLeft", fontSize: 12, fill: "#8a99b0" }} />
          <Tooltip {...CH.tooltip} formatter={(v) => Number(v).toFixed(3)} labelFormatter={(v) => `rappel ${Number(v).toFixed(3)}`} />
          <Legend verticalAlign="top" />
          {show.map((k, i) => (
            <Line key={k} data={[...systems[k].test_courbe_pr.points].sort((a, b) => a.recall - b.recall)} dataKey="precision"
              name={`${SYSTEM_FR[k] ?? k} (AP ${systems[k].test_courbe_pr.average_precision.toFixed(3)})`}
              stroke={COLORS[i % COLORS.length]} dot={false} strokeWidth={2} isAnimationActive={false} />
          ))}
          {show.filter((k) => systems[k].seuils).map((k, i) => (
            <ReferenceDot key={k + "-op"} x={systems[k].test.recall} y={systems[k].test.precision} r={5}
              fill={COLORS[i % COLORS.length]} stroke="#070d1a" />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
