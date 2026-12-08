import { api } from "../services/api";
import { useApiResource } from "./useApiResource";

/** Scenarios, controllers and network geometry: loaded once, reloadable. */
export function useCatalog() {
  const scenarios = useApiResource((s) => api.scenarios(s).then((r) => r.scenarios), []);
  const controllers = useApiResource((s) => api.controllers(s).then((r) => r.controllers), []);
  const network = useApiResource((s) => api.network(s), []);
  return { scenarios, controllers, network };
}

export type Catalog = ReturnType<typeof useCatalog>;
