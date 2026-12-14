import { useId } from 'react'

interface Props {
  className?: string
}

/**
 * 可爱便便头像（暖橙主题 + 懒羊羊风格头顶卷毛 + 表情）。
 * 自带渐变与五官颜色，不依赖父容器的 currentColor，任意尺寸都清晰。
 */
export default function PoopAvatar({ className }: Props) {
  const id = useId()
  const grad = `poop-grad-${id}`
  return (
    <svg
      viewBox="0 0 64 64"
      className={className}
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id={grad} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#fdba74" />
          <stop offset="0.45" stopColor="#f97316" />
          <stop offset="1" stopColor="#c2410c" />
        </linearGradient>
      </defs>

      {/* 便便主体：三层堆叠 */}
      <ellipse cx="32" cy="51" rx="21" ry="10" fill={`url(#${grad})`} />
      <ellipse cx="32" cy="41" rx="17" ry="9" fill={`url(#${grad})`} />
      <ellipse cx="32" cy="32" rx="12" ry="7.5" fill={`url(#${grad})`} />

      {/* 头顶翘起的卷毛（懒羊羊风格） */}
      <path
        d="M32 24 C27 17 29 9 37 10 C33 15 34 20 37 24 Z"
        fill={`url(#${grad})`}
      />

      {/* 眼睛 */}
      <circle cx="27" cy="42" r="2" fill="#7c2d12" />
      <circle cx="37" cy="42" r="2" fill="#7c2d12" />

      {/* 圆框眼镜（博学感） */}
      <circle cx="27" cy="42" r="5.5" fill="#bae6fd" fillOpacity="0.3" stroke="#3f3f46" strokeWidth="1.7" />
      <circle cx="37" cy="42" r="5.5" fill="#bae6fd" fillOpacity="0.3" stroke="#3f3f46" strokeWidth="1.7" />
      <path d="M32.5 42 H31.5" stroke="#3f3f46" strokeWidth="1.7" strokeLinecap="round" />
      <path d="M21.5 41 L17.5 39.5" stroke="#3f3f46" strokeWidth="1.5" strokeLinecap="round" />
      <path d="M42.5 41 L46.5 39.5" stroke="#3f3f46" strokeWidth="1.5" strokeLinecap="round" />

      {/* 腮红 */}
      <circle cx="23" cy="46" r="2.2" fill="#fb7185" fillOpacity="0.55" />
      <circle cx="41" cy="46" r="2.2" fill="#fb7185" fillOpacity="0.55" />

      {/* 微笑 */}
      <path
        d="M28 48 Q32 51 36 48"
        stroke="#7c2d12"
        strokeWidth="1.6"
        fill="none"
        strokeLinecap="round"
      />
    </svg>
  )
}
