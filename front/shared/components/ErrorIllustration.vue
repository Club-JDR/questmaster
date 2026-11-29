<script setup lang="ts">
/**
 * The drawing of an error page: a map that leads nowhere (404), a sealed door
 * (403), a d20 showing a 1 (failure), a book of new rules (new version), a
 * broken chain (offline). Line art in the theme's colours (outline in
 * base-content, fills in primary and accent), so it follows light and dark;
 * decorative, hidden from assistive tech. A gentle motion, only under
 * `prefers-reduced-motion: no-preference`. Shared with the public site (`vitrine/app/error.vue`):
 * scoped CSS only, no utility class.
 */
import type { ErrorKind } from "../errorStates";

defineProps<{ kind: ErrorKind }>();
</script>

<template>
  <svg
    class="error-illustration"
    viewBox="0 0 320 200"
    aria-hidden="true"
    focusable="false"
    xmlns="http://www.w3.org/2000/svg"
  >
    <ellipse class="shadow" cx="160" cy="186" rx="112" ry="8" />

    <!-- 404: a treasure map whose trail ends on a question mark. -->
    <g v-if="kind === 'not-found'">
      <g class="float">
        <path class="paper line" d="M52 46 L132 34 L196 48 L264 36 L270 162 L198 174 L134 160 L58 172 Z" />
        <path class="line thin" d="M132 34 L134 160 M196 48 L198 174" />
        <path class="line" d="M76 140 l14 14 m0 -14 l-14 14" />
        <path class="trail" d="M92 138 C 110 112, 96 96, 124 92 S 170 118, 178 92 S 206 66, 226 82" />
        <path class="line accent-stroke" d="M228 58 q0 -14 14 -14 q14 0 14 12 q0 8 -9 12 q-5 3 -5 9 v4" />
        <circle class="accent" cx="242" cy="96" r="3.5" />
      </g>
      <!-- The animation's transform would replace a transform attribute: kept apart. -->
      <g transform="translate(70 60)">
        <circle class="disc line" r="20" />
        <g class="sway">
          <path class="main" d="M0 -14 L5 0 L0 14 L-5 0 Z" />
          <path class="accent" d="M0 -14 L5 0 L-5 0 Z" />
        </g>
      </g>
    </g>

    <!-- 403: an arched door, its padlock and glowing runes. -->
    <g v-else-if="kind === 'forbidden'">
      <path class="paper line" d="M104 182 V96 a56 56 0 0 1 112 0 V182 Z" />
      <path class="line thin" d="M132 182 V66 M160 182 V40 M188 182 V66" />
      <path class="line" d="M96 182 H224" />
      <g class="wiggle">
        <path class="line" d="M146 128 v-10 a14 14 0 0 1 28 0 v10" />
        <rect class="main line" x="138" y="126" width="44" height="34" rx="6" />
        <circle class="ink" cx="160" cy="139" r="4" />
        <path class="line" d="M160 142 v8" />
      </g>
      <g class="twinkle">
        <path class="line accent-stroke" d="M72 70 v16 m-8 -8 h16" />
        <path class="line accent-stroke" d="M250 60 v12 m-6 -6 h12" />
        <path class="line accent-stroke" d="M244 128 v14 m-7 -7 h14" />
      </g>
    </g>

    <!-- Failure: a d20 rolled a 1, cracked, with sparks. -->
    <g v-else-if="kind === 'failed'">
      <g class="wobble">
        <path class="paper line" d="M160 32 L218 66 L218 134 L160 168 L102 134 L102 66 Z" />
        <path class="main line" d="M160 64 L196 126 L124 126 Z" />
        <path
          class="line thin"
          d="M160 32 L160 64 M218 66 L160 64 M102 66 L160 64 M218 66 L196 126 M218 134 L196 126
             M160 168 L196 126 M160 168 L124 126 M102 134 L124 126 M102 66 L124 126"
        />
        <path class="line" d="M153 98 l8 -6 v26 m-9 0 h17" />
        <path class="crack" d="M206 72 l-10 14 l8 6 l-12 16" />
      </g>
      <g class="twinkle">
        <path class="line accent-stroke" d="M66 54 l10 10 m0 -10 l-10 10" />
        <path class="line accent-stroke" d="M248 40 v14 m-7 -7 h14" />
        <path class="line hot-stroke" d="M244 112 l18 -6 M240 128 l20 4 M70 116 l-18 -4 M76 132 l-16 8" />
      </g>
    </g>

    <!-- New version: an open book of rules, a ribbon and sparkles. -->
    <g v-else-if="kind === 'stale'">
      <g class="float">
        <path class="paper line" d="M160 70 C 132 56, 98 56, 70 66 V 164 C 98 154, 132 154, 160 168 Z" />
        <path class="paper line" d="M160 70 C 188 56, 222 56, 250 66 V 164 C 222 154, 188 154, 160 168 Z" />
        <path class="line thin" d="M88 88 q30 -8 56 2 M88 106 q30 -8 56 2 M88 124 q30 -8 56 2" />
        <path class="line thin" d="M176 90 q26 -10 56 -2 M176 108 q26 -10 56 -2 M176 126 q26 -10 56 -2" />
        <path class="main" d="M206 62 v40 l8 -7 l8 7 v-42 Z" />
      </g>
      <g class="twinkle">
        <path class="accent" d="M118 22 l4 10 l10 4 l-10 4 l-4 10 l-4 -10 l-10 -4 l10 -4 Z" />
        <path class="accent" d="M196 14 l3 7 l7 3 l-7 3 l-3 7 l-3 -7 l-7 -3 l7 -3 Z" />
        <path class="accent" d="M262 36 l2 6 l6 2 l-6 2 l-2 6 l-2 -6 l-6 -2 l6 -2 Z" />
      </g>
    </g>

    <!-- Offline: a chain broken in two, sparks between the halves. -->
    <g v-else>
      <g class="drift-left">
        <rect class="paper line" x="40" y="80" width="84" height="40" rx="20" transform="rotate(-12 82 100)" />
        <path class="main line" d="M112 82 a20 20 0 0 1 22 30" />
      </g>
      <g class="drift-right">
        <rect class="paper line" x="196" y="80" width="84" height="40" rx="20" transform="rotate(-12 238 100)" />
        <path class="main line" d="M208 118 a20 20 0 0 1 -22 -30" />
      </g>
      <g class="twinkle">
        <path class="line hot-stroke" d="M152 84 l-6 -10 M168 84 l6 -10 M160 80 v-14" />
        <path class="line hot-stroke" d="M152 118 l-6 10 M168 118 l6 10 M160 122 v14" />
      </g>
    </g>
  </svg>
