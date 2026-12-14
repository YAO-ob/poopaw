import { Cat } from 'lucide-react'
import { API_ROOT } from '../config'

/**
 * 猫咪头像：有 avatar_url 时展示图片（拼 API_ROOT），否则用默认图标占位。
 * 放宽入参类型，既能接收完整 CatOut，也能接收档案弹窗里的部分对象预览。
 */
export default function CatAvatar({
  cat,
  size = 36,
  className = '',
}: {
  cat: { avatar_url: string | null; cat_name?: string } | null
  size?: number
  className?: string
}) {
  const src = cat?.avatar_url ? `${API_ROOT}${cat.avatar_url}` : ''
  const dim = { width: size, height: size }

  if (src) {
    return (
      <img
        src={src}
        alt={cat?.cat_name ?? '猫咪头像'}
        style={dim}
        className={`rounded-full object-cover ${className}`}
      />
    )
  }
  return (
    <div
      style={dim}
      className={`flex shrink-0 items-center justify-center rounded-full bg-brand-100 text-brand-500 ${className}`}
    >
      <Cat style={{ width: size * 0.55, height: size * 0.55 }} />
    </div>
  )
}
