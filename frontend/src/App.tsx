import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import AlertDetail from "./pages/AlertDetail";
import Alerts from "./pages/Alerts";
import AuditLog from "./pages/AuditLog";
import Client from "./pages/Client";
import Dashboard from "./pages/Dashboard";
import DataCard from "./pages/DataCard";
import DecisionPolicies from "./pages/DecisionPolicies";
import Home from "./pages/Home";
import Lab from "./pages/Lab";
import Merchant from "./pages/Merchant";
import Models from "./pages/Models";
import Pay from "./pages/Pay";
import Relations from "./pages/Relations";
import RiskAnalytics from "./pages/RiskAnalytics";
import Transactions from "./pages/Transactions";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Home />} />
          <Route path="commercant" element={<Merchant />} />
          <Route path="client" element={<Client />} />
          <Route path="pay/:token" element={<Pay />} />
          <Route path="analyste" element={<Dashboard />} />
          <Route path="analyste/file" element={<Alerts />} />
          <Route path="analyste/transactions" element={<Transactions />} />
          <Route path="analyste/paiements/:id" element={<AlertDetail />} />
          <Route path="analyste/modele" element={<Models />} />
          <Route path="analyste/risques" element={<RiskAnalytics />} />
          <Route path="analyste/graphe" element={<Relations />} />
          <Route path="analyste/politiques" element={<DecisionPolicies />} />
          <Route path="analyste/audit" element={<AuditLog />} />
          <Route path="analyste/lab" element={<Lab />} />
          <Route path="donnees" element={<DataCard />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
