import {defineConfig} from 'vite'
const target='http://127.0.0.1:8000'
const proxy={
  '/auth/':{target,changeOrigin:false},
  '/admin/':{target,changeOrigin:false},
  '/r':{target,changeOrigin:false},
  '^/(?!(?:login|signup|verify-email|setup-mfa|verify-login-code|forgot-password|reset-password|accept-invite|workspaces|links|security|account|api|backend-api|auth|admin|r)(?:/|$))([a-z0-9][a-z0-9_-]{1,30}[a-z0-9])$':{
    target,
    changeOrigin:false,
    rewrite:path=>`/r${path}`
  },
  '/backend-api':{target,changeOrigin:true,rewrite:path=>path.replace(/^\/backend-api/,'')}
}
export default defineConfig({server:{host:'localhost',port:5173,strictPort:true,proxy},preview:{host:'localhost',port:5173,strictPort:true,proxy}})
