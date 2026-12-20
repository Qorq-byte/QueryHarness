import { useEffect, useState } from 'react';

// Load keyed data. A change of key invalidates the last value before the next effect runs.
export function useResource(key, load) {
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState({});
  useEffect(() => {
    if (key == null) return;
    const controller = new AbortController();
    const { signal } = controller;
    Promise.resolve().then(() => load(signal)).then(value => {
      if (!signal.aborted) setResult({ key, attempt, value });
    }, error => {
      if (!signal.aborted) setResult({ key, attempt, error: error.message || '暂时无法加载' });
    });
    return () => controller.abort();
  }, [key, attempt]);
  const current = key != null && key === result.key && attempt === result.attempt;
  return {
    value: current ? result.value : undefined,
    error: current ? result.error : undefined,
    loading: key != null && !current,
    retry: () => setAttempt(previous => previous + 1),
  };
}

export function useDatabases(api, key = 'databases') {
  return useResource(key, async signal => {
    const data = await api.databases(signal);
    if (!Array.isArray(data?.databases)) throw new Error('没有收到有效的数据源列表');
    return data.databases;
  });
}

export function databaseLabel(db) {
  return `${db.alias || db.database_name || db.db_id} · ${db.db_type}`;
}

export const dialects = [
  'ansi','mysql','postgresql','sqlite','duckdb','clickhouse','starrocks','trino',
  'snowflake','bigquery','redshift','databricks',
];
