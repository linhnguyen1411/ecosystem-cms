import { getAuthToken } from '../../../services/api';

const BASE = '/api/admin/ai-keys';

export type AiProviderPreset = {
  id: string;
  label: string;
  baseUrl: string;
  models: string[];
  defaultModel: string;
  note: string;
};

export type AiKeyAccount = {
  id: string;
  provider: string;
  providerLabel: string;
  label: string;
  baseUrl: string;
  model: string;
  enabled: boolean;
  priority: number;
  hasKey: boolean;
  apiKeyMasked: string;
  dailyTokenLimit: number | null;
  monthlyTokenLimit: number | null;
  usedTokensToday: number;
  usedTokensMonth: number;
  todayPercent: number | null;
  monthPercent: number | null;
  quotaExhausted: boolean;
  lastError: string | null;
  lastUsedAt: string | null;
  lastTestedAt: string | null;
  lastTestOk: boolean | null;
  createdAt: string;
  updatedAt: string;
};

export type AiPoolSummary = {
  total: number;
  enabled: number;
  available: number;
  exhausted: number;
};

export type AiKeyAccountInput = {
  provider: string;
  label?: string;
  baseUrl: string;
  model: string;
  apiKey?: string;
  enabled?: boolean;
  priority?: number;
  dailyTokenLimit?: number | null;
  monthlyTokenLimit?: number | null;
};

export type AiKeyTestResult = {
  ok: boolean;
  latencyMs: number;
  message: string;
  sample: string | null;
  tokens: number;
};

async function request<T>(path: string, options: { method?: string; body?: unknown } = {}): Promise<T> {
  const token = getAuthToken();
  const response = await fetch(`${BASE}${path}`, {
    method: options.method || 'GET',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
  });
  const json = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error((json as { message?: string }).message || `API lỗi ${response.status}`);
  }
  return json as T;
}

export async function fetchAiKeys(): Promise<{
  accounts: AiKeyAccount[];
  summary: AiPoolSummary;
  presets: AiProviderPreset[];
}> {
  const json = await request<{
    data: { accounts: AiKeyAccount[]; summary: AiPoolSummary; presets: AiProviderPreset[] };
  }>('');
  return json.data;
}

export async function createAiKey(input: AiKeyAccountInput): Promise<AiKeyAccount> {
  const json = await request<{ data: AiKeyAccount }>('', { method: 'POST', body: input });
  return json.data;
}

export async function updateAiKey(id: string, input: AiKeyAccountInput): Promise<AiKeyAccount> {
  const json = await request<{ data: AiKeyAccount }>(`/${encodeURIComponent(id)}`, {
    method: 'PUT',
    body: input,
  });
  return json.data;
}

export async function deleteAiKey(id: string): Promise<void> {
  await request(`/${encodeURIComponent(id)}`, { method: 'DELETE' });
}

export async function testAiKey(id: string): Promise<AiKeyTestResult> {
  const json = await request<{ data: AiKeyTestResult }>(`/${encodeURIComponent(id)}/test`, {
    method: 'POST',
    body: {},
  });
  return json.data;
}

export async function testDraftAiKey(input: {
  provider: string;
  baseUrl: string;
  model: string;
  apiKey: string;
}): Promise<AiKeyTestResult> {
  const json = await request<{ data: AiKeyTestResult }>('/test', { method: 'POST', body: input });
  return json.data;
}

export async function resetAiKeyUsage(id: string): Promise<AiKeyAccount> {
  const json = await request<{ data: AiKeyAccount }>(`/${encodeURIComponent(id)}/reset-usage`, {
    method: 'POST',
    body: {},
  });
  return json.data;
}
