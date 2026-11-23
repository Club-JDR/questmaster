/**
 * Konami code easter egg (↑ ↑ ↓ ↓ ← → ← → B A), on the Vue front and the
 * Jinja error pages (assets/js/main.js).
 *
 * Plays one random effect starring an item from the club illustration
 * (artwork by Melchior Ascaride): the d20 crashing into the screen, the car
 * driving through, a rocket launch, or the dragon (with its flaming sword)
 * slithering away.
 *
 * Purely decorative: the overlay is aria-hidden, ignores the pointer, removes
 * itself when done (every effect stays under 5 s, WCAG 2.2.2), and falls back
 * to a short fade when the visitor prefers reduced motion.
 */

import carUrl from "../../assets/img/konami/car.svg";
import diceUrl from "../../assets/img/konami/dice.webp";
import dragonUrl from "../../assets/img/konami/dragon.svg";
import rocketUrl from "../../assets/img/konami/rocket.svg";

export const SEQUENCE = [
  "arrowup",
  "arrowup",
  "arrowdown",
  "arrowdown",
  "arrowleft",
  "arrowright",
  "arrowleft",
  "arrowright",
  "b",
  "a",
] as const;

/** Angle (degrees, clockwise from straight up) of the rocket's nose in the artwork. */
const ROCKET_NOSE_ANGLE = 24.84;

type Stage = HTMLDivElement;
type Effect = (stage: Stage) => Promise<void>;

/**
 * How far into the sequence a key press leaves the visitor.
 *
 * @param progress Keys of the sequence typed so far.
 * @param key The pressed key, lowercased.
 * @returns The new progress; `SEQUENCE.length` means the code is complete.
 */
export function advance(progress: number, key: string): number {
  if (key === SEQUENCE[progress]) return progress + 1;
  // An extra ↑ after "↑ ↑" still leaves the visitor two steps in.
  if (key === SEQUENCE[0]) return progress === 2 ? 2 : 1;
  return 0;
}

/** Whether the key press happens while typing, where arrows and letters must keep their meaning. */
export function isTyping(target: EventTarget | null): boolean {
  const element = target as Element | null;
  return !!element?.closest?.(
    "input, textarea, select, [contenteditable]:not([contenteditable='false'])",
  );
}

/** Create the full-viewport overlay the effects are drawn in. */
function createStage(): Stage {
  const stage = document.createElement("div");
  stage.setAttribute("aria-hidden", "true");
  Object.assign(stage.style, {
    position: "fixed",
    inset: "0",
    zIndex: "9999",
    pointerEvents: "none",
    overflow: "hidden",
  });
  document.body.appendChild(stage);
  return stage;
}

/** Create an absolutely positioned decorative image. */
function sprite(src: string, style: Partial<CSSStyleDeclaration>): HTMLImageElement {
  const img = document.createElement("img");
  img.src = src;
  img.alt = "";
  img.decoding = "async";
  Object.assign(img.style, { position: "absolute", display: "block", ...style });
  return img;
}

/** Resolve once the image is decoded, so an effect never starts with a blank sprite. */
function ready(img: HTMLImageElement): Promise<void> {
  return img.decode().catch(() => undefined);
}

function done(animation: Animation): Promise<unknown> {
  return animation.finished.catch(() => undefined);
}

/**
 * The d20 falls from the top, hits the middle of the screen (shockwave, red
 * flash, screen shake), then fades away.
 */
