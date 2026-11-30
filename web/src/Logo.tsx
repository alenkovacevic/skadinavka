/** The Skandinavka mark: three filled squares and one open square. Uses currentColor. */
export function LogoMark({ size = 22 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 22 22" aria-hidden="true">
      <rect x="0" y="0" width="10" height="10" fill="currentColor" />
      <rect x="12" y="0" width="10" height="10" fill="currentColor" />
      <rect x="0" y="12" width="10" height="10" fill="currentColor" />
      <rect x="12.75" y="12.75" width="8.5" height="8.5" fill="none" stroke="currentColor" strokeWidth="1.5" />
    </svg>
  )
}

/** The site's official address, printed on paper regardless of where the page is served from. */
export const SITE_HOST = 'skandinavka.com'
