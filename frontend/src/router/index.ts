import { createRouter, createWebHistory } from 'vue-router'
import Layout from '@/components/Layout.vue'
import Projects from '@/views/Projects.vue'
import Home from '@/views/Home.vue'
import Module1 from '@/views/Module1.vue'
import Module2 from '@/views/Module2.vue'
import Module3 from '@/views/Module3.vue'
import Module4 from '@/views/Module4.vue'
import Module5 from '@/views/Module5.vue'
import Module6 from '@/views/Module6.vue'
import Module6Result from '@/views/Module6Result.vue'
import ModuleNoiseLibrary from '@/views/ModuleNoiseLibrary.vue'
import ModuleNoiseSpectrum from '@/views/ModuleNoiseSpectrum.vue'
import ModuleTextNoise from '@/views/ModuleTextNoise.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/',
      component: Projects,
    },
    {
      path: '/project/:projectId',
      component: Layout,
      children: [
        { path: '', component: Home },
        { path: 'module1', component: Module1 },
        { path: 'module2', component: Module2 },
        { path: 'module3', component: Module3 },
        { path: 'module4', component: Module4 },
        { path: 'module5', component: Module5 },
        { path: 'module6', component: Module6 },
        { path: 'module6/result', component: Module6Result },
        { path: 'moduleNoise', component: ModuleNoiseLibrary },
        { path: 'moduleNoise/spectrum', component: ModuleNoiseSpectrum },
        { path: 'moduleNoise/text', component: ModuleTextNoise },
      ],
    },
  ],
})

export default router