</template>

<style scoped>
.error-illustration {
  --ill-ink: var(--color-base-content, currentColor);
  --ill-main: var(--color-primary, currentColor);
  --ill-accent: var(--color-accent, currentColor);
  --ill-hot: var(--cj-orange, currentColor);
  display: block;
  width: 100%;
  height: auto;
  overflow: visible;
}

.line {
  fill: none;
  stroke: var(--ill-ink);
  stroke-width: 3;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.thin {
  stroke-width: 2;
  opacity: 0.55;
}

.shadow {
  fill: color-mix(in oklab, var(--ill-ink) 10%, transparent);
}

.paper {
  fill: color-mix(in oklab, var(--ill-ink) 6%, transparent);
}

.disc {
  fill: color-mix(in oklab, var(--ill-main) 12%, transparent);
}

.main {
  fill: color-mix(in oklab, var(--ill-main) 35%, transparent);
}

.main.line {
  stroke: var(--ill-ink);
}

.ink {
  fill: var(--ill-ink);
}

.accent {
  fill: var(--ill-accent);
}

.accent-stroke {
  stroke: var(--ill-accent);
}

.hot-stroke {
  stroke: var(--ill-hot);
}

.trail {
  fill: none;
  stroke: var(--ill-hot);
  stroke-width: 3;
  stroke-linecap: round;
  stroke-dasharray: 2 9;
}

.crack {
  fill: none;
  stroke: var(--ill-hot);
  stroke-width: 3;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.float,
.sway,
.twinkle,
.drift-left,
.drift-right {
  transform-box: fill-box;
  transform-origin: center;
}

.wiggle {
  transform-box: fill-box;
  transform-origin: 50% 0%;
}

.wobble {
  transform-box: fill-box;
  transform-origin: 50% 100%;
}

/* Only for whom accepts motion. */
@media (prefers-reduced-motion: no-preference) {
  .trail {
    animation: march 1.6s linear infinite;
  }

  .float {
    animation: float 3s ease-in-out infinite alternate;
  }

  .sway {
    animation: sway 2.4s ease-in-out infinite alternate;
  }

  .wiggle {
    animation: wiggle 2.8s ease-in-out infinite;
  }

  .wobble {
    animation: wobble 2.6s ease-in-out infinite alternate;
  }

  .twinkle {
    animation: twinkle 1.8s ease-in-out infinite alternate;
  }

  .drift-left {
    animation: drift-left 2.2s ease-in-out infinite alternate;
  }

  .drift-right {
    animation: drift-right 2.2s ease-in-out infinite alternate;
  }
}

@keyframes march {
  to {
    stroke-dashoffset: -22;
  }
}

@keyframes float {
  to {
    transform: translateY(-6px);
  }
}

@keyframes sway {
  from {
    transform: rotate(-14deg);
  }
  to {
    transform: rotate(14deg);
  }
}

@keyframes wiggle {
  0%,
  70%,
  100% {
    transform: rotate(0);
  }
  78% {
    transform: rotate(-7deg);
  }
  86% {
    transform: rotate(6deg);
  }
  93% {
    transform: rotate(-3deg);
  }
}

@keyframes wobble {
  from {
    transform: rotate(-5deg);
  }
  to {
    transform: rotate(5deg);
  }
}

@keyframes twinkle {
  from {
    opacity: 0.35;
  }
  to {
    opacity: 1;
  }
}

@keyframes drift-left {
  to {
    transform: translateX(-6px) rotate(-2deg);
  }
}

@keyframes drift-right {
  to {
    transform: translateX(6px) rotate(2deg);
  }
}
</style>
