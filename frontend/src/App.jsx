import { lazy, Suspense } from "react";
import { Route, Routes } from "react-router-dom";
import Layout from "./components/common/Layout.jsx";
import ProtectedRoute from "./components/common/ProtectedRoute.jsx";
import ChatPage from "./pages/ChatPage.jsx";
import LoginPage from "./pages/LoginPage.jsx";
import NotFoundPage from "./pages/NotFoundPage.jsx";
import DocumentsPage from "./pages/DocumentsPage.jsx";
import MemoryPage from "./pages/MemoryPage.jsx";
import ResearchPage from "./pages/ResearchPage.jsx";
import TasksPage from "./pages/TasksPage.jsx";
import AutomationPage from "./pages/AutomationPage.jsx";
import DashboardPage from "./pages/DashboardPage.jsx";
import SystemMonitorPage from "./pages/SystemMonitorPage.jsx";
import SettingsPage from "./pages/SettingsPage.jsx";
import LogsPage from "./pages/LogsPage.jsx";
import FeedbackPage from "./pages/FeedbackPage.jsx";
import KnowledgePage from "./pages/KnowledgePage.jsx";
import GraphPage from "./pages/GraphPage.jsx";
const PluginsPage = lazy(() => import("./pages/PluginsPage.jsx"));
const DataPrivacyPage = lazy(() => import("./pages/DataPrivacyPage.jsx"));

export default function App() {
  return (
    <Layout>
      <Suspense fallback={<p role="status" className="p-6 text-hud-muted">Loading page…</p>}>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/" element={<ProtectedRoute><DashboardPage /></ProtectedRoute>} />
        <Route path="/chat" element={<ProtectedRoute><ChatPage /></ProtectedRoute>} />
        <Route path="/system" element={<ProtectedRoute><SystemMonitorPage /></ProtectedRoute>} />
        <Route path="/settings" element={<ProtectedRoute><SettingsPage /></ProtectedRoute>} />
        <Route path="/logs" element={<ProtectedRoute><LogsPage /></ProtectedRoute>} />
        <Route path="/feedback" element={<ProtectedRoute><FeedbackPage /></ProtectedRoute>} />
        <Route path="/knowledge" element={<ProtectedRoute><KnowledgePage /></ProtectedRoute>} />
        <Route path="/graph" element={<ProtectedRoute><GraphPage /></ProtectedRoute>} />
        <Route path="/plugins" element={<ProtectedRoute><PluginsPage /></ProtectedRoute>} />
        <Route path="/data" element={<ProtectedRoute><DataPrivacyPage /></ProtectedRoute>} />
        <Route path="/documents" element={<ProtectedRoute><DocumentsPage /></ProtectedRoute>} />
        <Route path="/memory" element={<ProtectedRoute><MemoryPage /></ProtectedRoute>} />
        <Route path="/research" element={<ProtectedRoute><ResearchPage /></ProtectedRoute>} />
        <Route path="/tasks" element={<ProtectedRoute><TasksPage /></ProtectedRoute>} />
        <Route path="/automation" element={<ProtectedRoute><AutomationPage /></ProtectedRoute>} />
        <Route path="*" element={<NotFoundPage />} />
      </Routes>
      </Suspense>
    </Layout>
  );
}
