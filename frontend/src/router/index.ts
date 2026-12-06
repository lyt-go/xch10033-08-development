import { createRouter, createWebHistory } from 'vue-router'

import ChapterRevisionView from '@/views/ChapterRevisionView.vue'
import Overview from '@/views/Overview.vue'
import SoilPollutionDashboard from '@/views/SoilPollutionDashboard.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/dashboard', name: 'dashboard', component: SoilPollutionDashboard },
    // 章节退改联有分章节补证/复核专属界面，须在通配模块路由之前注册
    { path: '/chapter_revision', name: 'chapter_revision', component: ChapterRevisionView },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
