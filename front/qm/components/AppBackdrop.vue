<script setup lang="ts">
/** Decorative page backdrop; styles: .qm-backdrop in assets/css/main.css. */
</script>

<template>
  <div class="qm-backdrop" aria-hidden="true">
    <svg width="0" height="0" class="absolute">
      <symbol id="qm-d4" viewBox="0 0 100 100"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke" d="M50 4L96 86L4 86ZM50 4L50 62M96 86L50 62M4 86L50 62" /></symbol>
      <symbol id="qm-d6" viewBox="0 0 100 100"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke" d="M50 4L91 27L91 73L50 96L9 73L9 27ZM9 27L50 50M91 27L50 50M50 50L50 96" /></symbol>
      <symbol id="qm-d8" viewBox="0 0 100 100"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke" d="M50 2L92 26L92 74L50 98L8 74L8 26ZM50 2L92 74L8 74Z" /></symbol>
      <symbol id="qm-d10" viewBox="0 0 100 100"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke" d="M50 2L96 44L96 58L50 98L4 58L4 44ZM50 2L74 52L50 66L26 52ZM50 66L50 98M26 52L4 58M74 52L96 58" /></symbol>
      <symbol id="qm-d20" viewBox="0 0 100 100"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke" d="M50 2L91.2 25.9L91.2 74L50 98L8.8 74L8.8 25.9ZM8.8 25.9L91.2 25.9M50 2L50 25.9M50 25.9L29.6 60.8M50 25.9L70.3 60.8M29.6 60.8L70.3 60.8M8.8 25.9L29.6 60.8M91.2 25.9L70.3 60.8M8.8 74L29.6 60.8M91.2 74L70.3 60.8M29.6 60.8L50 98M70.3 60.8L50 98" /></symbol>
    </svg>
    <div class="qm-haze"></div>
    <svg class="qm-die qm-die-violet" style="right:-50px;top:110px;--die-size:300px;--die-rotate:9deg"><use href="#qm-d20" /></svg>
    <svg class="qm-die qm-die-gold" style="left:28px;top:136px;--die-size:96px;--die-rotate:-14deg"><use href="#qm-d4" /></svg>
    <svg class="qm-die qm-die-violet" style="left:-26px;top:42%;--die-size:170px;--die-rotate:13deg"><use href="#qm-d6" /></svg>
    <svg class="qm-die qm-die-gold" style="right:36px;bottom:70px;--die-size:150px;--die-rotate:-11deg"><use href="#qm-d10" /></svg>
    <svg class="qm-die qm-die-violet" style="left:54px;bottom:44px;--die-size:124px;--die-rotate:18deg"><use href="#qm-d8" /></svg>
    <svg class="qm-die qm-die-gold qm-die-extra" style="right:120px;top:46%;--die-size:84px;--die-rotate:-20deg"><use href="#qm-d6" /></svg>
    <svg class="qm-die qm-die-gold qm-die-extra" style="left:150px;bottom:300px;--die-size:72px;--die-rotate:24deg"><use href="#qm-d20" /></svg>
    <svg class="qm-die qm-die-violet qm-die-extra" style="right:200px;top:340px;--die-size:70px;--die-rotate:32deg"><use href="#qm-d4" /></svg>
    <svg class="qm-die qm-die-violet qm-die-extra" style="left:170px;top:290px;--die-size:80px;--die-rotate:-6deg"><use href="#qm-d10" /></svg>
    <svg class="qm-die qm-die-gold qm-die-extra" style="right:150px;bottom:330px;--die-size:64px;--die-rotate:-26deg"><use href="#qm-d8" /></svg>
    <!-- Centre: dice under the content, so the glass surfaces have something sharp
         passing behind them as the page scrolls. Spaced so no two strokes cross
         (the contrast check assumes a single die stroke under a card). -->
    <svg class="qm-die qm-die-violet" style="left:30%;top:22%;--die-size:180px;--die-rotate:-8deg"><use href="#qm-d8" /></svg>
    <svg class="qm-die qm-die-gold" style="left:56%;top:30%;--die-size:120px;--die-rotate:16deg"><use href="#qm-d4" /></svg>
    <svg class="qm-die qm-die-violet" style="left:40%;top:58%;--die-size:240px;--die-rotate:6deg"><use href="#qm-d20" /></svg>
    <svg class="qm-die qm-die-gold" style="left:68%;top:62%;--die-size:110px;--die-rotate:-22deg"><use href="#qm-d6" /></svg>
    <svg class="qm-die qm-die-gold" style="left:22%;top:72%;--die-size:100px;--die-rotate:28deg"><use href="#qm-d10" /></svg>
    <svg class="qm-die qm-die-violet" style="left:50%;top:12%;--die-size:90px;--die-rotate:-30deg"><use href="#qm-d6" /></svg>
    <svg class="qm-die qm-die-violet" style="left:70%;top:14%;--die-size:130px;--die-rotate:12deg"><use href="#qm-d10" /></svg>
  </div>
</template>
