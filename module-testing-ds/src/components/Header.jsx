import React from "react";
import { Link } from "react-router-dom";
import { ListChecks } from "lucide-react";

export default function Header() {
  return (
    <header className="workspace-header">
      <Link to="/testing-va" className="workspace-brand">
        <ListChecks aria-hidden="true" />
        <span>DYNAMIC AI</span>
      </Link>
    </header>
  );
}
