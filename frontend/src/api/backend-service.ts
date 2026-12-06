import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, OverviewResult, PageResult } from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters)
  query.set('size', '200')
  const items: EntryRow[] = []
  for (let page = 1; ; page++) {
    query.set('page', String(page))
    const response = await request(`/api/${key}?${query}`)
    if (!response.ok) throw new Error('业务数据读取失败')
    const result: PageResult = await response.json()
    items.push(...result.items)
    if (!result.items.length || items.length >= result.total) {
      return { ...result, items, total: items.length }
    }
  }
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

// ========== 章节退改联专属接口 ==========

export type SectionInput = {
  section_key: string
  section_name: string
  history_evidence?: string
}

export type ActionEnvelope = {
  ok: boolean
  message: string
  entry?: EntryRow
}

async function postJson(path: string, payload: unknown): Promise<ActionEnvelope> {
  const response = await request(path, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
  return (await response.json()) as ActionEnvelope
}

export function issueRevisionTicket(payload: {
  关联评审: string
  关联方案: string
  原意见摘要: string
  原章节位置: string
  sections: SectionInput[]
  开立日期?: string
  备注说明?: string
}): Promise<ActionEnvelope> {
  return postJson('/api/chapter-revision/tickets', payload)
}

export function supplementSection(
  ticketId: number,
  payload: { section_key: string; evidence: string; submitter?: string },
): Promise<ActionEnvelope> {
  return postJson(`/api/chapter-revision/tickets/${ticketId}/supplement`, payload)
}

export function reviewSections(
  ticketId: number,
  payload: { section_keys: string[]; passed: boolean; reviewer?: string; comment?: string; scope?: string },
): Promise<ActionEnvelope> {
  return postJson(`/api/chapter-revision/tickets/${ticketId}/review`, payload)
}

export function closeRevisionTicket(
  ticketId: number,
  payload: { closer?: string; comment?: string },
): Promise<ActionEnvelope> {
  return postJson(`/api/chapter-revision/tickets/${ticketId}/close`, payload)
}

export type PlanScope = {
  plan_ref: string
  ticket_count: number
  approved_sections: Array<Record<string, unknown>>
  pending_sections: Array<Record<string, unknown>>
  material_permits: Array<Record<string, unknown>>
  plan_approvable: boolean
  blocking_reason: string
  closed: boolean
}

export async function fetchPlanScope(planRef: string): Promise<PlanScope> {
  const response = await request(
    `/api/chapter-revision/plan-scope?plan_ref=${encodeURIComponent(planRef)}`,
  )
  if (!response.ok) throw new Error('核准范围读取失败')
  return (await response.json()) as PlanScope
}
