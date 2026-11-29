<template>
  <section class="coverage-panel" data-testid="schedule-coverage-check">
    <header class="coverage-head">
      <div>
        <h3>开赛覆盖凭据核对</h3>
        <p class="page-desc">
          赛事经理确认开赛前读取医疗保障给出的覆盖凭据；
          凭据关联的比赛地点和时段都对上才可确认，没有可用凭据的场次留在待确认。
        </p>
      </div>
      <button class="btn" type="button" data-testid="schedule-check-refresh" @click="load">
        刷新核对
      </button>
    </header>

    <p v-if="message" class="coverage-message" :class="{ error: messageError }" data-testid="schedule-check-message">
      {{ message }}
    </p>

    <table class="data-table" data-testid="schedule-check-table">
      <thead>
        <tr>
          <th>场次</th>
          <th>比赛地点与时段</th>
          <th>替补医护</th>
          <th>覆盖凭据</th>
          <th>凭据是否有效</th>
          <th>赛程状态</th>
          <th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="item in checks"
          :key="`check-${item.schedule.id}`"
          :data-testid="`schedule-check-${item.schedule.id}`"
        >
          <td>
            <strong>{{ item.schedule.对阵双方 || `赛程 ${item.schedule.id}` }}</strong>
            <div class="muted-text">{{ item.schedule.关联赛事 }} · {{ item.schedule.轮次 }}</div>
          </td>
          <td>
            {{ item.schedule.比赛场地 }}<br />
            <span class="muted-text">{{ item.schedule.比赛日期 }} {{ item.schedule.比赛时间 }}</span>
          </td>
          <td>{{ item.credential?.替补医护 || '—' }}</td>
          <td>
            <template v-if="item.credential">
              #{{ item.credential.id }} · {{ item.credential.status }}<br />
              <span class="muted-text">覆盖 {{ item.credential.覆盖时段 }}</span>
            </template>
            <span v-else class="muted-text">无</span>
          </td>
          <td>
            <span :class="item.can_confirm ? 'tag-ok' : 'tag-bad'">
              {{ item.can_confirm ? '有效，可确认' : '不可用' }}
            </span>
            <div class="muted-text">{{ item.reason }}</div>
          </td>
          <td>{{ item.schedule.status }}</td>
          <td>
            <button
              v-if="item.schedule.status !== '已结束'"
              class="link"
              type="button"
              :data-testid="`schedule-confirm-${item.schedule.id}`"
              @click="confirm(item.schedule.id)"
            >
              确认开赛
            </button>
            <button
              class="link"
              type="button"
              :data-testid="`schedule-reschedule-${item.schedule.id}`"
              @click="openReschedule(item)"
            >
              调整到下午
            </button>
          </td>
        </tr>
      </tbody>
    </table>

    <div v-if="rescheduleTarget" class="modal-backdrop" data-testid="reschedule-modal">
      <form class="modal" @submit.prevent="submitReschedule">
        <h3>调整比赛时间与场地</h3>
        <p class="page-desc">
          原时段覆盖凭据会保留可查，但调整后不能再用于新时段开赛。
        </p>
        <label class="create-field">
          <span>比赛日期</span>
          <input v-model="rescheduleValues.比赛日期" data-testid="reschedule-date" required />
        </label>
        <label class="create-field">
          <span>比赛时间</span>
          <input v-model="rescheduleValues.比赛时间" data-testid="reschedule-time" placeholder="14:00-15:30" required />
        </label>
        <label class="create-field">
          <span>比赛场地</span>
          <input v-model="rescheduleValues.比赛场地" data-testid="reschedule-venue" required />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="rescheduleTarget = null">取消</button>
          <button class="btn primary" type="submit" data-testid="reschedule-submit">确认调整</button>
        </div>
      </form>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import {
  confirmScheduleWithCoverage,
  fetchCoverageCheck,
  listEntries,
  rescheduleMatch,
} from '@/api/backend-service'

const checks = ref<any[]>([])
const message = ref('')
const messageError = ref(false)
const rescheduleTarget = ref<any | null>(null)
const rescheduleValues = ref({ 比赛日期: '', 比赛时间: '', 比赛场地: '' })

const emit = defineEmits<{ changed: [] }>()

function notify(text: string, error = false) {
  message.value = text
  messageError.value = error
}

async function load() {
  try {
    const payload = await listEntries('schedule', {})
    const results = await Promise.all(
      payload.items.map((row: any) => fetchCoverageCheck(Number(row.id))),
    )
    checks.value = results
  } catch (error) {
    notify(error instanceof Error ? error.message : '赛程确认核对读取失败', true)
  }
}

async function confirm(scheduleId: number) {
  try {
    const result = await confirmScheduleWithCoverage(scheduleId)
    notify(result.message, !result.ok)
    await load()
    emit('changed')
  } catch (error) {
    notify(error instanceof Error ? error.message : '确认开赛失败', true)
  }
}

function openReschedule(item: any) {
  rescheduleTarget.value = item
  rescheduleValues.value = {
    比赛日期: item.schedule.比赛日期,
    比赛时间: item.schedule.比赛时间,
    比赛场地: item.schedule.比赛场地,
  }
  // 默认挪到下午同一场地：上午场次顺延到 15:00 起，减少手工调整
  const slot = String(item.schedule.比赛时间 || '')
  const match = slot.match(/^([01]\d|2[0-3]):(\d{2})-([01]\d|2[0-3]):(\d{2})$/)
  if (match && Number(match[1]) < 12) {
    const start = Number(match[1]) + 6
    const end = Number(match[3]) + 6
    rescheduleValues.value.比赛时间 = `${String(start).padStart(2, '0')}:${match[2]}-${String(end).padStart(2, '0')}:${match[4]}`
  }
}

async function submitReschedule() {
  if (!rescheduleTarget.value) return
  const scheduleId = Number(rescheduleTarget.value.schedule.id)
  try {
    const result = await rescheduleMatch(scheduleId, rescheduleValues.value)
    notify(result.message, !result.ok)
    rescheduleTarget.value = null
    await load()
    emit('changed')
  } catch (error) {
    notify(error instanceof Error ? error.message : '调整时间失败', true)
  }
}

onMounted(load)
</script>
