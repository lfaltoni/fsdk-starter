'use client'

import { initEnv } from 'fsdk-ts'
import type { ReactNode } from 'react'

// fsdk-ts reads no environment itself: the app injects its config once, at
// module eval (before any provider mounts or request fires). Without this every
// foundationRequest goes to a relative URL on the Next.js server (404), which is
// what happened after fsdk-ts dropped the old window.__FOUNDATION_URL__ global.
initEnv({
  foundationUrl: process.env.NEXT_PUBLIC_FOUNDATION_URL || 'http://localhost:5001',
  apiUrl: process.env.NEXT_PUBLIC_FOUNDATION_URL || 'http://localhost:5001',
  googleClientId: process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID || undefined,
})

export default function Providers({ children }: { children: ReactNode }) {
  return <>{children}</>
}
