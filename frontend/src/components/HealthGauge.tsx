// A round gauge showing the Health Score (0 to 100) as a coloured arc, drawn with SVG (the browser's vector graphics).
// The colour is that of the score's band, the risk level the score alone points to under the backend's rules
// (red below 30, orange below 60, amber below 80, green otherwise). strokeDasharray draws only the filled part of the circle.

// The colour of each risk level, shared with every other Health Score on screen.
import { RISK_COLORS } from '../lib/format';
// The risk level type of the band.
import type { RiskLevel } from '../types';

// The inputs: the score, its band and the size of the gauge in pixels.
interface Props {
  score: number; // the Health Score, 0 to 100
  band: RiskLevel; // the risk level the score alone points to (Analysis.healthBand), which decides the colour
  size?: number; // width and height in pixels; 96 by default
}

// Draws the gauge: a grey full ring, with the coloured share for the score on top.
export default function HealthGauge({ score, band, size = 96 }: Props) {
  // Draw a muted full circle first, then overlay the score's share of its circumference.
  // The circle's radius leaves room for the stroke width (8 pixels) inside the box.
  const radius = (size - 12) / 2;
  // The full length of the circle.
  const circumference = 2 * Math.PI * radius;
  // The part of the circle that the score fills.
  const filled = (score / 100) * circumference;
  // The centre point, x.
  const cx = size / 2;
  // The centre point, y.
  const cy = size / 2;
  // The colour of the score's band.
  const color = RISK_COLORS[band];

  // The gauge: an SVG ring with the score number in the middle.
  return (
    // The square box that holds the ring and the number.
    <div className="relative inline-flex items-center justify-center" style={{ width: size, height: size }}>
      {/* The SVG drawing, rotated so the arc starts at the top. */}
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="rotate-[-90deg]">
        {/* The grey background ring: the full circle. */}
        <circle cx={cx} cy={cy} r={radius} fill="none" stroke="#e2e8f0" strokeWidth={8} />
        {/* The coloured arc for the score; the dash pattern draws only the filled share. */}
        <circle
          // The horizontal centre of the arc.
          cx={cx}
          // The vertical centre of the arc.
          cy={cy}
          // The radius of the arc.
          r={radius}
          // The arc is drawn as a line, with no fill inside.
          fill="none"
          // The colour of the filled part of the arc.
          stroke={color}
          // The thickness of the arc.
          strokeWidth={8}
          // How much of the arc is filled, from the health score.
          strokeDasharray={`${filled} ${circumference - filled}`}
          // Round the ends of the arc.
          strokeLinecap="round"
        // End of the arc shape.
        />
      {/* End of the SVG drawing. */}
      </svg>
      {/* The number and its caption, centred over the ring. */}
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        {/* The score, rounded to a whole number, in the gauge colour. */}
        <span className="font-mono text-xl font-semibold leading-none" style={{ color }}>{Math.round(score)}</span>
        {/* The caption "/ 100". */}
        <span className="text-[9px] text-slate-400 uppercase tracking-widest mt-0.5">/ 100</span>
      {/* End of the gauge text area. */}
      </div>
    {/* End of the gauge box. */}
    </div>
  );
}
