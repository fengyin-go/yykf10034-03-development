<template>
  <section class="page">
    <header class="page-head">
      <div>
        <h2>场边替补</h2>
        <p class="page-desc">
          值班医疗协调人按比赛场地和时间安排场边替补；赛前确认开赛时读取这里签发的覆盖凭据。
        </p>
      </div>
      <RouterLink class="btn" to="/medical">回到医疗保障</RouterLink>
    </header>
    <CoveragePanel />
  </section>
</template>

<script setup lang="ts">
import CoveragePanel from '@/views/CoveragePanel.vue'
</script>
