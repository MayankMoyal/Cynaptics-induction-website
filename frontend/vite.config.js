import { defineConfig } from 'vite'
import tailwindcss from '@tailwindcss/vite'
export default defineConfig({
 base:process.env.VITE_BASE || '/',
 plugins:[tailwindcss()],
 oxc:{jsx:{runtime:'automatic'}},
 build:{rollupOptions:{input:{portal:'index.html',console:'admin.html'}}}
})
