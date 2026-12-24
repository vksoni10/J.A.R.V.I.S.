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

export default function App() {
  return (
    <Layout>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route
          path="/"
          element={
            <ProtectedRoute>
              <ChatPage />
            </ProtectedRoute>
          }
        />
        <Route path="/documents" element={<ProtectedRoute><DocumentsPage /></ProtectedRoute>} />
        <Route path="/memory" element={<ProtectedRoute><MemoryPage /></ProtectedRoute>} />
        <Route path="/research" element={<ProtectedRoute><ResearchPage /></ProtectedRoute>} />
        <Route path="/tasks" element={<ProtectedRoute><TasksPage /></ProtectedRoute>} />
        <Route path="/automation" element={<ProtectedRoute><AutomationPage /></ProtectedRoute>} />
        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </Layout>
  );
}
