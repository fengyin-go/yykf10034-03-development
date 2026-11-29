<template>
  <section class="coverage-panel" data-testid="coverage-workbench">
    <header class="coverage-head">
      <div>
        <h3>场边替补覆盖工作台</h3>
        <p class="page-desc">
          按比赛场地和时间安排替补医护；同一重叠时段只能给一场形成开赛资格。
          点击场次可追溯替补是谁、覆盖哪个时段、现在是否有效。
        </p>
      </div>
      <button class="btn" type="button" data-testid="coverage-refresh" @click="load">刷新</button>
    </header>

    <div class="stat-row">
      <article v-for="card in statCards" :key="card.label" class="stat-card">
        <span class="stat-label">{{ card.label }}</span>
        <strong class="stat-value">{{ card.value }}</strong>
      </article>
    </div>

    <p v-if="message" class="coverage-message" :class="{ error: messageError }" data-testid="coverage-message">
      {{ message }}
    </p>

    <div v-for="slot in slots" :key="`${slot.日期}-${slot.时段}`" class="coverage-slot">
      <h4 class="coverage-slot-title">{{ slot.日期 }} · {{ slot.时段 }}</h4>
      <div class="coverage-venues">
        <article
          v-for="venue in slot.venues"
          :key="`${slot.日期}-${slot.时段}-${venue.场地}`"
          class="coverage-venue"
        >
          <h5>{{ venue.场地 }}</h5>
          <table class="data-table compact">
            <thead>
              <tr>
                <th>对阵双方</th>
                <th>赛程状态</th>
                <th>替补医护</th>
                <th>凭据状态</th>
                <th>开赛资格</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="match in venue.场次"
                :key="`match-${match.id}`"
                :data-testid="`coverage-row-${match.id}`"
              >
                <td>
                  <button class="link" type="button" @click="openTrace(match.id)">
                    {{ match.对阵双方 || `赛程 ${match.id}` }}
                  </button>
                </td>
                <td>{{ match.赛程状态 }}</td>
                <td>{{ match.替补医护 || '—' }}</td>
                <td>{{ match.凭据状态 || '无凭据' }}</td>
                <td>
                  <span :class="match.凭据有效 ? 'tag-ok' : 'tag-bad'">
                    {{ match.凭据有效 ? '可确认' : '待确认' }}
                  </span>
                </td>
                <td class="row-actions">
                  <template v-if="match.赛程状态 === '待确认'">
                    <button
                      v-if="!match.凭据有效"
                      class="link"
                      type="button"
                      :data-testid="`pick-medic-${match.id}`"
                      @click="focusMedic(match.id)"
                    >
                      {{ medicChoice[match.id] ? `替补：${medicChoice[match.id]}` : '选择替补' }}
                    </button>
                    <select
                      v-if="medicEditor === match.id"
                      v-model="medicChoice[match.id]"
                      class="medic-select"
                      :data-testid="`medic-select-${match.id}`"
                    >
                      <option value="">选择替补</option>
                      <option v-for="medic in medics" :key="medic" :value="medic">{{ medic }}</option>
                    </select>
                    <button
                      v-if="!match.凭据有效"
                      class="link"
                      type="button"
                      :data-testid="`assign-${match.id}`"
                      @click="assign(match.id)"
                    >
                      安排替补
                    </button>
                    <button
                      class="link"
                      type="button"
                      :data-testid="`confirm-${match.id}`"
                      @click="confirm(match.id)"
                    >
                      确认开赛
                    </button>
                  </template>
                  <span v-else class="muted-text">—</span>
                </td>
              </tr>
              <tr v-if="!venue.场次.length">
                <td colspan="6" class="empty-state">该场地此时段暂无场次</td>
              </tr>
            </tbody>
          </table>
          <div v-if="venue.历史凭据.length" class="coverage-history">
            <span class="coverage-history-label">已改期的原时段凭据</span>
            <ul>
              <li v-for="item in venue.历史凭据" :key="`hist-${item.凭据编号}`">
                赛程 {{ item.关联赛程 }} · 替补「{{ item.替补医护 }}」覆盖 {{ item.覆盖时段 }} ·
                <span :class="item.凭据有效 ? 'tag-ok' : 'tag-bad'">{{ item.凭据有效 ? '有效' : '无效' }}</span>
                <span class="muted-text">（{{ item.有效性说明 }}）</span>
              </li>
            </ul>
          </div>
        </article>
      </div>
    </div>

    <div v-if="trace" class="coverage-trace" data-testid="coverage-trace">
      <header class="coverage-head">
        <h4>覆盖凭据追溯 · 赛程 {{ trace.schedule.id }}</h4>
        <button class="btn ghost" type="button" @click="trace = null">收起</button>
      </header>
      <p class="page-desc">
        {{ trace.schedule.关联赛事 }} · {{ trace.schedule.轮次 }} ·
        {{ trace.schedule.对阵双方 }} · {{ trace.schedule.比赛日期 }}
        {{ trace.schedule.比赛时间 }} {{ trace.schedule.比赛场地 }}
      </p>
      <p v-if="!trace.history.length" class="muted-text">该场次尚未登记替补安排。</p>
      <table v-else class="data-table compact">
        <thead>
          <tr>
            <th>凭据编号</th>
            <th>替补医护</th>
            <th>覆盖时段</th>
            <th>覆盖场地</th>
            <th>凭据状态</th>
            <th>现在是否有效</th>
            <th>说明</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="item in trace.history" :key="`trace-${item.id}`">
            <td>#{{ item.id }}</td>
            <td>{{ item.替补医护 }}</td>
            <td>{{ item.覆盖时段 }}</td>
            <td>{{ item.比赛场地 }}</td>
            <td>{{ item.status }}</td>
            <td>
              <span :class="item.有效 ? 'tag-ok' : 'tag-bad'">{{ item.有效 ? '有效' : '无效' }}</span>
            </td>
            <td>{{ item.有效性说明 }}</td>
          </tr>
        </tbody>
      </table>
      <p class="muted-text">
        赛程现在：{{ trace.schedule.比赛日期 }} {{ trace.schedule.比赛时间 }}
        {{ trace.schedule.比赛场地 }} · 状态 {{ trace.schedule.status }}
      </p>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  confirmScheduleWithCoverage,
  createCoverageArrangement,
  fetchCoverageCheck,
  fetchCoverageWorkbench,
} from '@/api/backend-service'

