// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

export interface Stats {
  urls: {
    total: number;
    positive: number;
    negative: number;
    human_valid: number;
    human_invalid: number;
  };
  downloads: { total: number; urls_fetched: number; urls_fetched_ok: number; positive: number; negative: number; human_valid: number; human_invalid: number };
  parses: { total: number; urls_parsed_ok: number; positive: number; negative: number; human_valid: number; human_invalid: number };
}

export interface UrlRow {
  id: number;
  url: string;
  category: string;
  added_at: number;
  validity_score: number;
  validity_reason: ValidityReason[] | null;
  human_valid: boolean | null;
  download_count: number;
  parse_count: number;
  best_download_score: number | null;
  best_download_id: number | null;
}

export interface UrlsResponse {
  total: number;
  page: number;
  page_size: number;
  urls: UrlRow[];
}

export interface ArticleRow {
  id: number;
  mode: string;
  parsed_at: number;
  validity_score: number;
  validity_reason: ValidityReason[] | null;
  human_valid: boolean | null;
  url: string;
  category: string;
  download_id: number;
  url_id: number;
  title?: string;
  author?: string;
  date?: string;
}

export interface ArticlesResponse {
  total: number;
  page: number;
  page_size: number;
  articles: ArticleRow[];
}

export interface ValidityReason {
  text: string;
  score: number;
  kind: string;
}

export interface ArticleDetail extends ArticleRow {
  text: string | null;
  metadata: Record<string, unknown> | null;
  validity_reason: ValidityReason[] | null;
}

export interface DownloadRow {
  id: number;
  url_id: number;
  url: string;
  category: string;
  mode: string;
  downloaded_at: number;
  http_status: number | null;
  error: string | null;
  validity_score: number;
  validity_reason: ValidityReason[] | null;
  human_valid: boolean | null;
  parse_count: number;
}

export interface DownloadDetail extends DownloadRow {
  headers: Record<string, string> | null;
  content: string | null;
}

export interface DownloadsResponse {
  total: number;
  page: number;
  page_size: number;
  downloads: DownloadRow[];
}

export interface Keyword {
  id: number;
  category: string;
  keyword: string;
  score: number;
}

export interface Job {
  id: string;
  kind: string;
  mode: string;
  max_score: number;
  status: string;
  progress: number;
  total: number;
  error: string | null;
}

// ---------------------------------------------------------------------------
// Core fetch helper
// ---------------------------------------------------------------------------

const BASE = '/api';

