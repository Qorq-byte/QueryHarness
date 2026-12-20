export const dbNames = {sqlite:'SQLite',duckdb:'DuckDB',mysql:'MySQL',postgresql:'PostgreSQL',
  clickhouse:'ClickHouse',starrocks:'StarRocks',trino:'Trino',snowflake:'Snowflake'};
export const labels = {host:'主机',port:'端口',user:'用户名',password:'密码',database:'数据库',path:'服务器文件路径',
  account:'账户标识',warehouse:'计算仓库',schema:'Schema',role:'角色（可选）',secure:'使用 HTTPS'};
const ports = { mysql:3306, postgresql:5432, clickhouse:8123, starrocks:9030, trino:8080 };

export function defaults(type) {
  if (['sqlite','duckdb'].includes(type)) return { path:'' };
  if (type === 'snowflake') return { account:'',user:'',password:'',warehouse:'',database:'',schema:'PUBLIC',role:'' };
  return { host:'127.0.0.1',port:ports[type],user:'',password:'',database:'',
    ...(['clickhouse','trino'].includes(type) ? {secure:false} : {}) };
}

export function connectionParams(type,alias,fields) {
  if (!Object.hasOwn(dbNames,type)) throw new Error('未提供此数据库的连接器。');
  const config = {};
  for (const key of Object.keys(defaults(type))) {
    const value = fields[key];
    if (key === 'secure') config.secure = Boolean(value);
    else if (key === 'port') {
      const port = Number(value);
      if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error('端口必须为 1 到 65535 的整数。');
      config.port = port;
    } else if (key === 'password') config.password = value || '';
    else {
      const text = String(value ?? '').trim();
      if (!text && !['role','database'].includes(key)) throw new Error('请填写' + labels[key] + '。');
      if (text) config[key] = text;
    }
  }
  if (type === 'trino' && !/^[^.]+\.[^.]+$/.test(config.database || '')) throw new Error('Trino 需要 catalog.schema 格式的数据库名。');
  return {db_type:type,alias:alias.trim(),config};
}

// Store only the declared non-secret form fields in this account's browser profile.
export function publicProfile(params) {
  const { db_type,alias,config } = params;
  const safe = Object.fromEntries(Object.keys(defaults(db_type))
    .filter(key => key !== 'password' && Object.hasOwn(config,key)).map(key => [key,config[key]]));
  return { db_type,alias,config:safe };
}

export function disconnectReceipt(result, dbId) {
  if (result?.status !== 'disconnected' || result.db_id !== dbId) {
    throw new Error('服务未确认断开，请刷新列表。');
  }
  if (result.rag_index_cleared !== true || result.warnings?.length) {
    return { type:'error', text:'连接已断开，索引清理未完成。请在系统设置 → RAG 检索 → Schema 按库维护中重试。' };
  }
  return { type:'ok', text:'已断开数据库连接。' };
}
