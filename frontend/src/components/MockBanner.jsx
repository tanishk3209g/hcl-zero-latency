import { USE_MOCK } from '../config'

export default function MockBanner() {
  if (!USE_MOCK) return null
  return (
    <div className="bg-amber-400 px-4 py-2 text-center text-sm font-semibold text-black">
      MOCK DATA: values shown are NOT from the annual reports
    </div>
  )
}