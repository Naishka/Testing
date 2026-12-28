import React from "react";
import PropTypes from "prop-types";
import { NavLink } from "react-router-dom";
import { FlaskConical, Settings2, Database } from "lucide-react";

const MENU_ITEMS = [
  { to: "/datasets", label: "Размеченные данные", icon: Database },
  { to: "/testing-va", label: "Тестирование ВА", icon: FlaskConical },
  { to: "/generation-settings", label: "Настройки генерации", icon: Settings2 },
];

export default function SidebarMain({ onNavigate }) {
  return (
    <nav aria-label="Разделы приложения" className="workspace-nav">
      {MENU_ITEMS.map(({ to, label, icon: Icon }) => (
        <NavLink key={to} to={to} onClick={onNavigate} className="workspace-link">
          <Icon aria-hidden="true" />
          <span>{label}</span>
        </NavLink>
      ))}
    </nav>
  );
}

SidebarMain.propTypes = {
  onNavigate: PropTypes.func,
};
