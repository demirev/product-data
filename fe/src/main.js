import { createApp } from 'vue'

import App from './App.vue'
import router from './router.js'
import '@fontsource/ibm-plex-sans/400.css'
import '@fontsource/ibm-plex-sans/500.css'
import '@fontsource/ibm-plex-sans/600.css'
import '@fontsource/ibm-plex-sans/700.css'
import '@fontsource/ibm-plex-mono/400.css'
import '@fontsource/ibm-plex-mono/500.css'
import '@fontsource/ibm-plex-mono/600.css'
import './styles.css'

router.afterEach((to) => {
	document.title = `${to.meta.title || 'Explorer'} · Product Release Explorer`
})

createApp(App).use(router).mount('#app')
