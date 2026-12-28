import { BASE_URL, request } from "./dynamicTestingApi";

const url = `${BASE_URL}/generation_settings`;
export const getGenerationSettings = () => request(url);
export const saveGenerationSettings = (value) => request(url, { method: "PUT", body: JSON.stringify(value) });
export const getLocalModels = (provider, serverUrl) => request(
  `${url}/models?provider=${encodeURIComponent(provider)}&server_url=${encodeURIComponent(serverUrl)}`
);
