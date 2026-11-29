/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_URL?: string;
  /** 'true' to include the /flow department-flow prototype in the build. */
  readonly VITE_FLOW_PROTOTYPE?: string;
}