async function _fetch<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(BASE + url, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({})) as { error?: string };
    throw new Error(body.error ?? `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

// ---------------------------------------------------------------------------
// Stats
// ---------------------------------------------------------------------------

export const getStats = () => _fetch<Stats>('/stats');

// ---------------------------------------------------------------------------
// Categories
// ---------------------------------------------------------------------------

export const getCategories = () => _fetch<string[]>('/categories');

// ---------------------------------------------------------------------------
// URLs
// ---------------------------------------------------------------------------

export const getUrls = (params: {
  page?: number;
  page_size?: number;
  category?: string | undefined;
  sort_by?: string | undefined;
  sort_desc?: boolean | undefined;
}) => {
  const q = new URLSearchParams();
  if (params.page) q.set('page', String(params.page));
  if (params.page_size) q.set('page_size', String(params.page_size));
  if (params.category) q.set('category', params.category);
  if (params.sort_by) q.set('sort_by', params.sort_by);
  if (params.sort_desc !== undefined) q.set('sort_desc', params.sort_desc ? '1' : '0');
  return _fetch<UrlsResponse>(`/urls?${q}`);
};

export const addUrls = (urls: string[], category: string) =>
  _fetch<{ added: number; skipped: number }>('/urls', {
    method: 'POST',
    body: JSON.stringify({ urls, category }),
  });

export const patchUrl = (id: number, human_valid: boolean | null) =>
  _fetch<{ ok: boolean }>(`/urls/${id}`, {
    method: 'PATCH',
    body: JSON.stringify({ human_valid }),
  });

// ---------------------------------------------------------------------------
// Articles (parses)
// ---------------------------------------------------------------------------

export const getArticles = (params: {
  page?: number;
  page_size?: number;
  category?: string | undefined;
  search?: string | undefined;
  url_id?: number | undefined;
  download_id?: number | undefined;
  sort_by?: string | undefined;
  sort_desc?: boolean | undefined;
}) => {
  const q = new URLSearchParams();
  if (params.page) q.set('page', String(params.page));
  if (params.page_size) q.set('page_size', String(params.page_size));
  if (params.category) q.set('category', params.category);
  if (params.search) q.set('search', params.search);
  if (params.url_id !== undefined) q.set('url_id', String(params.url_id));
  if (params.download_id !== undefined) q.set('download_id', String(params.download_id));
  if (params.sort_by) q.set('sort_by', params.sort_by);
  if (params.sort_desc !== undefined) q.set('sort_desc', params.sort_desc ? '1' : '0');
  return _fetch<ArticlesResponse>(`/articles?${q}`);
};

export const getArticle = (id: number) => _fetch<ArticleDetail>(`/articles/${id}`);

export const getRandomArticle = () => _fetch<ArticleDetail>('/articles/random');

export const patchArticle = (id: number, human_valid: boolean | null) =>
  _fetch<{ ok: boolean }>(`/articles/${id}`, {
    method: 'PATCH',
    body: JSON.stringify({ human_valid }),
  });

// ---------------------------------------------------------------------------
// Downloads
// ---------------------------------------------------------------------------

export const getDownloads = (params: {
  page?: number;
  page_size?: number;
  category?: string | undefined;
  mode?: string | undefined;
  url_id?: number | undefined;
  sort_by?: string | undefined;
  sort_desc?: boolean | undefined;
}) => {
  const q = new URLSearchParams();
  if (params.page) q.set('page', String(params.page));
  if (params.page_size) q.set('page_size', String(params.page_size));
  if (params.category) q.set('category', params.category);
  if (params.mode) q.set('mode', params.mode);
  if (params.url_id !== undefined) q.set('url_id', String(params.url_id));
  if (params.sort_by) q.set('sort_by', params.sort_by);
  if (params.sort_desc !== undefined) q.set('sort_desc', params.sort_desc ? '1' : '0');
  return _fetch<DownloadsResponse>(`/downloads?${q}`);
};

export const getDownload = (id: number) => _fetch<DownloadDetail>(`/downloads/${id}`);

export const patchDownload = (id: number, human_valid: boolean | null) =>
  _fetch<{ ok: boolean }>(`/downloads/${id}`, {
    method: 'PATCH',
    body: JSON.stringify({ human_valid }),
  });

// ---------------------------------------------------------------------------
// Keywords
// ---------------------------------------------------------------------------

export const getKeywords = (category?: string) => {
  const q = category ? `?category=${encodeURIComponent(category)}` : '';
  return _fetch<Keyword[]>(`/keywords${q}`);
};

export const addKeyword = (category: string | null, keyword: string, score: number) =>
  _fetch<Keyword>('/keywords', {
    method: 'POST',
    body: JSON.stringify({ category, keyword, score }),
  });

export const patchKeyword = (id: number, score: number) =>
  _fetch<{ ok: boolean }>(`/keywords/${id}`, {
    method: 'PATCH',
    body: JSON.stringify({ score }),
  });

export const deleteKeyword = (id: number) =>
  _fetch<{ ok: boolean }>(`/keywords/${id}`, { method: 'DELETE' });

// ---------------------------------------------------------------------------
// Jobs
// ---------------------------------------------------------------------------

export const startRerank = () =>
  _fetch<Job>('/jobs/rerank', { method: 'POST', body: JSON.stringify({}) });

export const startDownload = (mode: string, max_score: number) =>
  _fetch<Job>('/jobs/download', {
    method: 'POST',
    body: JSON.stringify({ mode, max_score }),
  });

export const startParse = (mode: string, max_score: number) =>
  _fetch<Job>('/jobs/parse', {
    method: 'POST',
    body: JSON.stringify({ mode, max_score }),
  });

export const getJob = (id: string) => _fetch<Job>(`/jobs/${id}`);

export const getJobs = () => _fetch<Job[]>('/jobs');
