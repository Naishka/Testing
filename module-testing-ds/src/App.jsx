import React, { useState } from "react";
import { Navigate, Outlet, Route, Routes } from "react-router-dom";
import { Menu, X } from "lucide-react";

import Header from "./components/Header";
import SidebarMain from "./components/SidebarMain";
import DynamicTestingPage from "./pages/DynamicTestingPage";
import ObjectTyposPage from "./pages/ObjectTyposPage";
import GenerationSettingsPage from "./pages/GenerationSettingsPage";
import DatasetPage from "./pages/DatasetPage";

function WorkspaceLayout() {
  const [menuOpen, setMenuOpen] = useState(false);

  return (
    <div className="workspace-shell">
      <Header />
      <div className="workspace-layout">
        <button
          type="button"
          className="workspace-menu-toggle utility-button"
          aria-expanded={menuOpen}
          aria-controls="workspace-navigation"
          onClick={() => setMenuOpen((open) => !open)}
        >
          {menuOpen ? <X aria-hidden="true" /> : <Menu aria-hidden="true" />}
          {menuOpen ? "Закрыть меню" : "Разделы"}
        </button>
        <aside id="workspace-navigation" className={menuOpen ? "workspace-sidebar is-open" : "workspace-sidebar"}>
          <SidebarMain onNavigate={() => setMenuOpen(false)} />
        </aside>
        <div className="workspace-content"><Outlet /></div>
      </div>
    </div>
  );
}

export default function App() {
  return (
    <Routes>
      <Route element={<WorkspaceLayout />}>
        <Route path="/testing-va" element={<DynamicTestingPage />} />
        <Route path="/datasets" element={<DatasetPage />} />
        <Route path="/generation-settings" element={<GenerationSettingsPage />} />
        <Route path="/object-typos" element={<ObjectTyposPage />} />
        <Route path="*" element={<Navigate to="/testing-va" replace />} />
      </Route>
    </Routes>
  );
}
