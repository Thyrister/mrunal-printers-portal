import React, { createContext, useContext, useState, useCallback } from 'react';
import type { FlowRole } from './types';

export const ROLE_LABELS: Record<FlowRole, string> = {
  sales: 'Sales',
  production_planning: 'Production Planning',
  purchasing: 'Purchasing',
};

/** Which sections of the prototype each department is allowed to open. */
export const ROLE_HOME: Record<FlowRole, string> = {
  sales: '/flow/sales',
  production_planning: '/flow/planning',
  purchasing: '/flow/purchasing',
};

interface FlowState {
  role: FlowRole;
  setRole: (r: FlowRole) => void;
}

const FlowContext = createContext<FlowState>({ role: 'sales', setRole: () => {} });

export function useFlowRole() {
  return useContext(FlowContext);
}

export function FlowProvider({ children }: { children: React.ReactNode }) {
  const [role, setRoleState] = useState<FlowRole>(() => {
    const saved = localStorage.getItem('flow_role') as FlowRole | null;
    return saved && saved in ROLE_LABELS ? saved : 'sales';
  });

  const setRole = useCallback((r: FlowRole) => {
    localStorage.setItem('flow_role', r);
    setRoleState(r);
  }, []);

  // Keep the header in sync for the very first request of a session.
  if (!localStorage.getItem('flow_role')) localStorage.setItem('flow_role', role);

  return <FlowContext.Provider value={{ role, setRole }}>{children}</FlowContext.Provider>;
}
