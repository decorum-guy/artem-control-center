import { useLayoutEffect, useRef } from "react";

const turn = Math.PI * 2;

function smooth(from: number, to: number, value: number) {
  const t = Math.max(0, Math.min(1, (value - from) / (to - from)));
  return t * t * (3 - 2 * t);
}

// Project concentric circles onto the plane of the CSS pedestal. Blend world
// spacing with projected arc length so points stay distinct near the sides.
function circles(cx: number, cy: number, rx: number, ry: number, horizon: number,
  paint: (x: number, y: number, size: number, light: number) => void) {
  const distance = cy - horizon;
  if (distance <= ry || rx <= 0 || ry <= 0) return;
  const focal = rx * Math.sqrt((distance / ry) ** 2 - 1);
  const base = rx * focal / Math.hypot(focal, rx);
  const depth = distance * (1 - (base / focal) ** 2);
  const unit = rx / 79;
  const samples = 360;
  const lengths = new Float64Array(samples + 1);
  for (let row = 0; row < 10; row++) {
    const radius = base + (39 + 34 * row) * unit;
    if (radius >= focal) break;
    const project = (angle: number) => {
      const scale = focal / (focal + radius * Math.sin(angle));
      return { x: cx + radius * Math.cos(angle) * scale, y: horizon + depth * scale, scale };
    };
    let previous = project(0);
    for (let i = 1; i <= samples; i++) {
      const p = project(i * turn / samples);
      const arc = Math.hypot(p.x - previous.x, p.y - previous.y);
      lengths[i] = lengths[i - 1] + .28 * arc / (11 * p.scale + 2) + .72 * radius * turn / (samples * 14 * unit);
      previous = p;
    }
    const count = Math.round(lengths[samples] / 4) * 4;
    for (let i = 0, k = 1; i < count; i++) {
      const target = i * lengths[samples] / count;
      while (k < samples && lengths[k] < target) k++;
      const fraction = (target - lengths[k - 1]) / (lengths[k] - lengths[k - 1]);
      const { x, y, scale } = project((k - 1 + fraction) * turn / samples);
      paint(x, y, (1.52 - row * .066) * scale, (.96 - .087 * row) * Math.min(1.05, scale ** 1.5));
    }
  }
}