const slots = ref<any[]>([])
const medics = ref<string[]>([])
const stats = ref<Record<string, number>>({})
const medicChoice = ref<Record<number, string>>({})
const medicEditor = ref<number | null>(null)
const trace = ref<any | null>(null)
const message = ref('')
const messageError = ref(false)

const emit = defineEmits<{ changed: [] }>()
const notifyChanged = () => emit('changed')

const statCards = computed(() => [
  { label: '覆盖时段', value: stats.value['时段数'] ?? 0 },
  { label: '待排场次', value: stats.value['场次数'] ?? 0 },
  { label: '有效凭据', value: stats.value['有效凭据'] ?? 0 },
  { label: '替补冲突', value: stats.value['替补冲突'] ?? 0 },
  { label: '缺少凭据', value: stats.value['缺少凭据'] ?? 0 },
])

function notify(text: string, error = false) {
  message.value = text
  messageError.value = error
}

function focusMedic(scheduleId: number) {
  medicEditor.value = medicEditor.value === scheduleId ? null : scheduleId
}

async function load() {
  try {
    const payload = await fetchCoverageWorkbench()
    slots.value = payload.slots || []
    medics.value = payload.medics || []
    stats.value = payload.stats || {}
  } catch (error) {
    notify(error instanceof Error ? error.message : '替补视图读取失败', true)
  }
}

async function openTrace(scheduleId: number) {
  try {
    trace.value = await fetchCoverageCheck(scheduleId)
    const row = slots.value
      .flatMap((slot: any) => slot.venues)
      .flatMap((venue: any) => venue.场次)
      .find((match: any) => match.id === scheduleId)
    if (row) medicChoice.value[scheduleId] = row.替补医护 || medicChoice.value[scheduleId] || ''
  } catch (error) {
    notify(error instanceof Error ? error.message : '覆盖凭据读取失败', true)
  }
}

async function assign(scheduleId: number) {
  const medic = medicChoice.value[scheduleId]
  if (!medic) {
    notify('请先选择替补医护', true)
    return
  }
  try {
    const result = await createCoverageArrangement(scheduleId, medic)
    notify(result.message, !result.ok)
    medicEditor.value = null
    await load()
    notifyChanged()
    if (trace.value) await openTrace(scheduleId)
  } catch (error) {
    notify(error instanceof Error ? error.message : '替补安排提交失败', true)
  }
}

async function confirm(scheduleId: number) {
  try {
    const result = await confirmScheduleWithCoverage(scheduleId)
    notify(result.message, !result.ok)
    await load()
    notifyChanged()
    if (trace.value) await openTrace(scheduleId)
  } catch (error) {
    notify(error instanceof Error ? error.message : '确认开赛失败', true)
  }
}

onMounted(load)
</script>