async function dice(stage: Stage): Promise<void> {
  const size = Math.min(window.innerWidth * 0.45, window.innerHeight * 0.45, 340);
  const img = sprite(diceUrl, {
    width: `${size}px`,
    left: `calc(50% - ${size / 2}px)`,
    top: `calc(50% - ${(size * 708) / 618 / 2}px)`,
  });
  stage.appendChild(img);
  await ready(img);

  await done(
    img.animate(
      [
        { transform: "translateY(-120vh) rotate(-540deg) scale(0.6)" },
        { transform: "translateY(0) rotate(0deg) scale(1)" },
      ],
      { duration: 750, easing: "cubic-bezier(0.55, 0, 1, 0.45)", fill: "forwards" },
    ),
  );

  const ring = document.createElement("div");
  Object.assign(ring.style, {
    position: "absolute",
    left: "50%",
    top: "50%",
    width: `${size}px`,
    height: `${size}px`,
    margin: `${-size / 2}px 0 0 ${-size / 2}px`,
    borderRadius: "50%",
    border: "6px solid #ea0029",
    boxShadow: "0 0 24px #ff8200",
  });
  const flash = document.createElement("div");
  Object.assign(flash.style, {
    position: "absolute",
    inset: "0",
    background: "radial-gradient(circle, rgb(234 0 41 / 0.45), transparent 65%)",
  });
  stage.prepend(flash, ring);

  const shakeTarget = document.querySelector("main");
  const impact = [
    ring.animate(
      [
        { transform: "scale(0.6)", opacity: 1 },
        { transform: "scale(3.5)", opacity: 0 },
      ],
      { duration: 650, easing: "ease-out", fill: "forwards" },
    ),
    flash.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 500, fill: "forwards" }),
    img.animate(
      [
        { transform: "scale(1)" },
        { transform: "scale(1.08, 0.9)" },
        { transform: "scale(0.97, 1.03)" },
        { transform: "scale(1)" },
      ],
      { duration: 350, easing: "ease-out" },
    ),
  ];
  if (shakeTarget) {
    impact.push(
      shakeTarget.animate(
        [0, -10, 9, -7, 5, -3, 0].map((x, i) => ({
          transform: `translate(${x}px, ${i % 2 ? 4 : -4}px)`,
        })),
        { duration: 420, easing: "ease-out" },
      ),
    );
  }
  await Promise.all(impact.map(done));

  await done(
    img.animate(
      [
        { opacity: 1, transform: "scale(1)" },
        { opacity: 0, transform: "scale(0.85)" },
      ],
      { duration: 450, delay: 700, easing: "ease-in", fill: "forwards" },
    ),
  );
}

/** The car enters from the right, its laser trail behind it, and leaves on the left. */
async function car(stage: Stage): Promise<void> {
  // car.svg is 960×110 user units; the car itself is the left ~third, the rest is its trail.
  const width = Math.max(Math.min(window.innerWidth * 1.2, 1500), 700);
  const height = (width * 110) / 960;
  const img = sprite(carUrl, {
    width: `${width}px`,
    left: "0",
    top: `${window.innerHeight * 0.62 - height / 2}px`,
  });
  stage.appendChild(img);
  await ready(img);

  const travel = window.innerWidth + width;
  await done(
    img.animate(
      [
        { transform: `translate(${window.innerWidth}px, 0)` },
        { transform: `translate(${window.innerWidth - travel * 0.25}px, -3px)` },
        { transform: `translate(${window.innerWidth - travel * 0.5}px, 2px)` },
        { transform: `translate(${window.innerWidth - travel * 0.75}px, -2px)` },
        { transform: `translate(${-width}px, 0)` },
      ],
      { duration: 1500, easing: "cubic-bezier(0.3, 0, 0.7, 1)", fill: "forwards" },
    ),
  );
}

/** A rocket launches from the bottom-left corner to the top-right one. */
async function rocket(stage: Stage): Promise<void> {
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const head = Math.min(Math.max(vw * 0.08, 64), 110);
  const start = { x: -head, y: vh + head };
  const end = { x: vw + head * 2, y: -head * 3 };
  const heading = (Math.atan2(end.x - start.x, start.y - end.y) * 180) / Math.PI;

  // The ship points straight up inside its wrapper; the wrapper turns to the heading.
  const ship = document.createElement("div");
  Object.assign(ship.style, {
    position: "absolute",
    left: `${-head / 2}px`,
    top: `${-head / 2}px`,
    width: `${head}px`,
    height: `${head}px`,
  });
  const trail = document.createElement("div");
  Object.assign(ship.appendChild(trail).style, {
    position: "absolute",
    left: `${head / 2 - 2}px`,
    top: `${head * 0.7}px`,
    width: "4px",
    height: `${Math.hypot(vw, vh) * 0.45}px`,
    borderRadius: "2px",
    background: "linear-gradient(#c9b4f5, rgb(143 108 211 / 0.6) 40%, transparent)",
    transformOrigin: "top",
  });
  const img = sprite(rocketUrl, {
    inset: "0",
    width: "100%",
    transform: `rotate(${-ROCKET_NOSE_ANGLE}deg)`,
  });
  ship.appendChild(img);
  stage.appendChild(ship);
  await ready(img);

  trail.animate([{ transform: "scaleY(0.2)" }, { transform: "scaleY(1)" }], {
    duration: 700,
    easing: "ease-out",
    fill: "forwards",
  });
  await done(
    ship.animate(
      [
        { transform: `translate(${start.x}px, ${start.y}px) rotate(${heading}deg)` },
        { transform: `translate(${end.x}px, ${end.y}px) rotate(${heading}deg)` },
      ],
      { duration: 1700, easing: "cubic-bezier(0.5, 0, 0.9, 0.6)", fill: "forwards" },
    ),
  );
}

