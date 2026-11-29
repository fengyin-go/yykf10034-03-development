import { fetchJson, request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, OverviewResult, PageResult } from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}?${query}`)
  if (!response.ok) throw new Error('业务数据读取失败')
  return await response.json()
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

export async function fetchCrossModuleSnapshot(): Promise<any> {
  const response = await request('/api/_cross/snapshot')
  if (!response.ok) throw new Error('跨模块快照读取失败')
  return await response.json()
}

export async function executeDataFlow(
  flowName: string,
  params: string | null = null,
): Promise<any> {
  const response = await request('/api/_cross/dataflow', {
    method: 'POST',
    body: JSON.stringify({ action: flowName, remark: params || '' }),
  })
  return await response.json()
}

// ── 场边替补覆盖工作台 ──

export async function fetchCoverageWorkbench(): Promise<any> {
  return await fetchJson('/api/coverage/workbench')
}

export async function fetchCoverageCheck(scheduleId: number): Promise<any> {
  return await fetchJson(`/api/coverage/schedule/${scheduleId}/check`)
}

export async function fetchCoverageArrangements(
  params: { schedule_id?: number; medic?: string } = {},
): Promise<any> {
  const query = new URLSearchParams()
  if (params.schedule_id) query.set('schedule_id', String(params.schedule_id))
  if (params.medic) query.set('medic', params.medic)
  return await fetchJson(`/api/coverage/arrangements?${query.toString()}`)
}

export async function createCoverageArrangement(
  scheduleId: number,
  medic: string,
): Promise<ActionResult> {
  const response = await request('/api/coverage/arrangements', {
    method: 'POST',
    body: JSON.stringify({ values: { 关联赛程: scheduleId, 替补医护: medic } }),
  })
  return await response.json()
}

export async function confirmScheduleWithCoverage(
  scheduleId: number,
): Promise<ActionResult> {
  const response = await request(`/api/coverage/schedule/${scheduleId}/confirm`, {
    method: 'POST',
    body: JSON.stringify({ action: '确认开赛', remark: '赛事经理' }),
  })
  return await response.json()
}

export async function rescheduleMatch(
  scheduleId: number,
  values: { 比赛日期?: string; 比赛时间?: string; 比赛场地?: string },
): Promise<ActionResult> {
  const response = await request(`/api/coverage/schedule/${scheduleId}/reschedule`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}
