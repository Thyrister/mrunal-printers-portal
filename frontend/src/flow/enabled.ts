// Build-time switch for the department-flow prototype, mirroring the backend's
// FLOW_PROTOTYPE_ENABLED. Off unless VITE_FLOW_PROTOTYPE=true, so production
// builds leave out the /flow routes and the login-page entry button entirely.
export const FLOW_ENABLED = import.meta.env.VITE_FLOW_PROTOTYPE === 'true';
