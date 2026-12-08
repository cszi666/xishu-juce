/* 新增两张卡片 + 项目框架/环境说明（待合并进 index.html 的 HELP_SECTIONS 与帮助页） */
const HELP_EXTRA_SECTIONS = [
  { title: '⑬ 跨数据源关联分析', desc: '两份数据不在一个文件里，可以按共同字段关联成一张宽表。',
    steps: ['勾选恰好两个数据源（例如订单表和客户表）',
            '点「关联分析」，系统会自动找同名字段（如 客户号）并询问是否按它关联',
            '也会自动给出候选键；若没有同名键，按提示输入「左键,右键」',
            '确认后生成一个新的「关联1」数据源，可直接问跨表问题'],
    tips: ['关联表里右表的字段会带 r_ 前缀（如 r_城市），避免撞名',
           '关联数据源是快照，原表更新后需重新关联',
           '两种做法对比：合并=各表独立可问；关联=合成一张宽表可算跨表指标'] },

  { title: '⑭ 地图可视化', desc: '按省份的数据可以用中国地图着色展示。',
    steps: ['数据里含省级名称（省/直辖市/自治区简称或全称均可）',
            '问「各省份的金额」「按省份统计订单数」这类问题',
            '系统自动识别省份列并出地图；也可以直接说「用地图展示」',
            '深浅颜色代表数值大小，悬停显示具体数值'],
    tips: ['地图数据随应用内置（不必联网到境外 CDN）',
           '地名是"华东/华南"这类大区时不会触发地图，仍用柱状图'] },
];

const FRAMEWORK_DOC = {
  title: '项目框架与运行环境',
  layers: [
    { name: '前端', detail: '单文件 index.html（原生 JS + ECharts 5.5.1 本地内置，无前端框架）' },
    { name: '接口层', detail: 'FastAPI 0.135.3 + Pydantic v2，业务接口统一 /api/*，问答走 SSE 流式返回' },
    { name: '编排层', detail: 'nl2sql.py：检索表 → 生成 SQL → 只读护栏 → 执行 → 结果验证 → 纠错（≤2 次）→ 中文结论 → 图表推荐' },
    { name: '护栏层', detail: 'guard.py：用 sqlglot 解析 AST，只允许单条 SELECT/WITH，函数白名单、表名白名单' },
    { name: '验证层', detail: 'verify.py：空结果、量级异常、口径缺失、趋势一致性、JOIN 膨胀提示' },
    { name: '统计层', detail: 'stats.py：描述统计、t/方差/卡方/Mann-Whitney/Wilcoxon、相关、回归、Bootstrap、蒙特卡洛、功效、QQ' },
    { name: '模型层', detail: 'llm.py：live（OpenAI 兼容接口，DeepSeek deepseek-flash）/ mock（离线规则引擎）双实现' },
    { name: '存储层', detail: 'DuckDB（每个数据源一个库，分析用）+ MySQL 8（元数据、问答轨迹、评测记录）' },
  ],
  env: [
    { name: '服务器', detail: '阿里云 ECS 2 核 4 GiB，Ubuntu 22.04，Docker 29.1 + Compose 2.40' },
    { name: '容器', detail: 'app（uvicorn）、mysql:8.0、nginx:1.27-alpine（反向代理，SSE 关闭缓冲）' },
    { name: '开发环境', detail: 'Windows 11 + Python 3.12.13 虚拟环境' },
    { name: 'Python 依赖', detail: 'duckdb 2.0.1、sqlglot 30.38.0、numpy 2.0.1、pandas 3.0.2、scipy 1.17.1、statsmodels 0.14.6、PyMySQL 1.2.4、uvicorn 0.44.0' },
    { name: '模型服务', detail: 'DeepSeek 开放平台 deepseek-flash（OpenAI 兼容 /chat/completions）' },
    { name: '可视化', detail: 'ECharts 5.5.1（本地 /vendor/echarts.min.js）、中国省级 GeoJSON（阿里云 DataV，本地 /vendor/china.json）' },
    { name: '工程工具', detail: 'Git + GitHub、pytest（167 项测试）、Docker Compose、Nginx' },
  ],
  flow: '上传 CSV/Parquet → DuckDB 建表并剖析结构 → 元数据写入 MySQL → 提问 → LLM 生成 SQL → AST 只读校验 → DuckDB 执行 → 结果验证 → LLM 生成中文结论 → 推荐图表 → 前端渲染，同时把每一步写入轨迹（管理后台可查）',
};
