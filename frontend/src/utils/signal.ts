/**
 * SUMO link state characters (signal.state[i] belongs to link_index i):
 * G priority green, g green without priority, y/Y yellow, r/R red,
 * u red-yellow, o/O off (blinking / no signal), s stop (right turn on red).
 */

export type LightColor = "green" | "green-minor" | "yellow" | "red" | "off";

export function lightColor(char: string | undefined): LightColor {
  switch (char) {
    case "G":
      return "green";
    case "g":
      return "green-minor";
    case "y":
    case "Y":
    case "u":
      return "yellow";
    case "r":
    case "R":
    case "s":
      return "red";
    default:
      return "off";
  }
}

export const LIGHT_LABEL: Record<LightColor, string> = {
  green: "yeşil (öncelikli)",
  "green-minor": "yeşil (öncelik vermeli)",
  yellow: "sarı",
  red: "kırmızı",
  off: "kapalı",
};

export const TURN_LABEL: Record<string, string> = {
  r: "sağa dönüş",
  s: "düz",
  l: "sola dönüş",
  t: "geri dönüş",
};

export const TURN_ARROW: Record<string, string> = { r: "↱", s: "↑", l: "↰", t: "↶" };
