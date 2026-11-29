import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import CoverageWorkbenchView from '@/views/CoverageWorkbenchView.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/coverage', name: 'coverage', component: CoverageWorkbenchView },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
