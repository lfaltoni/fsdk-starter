import type { Metadata } from 'next'
import './globals.css'
import Providers from './providers'

export const metadata: Metadata = {
  title: 'FSDK Starter',
  description: 'Foundation SDK template application',
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-gray-50 text-gray-900 antialiased">
        <script
          dangerouslySetInnerHTML={{
            __html: `
              window.__ENABLE_BILLING__ = "${process.env.NEXT_PUBLIC_ENABLE_BILLING || 'false'}";
            `,
          }}
        />
        <Providers>{children}</Providers>
      </body>
    </html>
  )
}
