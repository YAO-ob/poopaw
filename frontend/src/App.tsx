import { Routes, Route, Navigate } from 'react-router-dom'
import Layout from './components/Layout'
import Dashboard from './pages/Dashboard'
import RealtimeAnalysis from './pages/RealtimeAnalysis'
import History from './pages/History'
import Trend from './pages/Trend'
import Alerts from './pages/Alerts'
import AIChat from './pages/AIChat'
import Diary from './pages/Diary'
import Cats from './pages/Cats'
import Settings from './pages/Settings'

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<Dashboard />} />
        <Route path="/realtime" element={<RealtimeAnalysis />} />
        <Route path="/history" element={<History />} />
        <Route path="/trend" element={<Trend />} />
        <Route path="/alerts" element={<Alerts />} />
        <Route path="/chat" element={<AIChat />} />
        <Route path="/diary" element={<Diary />} />
        <Route path="/cats" element={<Cats />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
