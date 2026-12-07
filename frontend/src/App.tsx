import { Routes, Route, Navigate } from 'react-router-dom'
import Layout from './components/Layout'
import RealtimeAnalysis from './pages/RealtimeAnalysis'
import History from './pages/History'
import Trend from './pages/Trend'
import Alerts from './pages/Alerts'

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<RealtimeAnalysis />} />
        <Route path="/history" element={<History />} />
        <Route path="/trend" element={<Trend />} />
        <Route path="/alerts" element={<Alerts />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
