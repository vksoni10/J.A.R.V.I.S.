import { createContext, useContext } from "react";
import { createDefaultServices } from "../services/index.js";

const defaultServices = createDefaultServices();
const ServicesContext = createContext(defaultServices);

/** Gives the app its API client, login store and socket factory. Tests swap in fakes. */
export function ServicesProvider({ services = defaultServices, children }) {
  return <ServicesContext.Provider value={services}>{children}</ServicesContext.Provider>;
}

export function useServices() {
  return useContext(ServicesContext);
}