/** The dragon slithers in from the left, swaying, then vanishes in a golden blur. */
async function dragon(stage: Stage): Promise<void> {
  const height = Math.min(window.innerHeight * 0.55, 420);
  const width = (height * 432) / 512; // dragon.svg viewBox, sword included
  const img = sprite(dragonUrl, {
    height: `${height}px`,
    width: `${width}px`,
    left: "0",
    top: `${(window.innerHeight - height) / 2}px`,
    filter: "drop-shadow(0 0 0 #ffb71a)",
  });
  stage.appendChild(img);
  await ready(img);

  const startX = -width;
  const endX = (window.innerWidth - width) / 2;
  const steps = 8;
  const wave = Array.from({ length: steps + 1 }, (_, i) => {
    const t = i / steps;
    const x = startX + (endX - startX) * t;
    const calm = 1 - t * t; // the sway dies down so the last frame is at rest
    const y = Math.sin(t * Math.PI * 3) * height * 0.12 * calm;
    const tilt = Math.cos(t * Math.PI * 3) * 14 * calm;
    const squash = 1 + Math.sin(t * Math.PI * 6) * 0.06 * calm;
    return {
      transform: `translate(${x}px, ${y}px) rotate(${tilt}deg) scale(${2 - squash}, ${squash})`,
    };
  });
  await done(img.animate(wave, { duration: 2000, easing: "ease-out", fill: "forwards" }));

  await done(
    img.animate(
      [
        {
          transform: `translate(${endX}px, 0) scale(1)`,
          opacity: 1,
          filter: "blur(0) drop-shadow(0 0 0 #ffb71a)",
        },
        {
          transform: `translate(${endX}px, -10px) scale(1.15)`,
          opacity: 1,
          filter: "blur(0) drop-shadow(0 0 24px #ffb71a)",
          offset: 0.35,
        },
        {
          transform: `translate(${endX}px, -40px) scale(1.4)`,
          opacity: 0,
          filter: "blur(14px) drop-shadow(0 0 40px #ffb71a)",
        },
      ],
      { duration: 900, delay: 150, easing: "ease-in", fill: "forwards" },
    ),
  );
}

const EFFECTS = { dice, car, rocket, dragon } satisfies Record<string, Effect>;
type EffectName = keyof typeof EFFECTS;
const STILLS: Record<EffectName, string> = {
  dice: diceUrl,
  car: carUrl,
  rocket: rocketUrl,
  dragon: dragonUrl,
};

/** Reduced-motion fallback: the item simply fades in and out in the centre. */
async function still(stage: Stage, name: EffectName): Promise<void> {
  const img = sprite(STILLS[name], {
    left: "50%",
    top: "50%",
    maxWidth: "min(60vw, 600px)",
    maxHeight: "40vh",
    width: name === "rocket" ? "96px" : "auto",
    transform: "translate(-50%, -50%)",
  });
  stage.appendChild(img);
  await ready(img);
  await done(
    img.animate(
      [{ opacity: 0 }, { opacity: 1, offset: 0.2 }, { opacity: 1, offset: 0.8 }, { opacity: 0 }],
      { duration: 1800, fill: "forwards" },
    ),
  );
}

let running = false;
let lastEffect: EffectName | null = null;

/** Play one random effect, never the same one twice in a row. */
async function play(): Promise<void> {
  if (running) return;
  running = true;
  const choices = (Object.keys(EFFECTS) as EffectName[]).filter((name) => name !== lastEffect);
  const name = choices[Math.floor(Math.random() * choices.length)] ?? "dice";
  lastEffect = name;
  const stage = createStage();
  try {
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    await (reduced ? still(stage, name) : EFFECTS[name](stage));
  } finally {
    stage.remove();
    running = false;
  }
}

/**
 * Listen for the code on the page.
 *
 * @param onComplete What the complete code does (the effects; replaced in tests).
 * @returns A function removing the listener.
 */
export function installEasterEgg(onComplete: () => void = () => void play()): () => void {
  let progress = 0;
  const listener = (event: KeyboardEvent): void => {
    if (event.ctrlKey || event.metaKey || event.altKey || isTyping(event.target)) return;
    progress = advance(progress, event.key.toLowerCase());
    if (progress === SEQUENCE.length) {
      progress = 0;
      onComplete();
    }
  };
  document.addEventListener("keydown", listener);
  return () => document.removeEventListener("keydown", listener);
}
