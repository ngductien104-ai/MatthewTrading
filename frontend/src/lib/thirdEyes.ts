/** Fincept integration contract. Uses bearer headers; tokens never enter URLs. */
export type ThirdEyesDomain = 'macro' | 'market' | 'sector' | 'company';
export type ThirdEyesRuleStatus = 'candidate' | 'shadow' | 'validated' | 'retired';

export interface ThirdEyesValidation {
  rule_version: string;
  objective: string;
  horizon: number;
  independent_events: number;
  windows: number;
  improvement_ci_low: number | null;
  improvement_ci_high: number | null;
  false_positive_rate: number | null;
  point_in_time: boolean;
  limitations: string[];
  evidence_hash: string;
  dataset_hash: string;
  multiple_testing_method: 'single_hypothesis' | 'bonferroni';
  variants_tested: number;
  holdout_id: string;
  synthetic: boolean;
}

export interface ThirdEyesPortfolioPosition {
  symbol: string;
  market_value: number | null;
  weight_of_nav: number | null;
  [key: string]: unknown;
}

export interface ThirdEyesSignalPortfolio {
  positions?: ThirdEyesPortfolioPosition[];
  as_of?: string | null;
  nav?: number | null;
  [key: string]: unknown;
}

export interface ThirdEyesSignal {
  id: string;
  indicator: string;
  entity: string;
  domain: ThirdEyesDomain;
  group: string;
  observed_at: string;
  detected_at: string;
  value: number;
  threshold: number;
  feature_value: number | null;
  threshold_unit: string;
  trend: string;
  pattern: string;
  rule_id: string;
  rule_version: string;
  rule_status: ThirdEyesRuleStatus;
  snapshot: string;
  source: string;
  unit: string;
  source_detail: Record<string, unknown>;
  tier: 'radar' | 'priority';
  severity: 'watch' | 'elevated';
  direction: 'risk' | 'opportunity' | 'mixed';
  state: 'new' | 'updated' | 'expired';
  acknowledged_at: string | null;
  ai_status: 'pending' | 'running' | 'completed' | 'failed';
  ai_error: string | null;
  analysis: Record<string, unknown> | null;
  validation: ThirdEyesValidation | null;
  confirmation_ids: string[];
  limitations: string[];
  portfolio: ThirdEyesSignalPortfolio;
}

export interface ThirdEyesIndicator {
  id: string;
  domain: ThirdEyesDomain;
  group: string;
  unit: string;
  description: string;
  cadence_seconds: number;
  max_age_seconds: number;
  closed_only: boolean;
}

export interface ThirdEyesCoverageItem {
  id: string;
  indicator?: string;
  domain?: ThirdEyesDomain;
  status: string;
  checked_at?: string;
  last_observed?: string;
  detail?: string;
  error?: string;
  [key: string]: unknown;
}

export interface ThirdEyesQueueAge {
  latest?: Record<string, number>;
  max_seconds?: number;
  samples?: number;
  updated_at?: string;
  [key: string]: unknown;
}

export interface ThirdEyesHealth {
  status: 'running' | 'offline';
  heartbeat: string | null;
  age_seconds: number | null;
  model: string | null;
  ai_enabled: boolean;
  coverage: ThirdEyesCoverageItem[];
  queue_age: ThirdEyesQueueAge;
  observation_only: true;
}

export interface ThirdEyesInventoryRule {
  rule_id: string;
  family: string;
  observations_required: number;
  observations_available: number;
  history_sufficient: boolean;
}

export interface ThirdEyesInventorySeries {
  entity: string;
  observations: number;
  first_observed: string | null;
  last_observed: string | null;
  publication_age_seconds: number | null;
  fresh: boolean;
  session_fresh: boolean | null;
  expected_session_close: string | null;
  rules: ThirdEyesInventoryRule[];
}

export interface ThirdEyesInventoryItem {
  id: string;
  domain: ThirdEyesDomain;
  indicator: string;
  entity: string;
  kind: string;
  unit: string;
  enabled: boolean;
  status: string;
  checked_at: string | null;
  check_age_seconds: number | null;
  cadence_seconds: number;
  max_age_seconds: number;
  columns: string[];
  schema: {date: string; value: string; published: string | null; entity: string | null};
  series: ThirdEyesInventorySeries[];
  ready_for_detection: boolean;
  gaps: string[];
  limitation: string;
}

export interface ThirdEyesInventory {
  schema_version: string;
  as_of: string;
  live_query_performed: boolean;
  items: ThirdEyesInventoryItem[];
  summary: Record<string, number>;
  orphan_rules: string[];
}

