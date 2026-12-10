import { ICON_PATHS, type IconName } from './icons'

interface IconProps {
  name: IconName
  className?: string
}

/** 선 아이콘. 글자와 함께 쓰므로 보조기기에는 숨김(aria-hidden) */
export default function Icon({ name, className }: IconProps) {
  return (
    <svg
      className={`ic${className ? ` ${className}` : ''}`}
      viewBox="0 0 24 24"
      aria-hidden="true"
      focusable="false"
      dangerouslySetInnerHTML={{ __html: ICON_PATHS[name] }}
    />
  )
}