function draw(canvas: HTMLCanvasElement, tile: HTMLElement, motion: HTMLElement, dial: HTMLElement) {
  // The old face briefly coexists with the new one during a phase change.
  const face = dial.querySelector(".cc-gauge svg > g:last-child");
  const value = face?.querySelector("circle.cc-gauge-value");
  const ring = value ?? face?.querySelector("circle");
  const box = canvas.getBoundingClientRect();
  const { width, height } = box;
  const model = motion.getBoundingClientRect();
  if (!width || !height || !model.width || !ring || !(ring instanceof SVGCircleElement)) return;
  const deck = getComputedStyle(motion, "::before");
  const local = getComputedStyle(motion);
  const sx = model.width / parseFloat(local.width), sy = model.height / parseFloat(local.height);
  const cx = model.left - box.left + sx * parseFloat(deck.left);
  const cy = model.top - box.top + sy * parseFloat(deck.top);
  const translate = new DOMMatrix(deck.transform);
  const rx = -translate.e * sx, ry = -translate.f * sy;
  if (!(rx > 0 && ry > 0)) return;

  const circle = ring.getBoundingClientRect();
  const ringX = circle.left - box.left + circle.width / 2;
  const ringY = circle.top - box.top + circle.height / 2;
  const radius = circle.width / 2;
  const style = getComputedStyle(ring);
  const stroke = parseFloat(style.strokeWidth) * radius / ring.r.baseVal.value;
  // Hide the foot of the dial only where the platform actually covers it.
  const cut = cy + 1.5;
  const chord = Math.sqrt(Math.max(0, (radius + stroke / 2) ** 2 - (cut - ringY) ** 2));
  const covered = cut > ringY && Math.abs(cx - ringX) + chord <= rx * Math.sqrt(1 - (1.5 / ry) ** 2);
  const inset = Math.max(0, dial.getBoundingClientRect().bottom - box.top - cut);
  dial.style.clipPath = covered ? `inset(0 0 ${inset}px 0)` : "";

  const day = document.documentElement.dataset.theme === "day";
  const level = value ? 1 : tile.dataset.stage === "off" ? .54 : .32;
  const scale = Math.max(2, window.devicePixelRatio);
  canvas.width = Math.round(scale * width);
  canvas.height = Math.round(scale * height);
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  // Resolve theme tokens and color-mix through the browser's own CSS parser.
  ctx.fillStyle = style.stroke;
  ctx.fillRect(0, 0, 1, 1);
  const [r, g, b] = ctx.getImageData(0, 0, 1, 1).data;
  ctx.clearRect(0, 0, 1, 1);
  ctx.scale(canvas.width / width, canvas.height / height);
  const color = (a: number) => `rgba(${r},${g},${b},${a})`;
  const highlight = [r, g, b].map(channel => Math.round(channel * .42 + 255 * .58)).join(",");
  const clear = Math.max(width * .267, 182);
  const avoid = Array.from(tile.querySelectorAll(
    ".coffee-panel__state, .coffee-action-row button, .coffee-progress[data-progress-visible=true], .coffee-policy-note, .action-hint"
  ), node => node.getBoundingClientRect());

  const bloom = (x: number, y: number, w: number, h: number, power: number, tint = color) => {
    ctx.save();
    ctx.translate(x, y);
    ctx.scale(w, h);
    const gradient = ctx.createRadialGradient(0, 0, 0, 0, 0, 1);
    gradient.addColorStop(0, tint(power));
    gradient.addColorStop(.4, tint(power * .53));
    gradient.addColorStop(1, tint(0));
    ctx.fillStyle = gradient;
    ctx.fillRect(-1, -1, 2, 2);
    ctx.restore();
  };
  bloom(cx, cy, 254, 69, (day ? .72 : 1) * level * .085);
  circles(cx, cy, rx, ry, height * .36, (x, y, size, light) => {
    if (x < clear - 40 || x > width + 6 || y > height + 6 || y < 0) return;
    const dist = Math.hypot((x - cx) / (rx + 3), (y - cy - 1.6) / (ry + 3));
    const gap = Math.abs(Math.hypot(x - ringX, y - ringY) - radius) - stroke / 2;
    let alpha = light * level * smooth(1, 1.34, dist) * (covered && y > cut ? 1 : smooth(0, 4, gap));
    alpha *= smooth(clear - 35, clear + 100, x) * smooth(width + 45, width - 35, x) * smooth(height + 1, height - 8, y);
    for (const rect of avoid) {
      const fade = Math.max(0, rect.top - box.top - y, y + box.top - rect.bottom);
      if (fade < 30) alpha *= 1 - smooth(30, 0, fade) * smooth(48, 2, x + box.left - rect.right);
    }
    if (alpha < .018) return;
    const dot = Math.max(.48, size * height / 278);
    bloom(x, y, dot * 4.4, dot * 3.2, (value ? day ? .1 : .28 : .012) * Math.min(1.2, alpha));
    ctx.fillStyle = color(Math.min(.96, alpha * (day ? .88 : 1)));
    ctx.beginPath();
    ctx.ellipse(x, y, dot, dot * .72, 0, 0, turn);
    ctx.fill();
    if (!day && alpha > .44) {
      ctx.fillStyle = `rgba(${highlight},${Math.min(.9, (alpha - .44) * 1.17)})`;
      ctx.beginPath();
      ctx.ellipse(x, y, dot * .61, dot * .61 * .72, 0, 0, turn);
      ctx.fill();
    }
  });
  bloom(cx, cy + 6, rx * 1.58, rx * .29, day ? .14 : .86, a => `rgba(0,7,17,${a})`);
}

export function CoffeeFloor() {
  const ref = useRef<HTMLCanvasElement>(null);
  useLayoutEffect(() => {
    const canvas = ref.current;
    const tile = canvas?.parentElement;
    const motion = tile?.querySelector<HTMLElement>(".cc-coffee-motion");
    const dial = tile?.querySelector<HTMLElement>(".cc-coffee-dial");
    if (!canvas || !tile || !motion || !dial) return;
    let frame = 0;
    const schedule = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => draw(canvas, tile, motion, dial));
    };
    const resize = new ResizeObserver(schedule);
    for (const node of [canvas, motion, dial, ...tile.querySelectorAll(".coffee-panel__state, .coffee-action-row")]) {
      resize.observe(node);
    }
    const changes = new MutationObserver(schedule);
    changes.observe(document.documentElement, { attributeFilter: ["data-theme", "data-accent"] });
    changes.observe(tile, { attributeFilter: ["data-stage", "data-image-scale", "data-image-x", "data-image-y"] });
    changes.observe(dial, { childList: true, subtree: true });
    const position = motion.closest(".cc-coffee-position");
    if (position) changes.observe(position, { attributeFilter: ["style"] });
    motion.addEventListener("transitionend", schedule);
    motion.addEventListener("transitioncancel", schedule);
    schedule();
    return () => {
      cancelAnimationFrame(frame);
      changes.disconnect();
      resize.disconnect();
      motion.removeEventListener("transitionend", schedule);
      motion.removeEventListener("transitioncancel", schedule);
      dial.style.clipPath = "";
    };
  }, []);
  return <canvas ref={ref} className="coffee-floor" aria-hidden="true" />;
}