export interface ThirdEyesPortfolio {
  status: 'available' | 'not_configured' | 'unavailable';
  portfolio_ref?: string;
  nav?: number | null;
  as_of?: string;
  source_dates?: Record<string, string>;
  positions: ThirdEyesPortfolioPosition[];
  limitations?: string[];
  error?: string;
  detail?: string;
}

export interface ThirdEyesSignalPage { items: ThirdEyesSignal[]; total: number }
export interface ThirdEyesEvent { id: number; event: string; data: unknown }

export interface ThirdEyesSignalQuery {
  tier?: 'radar' | 'priority';
  domain?: ThirdEyesDomain;
  entity?: string;
  active?: boolean;
  offset?: number;
  limit?: number;
}

export class ThirdEyesClient {
  private base: string;
  private token: () => string;

  constructor(base: string, token: () => string) {
    this.base = base.replace(/\/+$/, '');
    this.token = token;
  }

  async request<T>(path: string, method = 'GET'): Promise<T> {
    const response = await fetch(`${this.base}/third-eyes/v1${path}`, {
      method,
      headers: {Authorization: `Bearer ${this.token()}`},
    });
    if (!response.ok) throw new Error(`Third Eyes HTTP ${response.status}`);
    return response.json() as Promise<T>;
  }

  health() { return this.request<ThirdEyesHealth>('/health'); }
  coverage() { return this.request<ThirdEyesCoverageItem[]>('/coverage'); }
  inventory() { return this.request<ThirdEyesInventory>('/inventory'); }
  indicators() { return this.request<ThirdEyesIndicator[]>('/indicators'); }
  portfolio() { return this.request<ThirdEyesPortfolio>('/portfolio'); }

  signals(query: ThirdEyesSignalQuery = {}) {
    const params = new URLSearchParams();
    params.set('limit', String(query.limit ?? 500));
    if (query.tier) params.set('tier', query.tier);
    if (query.domain) params.set('domain', query.domain);
    if (query.entity) params.set('entity', query.entity);
    if (query.active !== undefined) params.set('active', String(query.active));
    if (query.offset !== undefined) params.set('offset', String(query.offset));
    return this.request<ThirdEyesSignalPage>(`/signals?${params.toString()}`);
  }

  signal(id: string) {
    return this.request<ThirdEyesSignal>(`/signals/${encodeURIComponent(id)}`);
  }

  evidence(snapshot: string) {
    return this.request<unknown>(`/evidence/${encodeURIComponent(snapshot)}`);
  }

  acknowledge(id: string) {
    return this.request<ThirdEyesSignal>(`/signals/${encodeURIComponent(id)}/ack`, 'POST');
  }

  /** Caller retains the last processed ID and persists it alongside its local event cache. */
  async events(after: number, receive: (event: ThirdEyesEvent) => void, abort: AbortSignal): Promise<void> {
    let cursor = after;
    while (!abort.aborted) {
      try {
        const response = await fetch(`${this.base}/third-eyes/v1/events?after=${cursor}`, {
          headers: {Authorization: `Bearer ${this.token()}`},
          signal: abort,
        });
        if (!response.ok) throw new Error(`Third Eyes SSE ${response.status}`);
        if (!response.body) throw new Error('Missing SSE response body');
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = '';
        try {
          for (;;) {
            const {value, done} = await reader.read();
            if (done) break;
            buffer += decoder.decode(value, {stream: true});
            let boundary: number;
            while ((boundary = buffer.indexOf('\n\n')) >= 0) {
              const block = buffer.slice(0, boundary);
              buffer = buffer.slice(boundary + 2);
              const lines = block.split('\n');
              const id = Number(lines.find(line => line.startsWith('id:'))?.slice(3));
              const event = lines.find(line => line.startsWith('event:'))?.slice(6).trim();
              const data = lines
                .filter(line => line.startsWith('data:'))
                .map(line => line.slice(5).trim())
                .join('\n');
              if (id > cursor && event && data) {
                receive({id, event, data: JSON.parse(data)});
                cursor = id;
              }
            }
          }
        } finally {
          await reader.cancel();
        }
      } catch (error) {
        if (abort.aborted) return;
      }
      if (abort.aborted) return;
      await new Promise<void>(resolve => {
        const finish = () => {
          clearTimeout(timer);
          abort.removeEventListener('abort', finish);
          resolve();
        };
        const timer = setTimeout(finish, 1500);
        abort.addEventListener('abort', finish, {once: true});
      });
    }
  }
}
