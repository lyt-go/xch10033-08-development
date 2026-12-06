<template>
  <section class="page" data-module="chapter_revision">
    <header class="page-head">
      <div>
        <h2>章节退改联</h2>
        <p class="page-desc">
          技术评审分章节退改，编制人回到当次申请逐处补证；旧章节拆分后的每个独立部分按稳定标识逐处复核，
          不按相似章节名称自动确认；原退改意见只保留一项最终关闭结果。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-issue" type="button" @click="openIssue">开立退改联</button>
        <button class="btn" data-testid="open-scope" type="button" @click="openScope">按原方案号查核准范围</button>
      </div>
    </header>

    <div class="stat-row">
      <article class="stat-card">
        <span class="stat-label">退改联总数</span>
        <strong class="stat-value">{{ rows.length }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">补证中（有待办）</span>
        <strong class="stat-value">{{ rows.filter((r) => r.status === '补证中').length }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">已关闭（唯一关闭结果）</span>
        <strong class="stat-value">{{ rows.filter((r) => r.status === '已关闭').length }}</strong>
      </article>
    </div>

    <div class="table-scroll">
      <table class="data-table">
        <thead>
          <tr>
            <th>退改联编号</th>
            <th>关联评审/方案</th>
            <th>原章节位置与意见</th>
            <th>新版章节（拆分部分）</th>
            <th>待补证部分</th>
            <th>已通过部分</th>
            <th>状态</th>
            <th>办理</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`" :data-status="String(row.status)">
            <td>{{ row['退改联编号'] }}</td>
            <td>
              <div>{{ row['关联评审'] }}</div>
              <div class="muted">{{ row['关联方案'] }}</div>
            </td>
            <td>
              <div>{{ row['原章节位置'] }}</div>
              <div class="muted">{{ row['原意见摘要'] }}</div>
            </td>
            <td>{{ row['新版章节'] }}</td>
            <td>{{ row['待补证部分'] || '—' }}</td>
            <td>{{ row['已通过部分'] || '—' }}</td>
            <td>{{ row.status }}</td>
            <td class="row-actions">
              <button class="link" type="button" :data-testid="`detail-${row.id}`" @click="openDetail(row.id)">
                查看逐处状态
              </button>
            </td>
          </tr>
          <tr v-if="!rows.length">
            <td colspan="8" class="empty-state">暂无章节退改联</td>
          </tr>
        </tbody>
      </table>
    </div>

    <footer class="page-foot">
      <span>共 {{ rows.length }} 张退改联</span>
      <span v-if="message" :class="messageOk ? '' : 'error-text'">{{ message }}</span>
    </footer>

    <!-- 开立退改联 -->
    <div v-if="issueOpen" class="modal-backdrop" data-testid="issue-modal">
      <form class="modal" @submit.prevent="submitIssue">
        <h3>开立章节退改联</h3>
        <label class="create-field"><span>关联评审编号</span>
          <input v-model="issueForm.关联评审" data-testid="issue-review" required />
        </label>
        <label class="create-field"><span>关联方案原号（如 REMEDY-003）</span>
          <input v-model="issueForm.关联方案" data-testid="issue-plan" required />
        </label>
        <label class="create-field"><span>原意见摘要</span>
          <input v-model="issueForm.原意见摘要" data-testid="issue-opinion" required />
        </label>
        <label class="create-field"><span>原章节位置（历史留存）</span>
          <input v-model="issueForm.原章节位置" data-testid="issue-origin" required />
        </label>

        <div class="section-editor">
          <div class="section-editor-head">
            <strong>新版拆分章节（每个部分独立追踪复核）</strong>
            <button class="btn" type="button" @click="addSection">添加部分</button>
          </div>
          <div v-for="(item, index) in issueForm.sections" :key="index" class="section-row">
            <input v-model="item.section_key" placeholder="稳定标识 SEC-xxx" required />
            <input v-model="item.section_name" placeholder="章节名称" required />
            <input v-model="item.history_evidence" placeholder="历史证据快照" />
            <button class="btn ghost" type="button" @click="issueForm.sections.splice(index, 1)">移除</button>
          </div>
        </div>

        <div class="page-actions">
          <button class="btn" type="button" @click="issueOpen = false">取消</button>
          <button class="btn primary" data-testid="submit-issue" type="submit" :disabled="busy">
            {{ busy ? '提交中…' : '确认开立' }}
          </button>
        </div>
      </form>
    </div>

    <!-- 退改联详情：逐处补证/复核 -->
    <div v-if="detailTicket" class="modal-backdrop" data-testid="detail-modal">
      <div class="modal modal-wide">
        <h3>{{ detailTicket['退改联编号'] }} · 逐处补证与复核</h3>
        <p class="muted">
          原章节位置：{{ detailTicket['原章节位置'] }} ｜ 原意见：{{ detailTicket['原意见摘要'] }}
        </p>

        <table class="data-table">
          <thead>
            <tr>
              <th>部分标识</th>
              <th>章节名称</th>
              <th>状态</th>
              <th>补证轮次</th>
              <th>历史证据与补证</th>
              <th>复核记录</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="section in detailTicket.sections" :key="section.section_key">
              <td>{{ section.section_key }}</td>
              <td>{{ section.section_name }}</td>
              <td :data-testid="`state-${section.section_key}`">{{ section.state }}</td>
              <td>{{ section.round }}</td>
              <td class="evidence-cell">
                <div v-for="ev in section.history_evidence" :key="`h-${ev.round}`" class="evidence history">
                  ［历史证据·第{{ ev.round }}轮］{{ ev.content }}
                </div>
                <div v-for="sup in section.supplements" :key="`s-${sup.round}`" class="evidence">
                  ［补证·第{{ sup.round }}轮］{{ sup.content }}
                </div>
              </td>
              <td class="evidence-cell">
                <div v-for="(rv, i) in section.reviews" :key="`r-${i}`" class="evidence">
                  ［复核{{ rv.result }}］{{ rv.comment }}（{{ rv.reviewer }}）
                </div>
                <div v-if="section.approved_scope" class="permit">核准范围：{{ section.approved_scope }}</div>
              </td>
              <td class="row-actions">
                <button
                  class="link" type="button"
                  :data-testid="`supp-${section.section_key}`"
                  :disabled="!!detailTicket.closure"
                  @click="openSupplement(section)"
                >补证</button>
                <button
                  class="link" type="button"
                  :data-testid="`rev-${section.section_key}`"
                  :disabled="!!detailTicket.closure"
                  @click="toggleReviewPick(section.section_key)"
                >加入复核</button>
              </td>
            </tr>
          </tbody>
        </table>

        <div v-if="!detailTicket.closure" class="review-bar">
          <div>
            本次复核覆盖：
            <strong>{{ reviewPick.length ? reviewPick.join('、') : '未选择（须按标识逐处选择，不自动匹配名称）' }}</strong>
          </div>
          <label class="create-field inline"><span>评审员</span>
            <input v-model="reviewForm.reviewer" placeholder="评审员" />
          </label>
          <label class="create-field inline"><span>核准工作范围</span>
            <input v-model="reviewForm.scope" placeholder="如：墙体材料备料" />
          </label>
          <label class="create-field inline"><span>复核意见</span>
            <input v-model="reviewForm.comment" placeholder="复核意见" />
          </label>
          <button class="btn primary" type="button" data-testid="review-pass" :disabled="!reviewPick.length" @click="submitReview(true)">
            复核通过
          </button>
          <button class="btn" type="button" data-testid="review-reject" :disabled="!reviewPick.length" @click="submitReview(false)">
            退回补证
          </button>
          <button class="btn" type="button" data-testid="close-ticket" @click="submitClose">最终关闭（仅一次）</button>
        </div>
        <p v-else class="closure-box">
          最终关闭结果（唯一）：{{ detailTicket.closure.result }}
          <span class="muted">｜ {{ detailTicket.closure.closer }} {{ detailTicket.closure.comment }}</span>
        </p>

        <div class="page-actions">
          <button class="btn" type="button" @click="detailTicket = null">关闭窗口</button>
        </div>
      </div>
    </div>

    <!-- 补证弹窗 -->
    <div v-if="suppTarget" class="modal-backdrop" data-testid="supplement-modal">
      <form class="modal" @submit.prevent="submitSupplement">
        <h3>补证：{{ suppTarget.section_name }}（{{ suppTarget.section_key }}）</h3>
        <p class="muted">在原审批点继续办理；历史证据保留，本次补证按轮次追加。</p>
        <label class="create-field"><span>补证内容</span>
          <textarea v-model="suppForm.evidence" rows="4" data-testid="supp-evidence" required></textarea>
        </label>
        <label class="create-field"><span>提交人</span>
          <input v-model="suppForm.submitter" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="suppTarget = null">取消</button>
          <button class="btn primary" data-testid="submit-supp" type="submit" :disabled="busy">提交补证</button>
        </div>
      </form>
    </div>

    <!-- 原方案号核准范围查询 -->
    <div v-if="scopeOpen" class="modal-backdrop" data-testid="scope-modal">
      <div class="modal modal-wide">
        <h3>按原方案号查询实际核准范围</h3>
        <form class="filter-bar" @submit.prevent="loadScope">
          <label class="filter-item"><span>原方案号</span>
            <input v-model="scopeQuery" data-testid="scope-input" placeholder="REMEDY-003" required />
          </label>
          <button class="btn primary" data-testid="scope-query" type="submit">查询</button>
        </form>
        <template v-if="scopeResult">
          <p :class="scopeResult.plan_approvable ? '' : 'error-text'">{{ scopeResult.blocking_reason }}</p>
          <h4>可领取备料许可（仅含已复核通过部分）</h4>
          <table class="data-table">
            <thead><tr><th>退改联</th><th>部分标识</th><th>许可范围</th><th>依据</th></tr></thead>
            <tbody>
              <tr v-for="permit in scopeResult.material_permits" :key="String(permit.section_key)">
                <td>{{ permit.ticket }}</td>
                <td>{{ permit.section_key }}</td>
                <td>{{ permit.scope }}</td>
                <td>{{ permit.basis }}</td>
              </tr>
              <tr v-if="!scopeResult.material_permits.length">
                <td colspan="4" class="empty-state">暂无有依据的备料许可</td>
              </tr>
            </tbody>
          </table>
          <h4>仍待补证/核查部分</h4>
          <table class="data-table">
            <thead><tr><th>退改联</th><th>部分标识</th><th>章节名称</th><th>状态</th></tr></thead>
            <tbody>
              <tr v-for="item in scopeResult.pending_sections" :key="String(item.section_key)">
                <td>{{ item.ticket }}</td>
                <td>{{ item.section_key }}</td>
                <td>{{ item.section_name }}</td>
                <td>{{ item.state }}</td>
              </tr>
              <tr v-if="!scopeResult.pending_sections.length">
                <td colspan="4" class="empty-state">全部隔离部分均已复核通过</td>
              </tr>
            </tbody>
          </table>
        </template>
        <div class="page-actions">
          <button class="btn" type="button" @click="scopeOpen = false">关闭</button>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import {
  closeRevisionTicket,
  fetchPlanScope,
  issueRevisionTicket,
  listEntries,
  reviewSections,
  supplementSection,
  type PlanScope,
  type SectionInput,
} from '@/api/backend-service'
import type { EntryRow } from '@/data/types'

type SectionDetail = {
  section_key: string
  section_name: string
  state: string
  round: number
  history_evidence: Array<{ round: number; kind: string; content: string }>
  supplements: Array<{ round: number; content: string; submitter: string }>
  reviews: Array<{ reviewer: string; comment: string; result: string; sections: string[] }>
  approved_scope: string | null
}

type TicketDetail = EntryRow & {
  sections: SectionDetail[]
  closure: { result: string; closer: string; comment: string } | null
}

const rows = ref<EntryRow[]>([])
const message = ref('')
const messageOk = ref(true)
const busy = ref(false)

const issueOpen = ref(false)
const issueForm = ref<{
  关联评审: string
  关联方案: string
  原意见摘要: string
  原章节位置: string
  sections: SectionInput[]
}>({
  关联评审: '',
  关联方案: '',
  原意见摘要: '',
  原章节位置: '',
  sections: [
    { section_key: 'SEC-WALL', section_name: '墙体隔离', history_evidence: '' },
    { section_key: 'SEC-DRAIN', section_name: '排水隔离', history_evidence: '' },
  ],
})

const detailTicket = ref<TicketDetail | null>(null)
const reviewPick = ref<string[]>([])
const reviewForm = ref({ reviewer: '', comment: '', scope: '' })

const suppTarget = ref<SectionDetail | null>(null)
const suppForm = ref({ evidence: '', submitter: '' })

const scopeOpen = ref(false)
const scopeQuery = ref('REMEDY-003')
const scopeResult = ref<PlanScope | null>(null)

function flash(text: string, ok = true) {
  message.value = text
  messageOk.value = ok
}

async function reload() {
  const payload = await listEntries('chapter_revision')
  rows.value = payload.items
}

function openIssue() {
  issueOpen.value = true
}

function addSection() {
  issueForm.value.sections.push({ section_key: '', section_name: '', history_evidence: '' })
}

async function submitIssue() {
  busy.value = true
  try {
    const result = await issueRevisionTicket({
      ...issueForm.value,
      sections: issueForm.value.sections.filter((item) => item.section_key && item.section_name),
    })
    flash(result.message, result.ok)
    if (result.ok) issueOpen.value = false
    await reload()
  } finally {
    busy.value = false
  }
}

async function openDetail(id: number) {
  const response = await fetch(`/api/chapter_revision/${id}`)
  if (!response.ok) {
    flash('退改联详情读取失败', false)
    return
  }
  detailTicket.value = (await response.json()) as TicketDetail
  reviewPick.value = []
}

function toggleReviewPick(key: string) {
  const idx = reviewPick.value.indexOf(key)
  if (idx >= 0) reviewPick.value.splice(idx, 1)
  else reviewPick.value.push(key)
}

function openSupplement(section: SectionDetail) {
  suppTarget.value = section
  suppForm.value = { evidence: '', submitter: '' }
}

async function submitSupplement() {
  if (!detailTicket.value || !suppTarget.value) return
  busy.value = true
  try {
    const result = await supplementSection(Number(detailTicket.value.id), {
      section_key: suppTarget.value.section_key,
      evidence: suppForm.value.evidence,
      submitter: suppForm.value.submitter,
    })
    flash(result.message, result.ok)
    if (result.ok) {
      suppTarget.value = null
      await openDetail(Number(detailTicket.value.id))
      await reload()
    }
  } finally {
    busy.value = false
  }
}

async function submitReview(passed: boolean) {
  if (!detailTicket.value) return
  const result = await reviewSections(Number(detailTicket.value.id), {
    section_keys: [...reviewPick.value],
    passed,
    reviewer: reviewForm.value.reviewer,
    comment: reviewForm.value.comment,
    scope: reviewForm.value.scope,
  })
  flash(result.message, result.ok)
  if (result.ok) {
    reviewPick.value = []
    await openDetail(Number(detailTicket.value.id))
    await reload()
  }
}

async function submitClose() {
  if (!detailTicket.value) return
  const result = await closeRevisionTicket(Number(detailTicket.value.id), {
    closer: reviewForm.value.reviewer || '评审员',
    comment: reviewForm.value.comment,
  })
  flash(result.message, result.ok)
  if (result.ok) {
    await openDetail(Number(detailTicket.value.id))
    await reload()
  }
}

function openScope() {
  scopeOpen.value = true
  scopeResult.value = null
}

async function loadScope() {
  scopeResult.value = await fetchPlanScope(scopeQuery.value.trim())
}

onMounted(reload)
</script>

<style scoped>
.modal-wide { width: min(960px, 100%); }
.muted { color: #667085; font-size: 12px; }
.section-editor { border: 1px solid var(--border); border-radius: 8px; padding: 10px; margin-bottom: 12px; }
.section-editor-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }
.section-row { display: grid; grid-template-columns: 1fr 1fr 2fr auto; gap: 8px; margin-bottom: 8px; }
.section-row input { padding: 6px 8px; border: 1px solid var(--border); border-radius: 6px; }
.evidence-cell { max-width: 280px; }
.evidence { font-size: 12px; margin-bottom: 4px; }
.evidence.history { color: #7a4f01; }
.permit { font-size: 12px; color: #067647; margin-top: 4px; }
.review-bar { display: flex; flex-wrap: wrap; gap: 10px; align-items: flex-end; margin: 14px 0; padding: 12px; background: #f8fafc; border-radius: 8px; }
.create-field.inline { display: flex; flex-direction: column; gap: 4px; }
.create-field.inline input { padding: 6px 8px; border: 1px solid var(--border); border-radius: 6px; }
.closure-box { padding: 10px 12px; background: #ecfdf3; border: 1px solid #a6f4c5; border-radius: 8px; }
textarea { width: 100%; box-sizing: border-box; border: 1px solid var(--border); border-radius: 6px; padding: 8px; }
h4 { margin: 14px 0 6px; }
</style>
