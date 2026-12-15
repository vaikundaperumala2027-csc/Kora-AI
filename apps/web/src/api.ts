const API_URL_KEY = 'kora.apiUrl';
const API_TOKEN_KEY = 'kora.apiToken';

export function getApiBaseUrl(): string {
  const saved = window.localStorage.getItem(API_URL_KEY)?.trim();
  return (saved || import.meta.env.VITE_KORA_API_URL || 'http://127.0.0.1:8000').replace(/\/+$/, '');
}

export function getApiToken(): string {
  return window.localStorage.getItem(API_TOKEN_KEY) ?? '';
}

export function apiUrl(path: string): string {
  return `${getApiBaseUrl()}${path}`;
}

export function apiHeaders(headers: Record<string, string> = {}): Record<string, string> {
  const token = getApiToken();
  return token ? { ...headers, 'X-Kora-Api-Key': token } : headers;
}

export function saveApiSettings(url: string, token: string): void {
  window.localStorage.setItem(API_URL_KEY, url.trim().replace(/\/+$/, ''));
  window.localStorage.setItem(API_TOKEN_KEY, token.trim());
}
