/** 27 · 31 · 32 큰 그림(꾸밈 그림, 프로토타입 hero) */
export default function Hero({ src, ratio = '16 / 9', label = '나들이 그림' }: { src: string; ratio?: string; label?: string }) {
  return (
    <div
      role="img"
      aria-label={label}
      style={{
        backgroundImage: `url('${src}')`,
        backgroundSize: 'cover',
        backgroundPosition: 'center',
        aspectRatio: ratio,
        borderRadius: 'var(--radius-lg)',
        backgroundColor: 'var(--surface-sunken)',
      }}
    />
  )
}
