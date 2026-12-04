import { Injectable } from '@nestjs/common';
import type { ToolDescriptor, ToolExportFormat } from '@pipeverse/contracts';

const SHARED_OUTPUT_ENVELOPE_SCHEMA: Record<string, unknown> = {
  type: 'object',
  required: [
    'ok',
    'executionMode',
    'summary',
    'result',
    'provenance',
    'caveats',
  ],
  properties: {
    ok: { type: 'boolean' },
    executionMode: { type: 'string', enum: ['sync', 'async'] },
    jobId: { type: ['string', 'null'] },
    summary: { type: 'string' },
    result: { type: 'object' },
    chart: { type: ['object', 'null'] },
    chartCompact: { type: ['object', 'null'] },
    provenance: {
      type: 'object',
      required: ['tool', 'params', 'executedAt', 'durationMs'],
    },
    caveats: { type: 'array', items: { type: 'string' } },
  },
};

const VERSION_SELECTOR_PROPS: Record<string, unknown> = {
  datasetVersionId: {
    type: 'string',
    description:
      'ID phiên bản dữ liệu bất biến cần ghim (khuyến nghị để đảm bảo tái lập 100%).',
  },
  datasetId: {
    type: 'string',
    description:
      'ID bộ dữ liệu (dùng khi chưa biết datasetVersionId; hệ thống sẽ phân giải sang phiên bản hiện hành).',
  },
};

@Injectable()
export class ToolRegistryService {
  private readonly tools: ToolDescriptor[] = [
    // 1. Discovery
    {
      name: 'search_catalog',
      category: 'discovery',
      title: 'Tìm kiếm Data Catalog',
      description:
        'Tìm kiếm các bộ dữ liệu mẫu, thống kê chuẩn đối chiếu và dữ liệu tham chiếu kèm thông tin bản quyền, độ phủ và từ điển cột.',
      mutatesData: false,
      executionMode: 'sync',
      requiredScope: 'tools:read',
      inputSchema: {
        type: 'object',
        properties: {
          q: { type: 'string', description: 'Từ khóa tìm kiếm tên, mô tả hoặc tag.' },
          category: {
            type: 'string',
            enum: ['domain_demo', 'public_benchmark', 'reference'],
          },
          domain: { type: 'string' },
          datasetKind: { type: 'string' },
        },
      },
      outputSchema: SHARED_OUTPUT_ENVELOPE_SCHEMA,
    },
    {
      name: 'describe_dataset',
      category: 'discovery',
      title: 'Mô tả Metadata & Từ điển Cột Dataset',
      description:
        'Lấy thông tin tổng quan, phiên bản Parquet đang ghim, danh sách cột và kiểu dữ liệu ngữ nghĩa của một dataset trong Workspace.',
      mutatesData: false,
      executionMode: 'sync',
      requiredScope: 'tools:read',
      inputSchema: {
        type: 'object',
        properties: { ...VERSION_SELECTOR_PROPS },
      },
      outputSchema: SHARED_OUTPUT_ENVELOPE_SCHEMA,
    },
    {
      name: 'preview_dataset',
      category: 'discovery',
      title: 'Xem trước các dòng dữ liệu',
      description:
        'Đọc phân trang các bản ghi thực tế từ phiên bản Parquet được ghim.',
      mutatesData: false,
      executionMode: 'sync',
      requiredScope: 'tools:read',
      inputSchema: {
        type: 'object',
        properties: {
          ...VERSION_SELECTOR_PROPS,
          page: { type: 'integer', minimum: 1, default: 1 },
          limit: { type: 'integer', minimum: 1, maximum: 100, default: 20 },
        },
      },
      outputSchema: SHARED_OUTPUT_ENVELOPE_SCHEMA,
    },

    // 2. Ingest
    {
      name: 'import_catalog_dataset',
      category: 'ingest',
      title: 'Thêm Dataset từ Catalog vào Workspace',
      description:
        'Sao chép và khởi tạo ngay lập tức một bộ dữ liệu từ Data Catalog vào Workspace hiện tại dưới dạng Parquet phiên bản v1.',
      mutatesData: true,
      executionMode: 'sync',
      requiredScope: 'tools:write',
      inputSchema: {
        type: 'object',
        required: ['slug'],
        properties: {
          slug: {
            type: 'string',
            description: 'Slug định danh của dataset trong Catalog (ví dụ: vn-macro-provincial-stats).',
          },
          name: {
            type: 'string',
            description: 'Tên hiển thị tùy chọn trong Workspace.',
          },
        },
      },
      outputSchema: SHARED_OUTPUT_ENVELOPE_SCHEMA,
    },
    {
      name: 'import_api',
      category: 'ingest',
      title: 'Nạp dữ liệu từ REST JSON API',
      description:
        'Tải bất đồng bộ dữ liệu JSON từ nguồn REST API bên ngoài (có kiểm tra chống SSRF), chuyển đổi sang Parquet và sinh hồ sơ dữ liệu.',
      mutatesData: true,
      executionMode: 'async',
      requiredScope: 'tools:write',
      inputSchema: {
        type: 'object',
        required: ['name', 'url'],
        properties: {
          name: { type: 'string' },
          url: { type: 'string', format: 'uri' },
          method: { type: 'string', enum: ['GET', 'POST'], default: 'GET' },
          recordsPath: {
            type: 'string',
            description: 'Đường dẫn dot-path tới mảng bản ghi trong JSON (ví dụ: data.items).',
          },
          bearerToken: { type: 'string' },
        },
      },
      outputSchema: SHARED_OUTPUT_ENVELOPE_SCHEMA,
    },

    // 3. Profiling
    {
      name: 'profile_dataset',
      category: 'profiling',
      title: 'Đọc Hồ sơ Thống kê & Cảnh báo Chất lượng',
      description:
        'Trả về DatasetProfile đầy đủ: phân loại kiểu bộ dữ liệu, tỷ lệ thiếu, giá trị duy nhất, phân vị, ngoại lai, cảnh báo chất lượng và gợi ý Domain Pack.',
      mutatesData: false,
      executionMode: 'sync',
      requiredScope: 'tools:read',
      inputSchema: {
        type: 'object',
        properties: { ...VERSION_SELECTOR_PROPS },
      },
      outputSchema: SHARED_OUTPUT_ENVELOPE_SCHEMA,
    },
    {
      name: 'override_column_type',
      category: 'profiling',
      title: 'Ghi đè Kiểu Ngữ nghĩa của Cột',
      description:
        'Cập nhật kiểu cột (numeric, categorical, ordinal, datetime, boolean, text, geo, id) hoặc kiểu con (currency, percentage, likert...) cho phiên bản dữ liệu.',
      mutatesData: true,
      executionMode: 'sync',
      requiredScope: 'tools:write',
      inputSchema: {
        type: 'object',
        required: ['columnName'],
        properties: {
          ...VERSION_SELECTOR_PROPS,
          columnName: { type: 'string' },
          userType: {
            type: 'string',
            enum: [
              'numeric',
              'categorical',
              'ordinal',
              'datetime',
              'text',
              'geo',
              'id',
              'boolean',
            ],
          },
          userSubType: { type: 'string' },
        },
      },
      outputSchema: SHARED_OUTPUT_ENVELOPE_SCHEMA,
    },

    // 4. Cleaning & Versioning
    {
      name: 'suggest_cleaning',
      category: 'cleaning',
      title: 'Đề xuất Công thức Làm sạch Dữ liệu',
      description:
        'Phân tích cảnh báo chất lượng của phiên bản hiện tại để đề xuất danh sách bước làm sạch (khử trùng, điền khuyết, xử lý ngoại lai, bỏ cột hằng số).',
      mutatesData: false,
      executionMode: 'sync',
      requiredScope: 'tools:read',
      inputSchema: {
        type: 'object',
        properties: { ...VERSION_SELECTOR_PROPS },
      },
      outputSchema: SHARED_OUTPUT_ENVELOPE_SCHEMA,
    },
    {
      name: 'apply_cleaning',
      category: 'cleaning',
      title: 'Áp dụng Làm sạch Tạo Phiên bản Mới',
      description:
        'Thực thi chuỗi bước làm sạch bất đồng bộ trên phiên bản nguồn để sinh ra một DatasetVersion Parquet mới (không sửa đè bản gốc).',
      mutatesData: true,
      executionMode: 'async',
      requiredScope: 'tools:write',
      inputSchema: {
        type: 'object',
        required: ['steps'],
        properties: {
          ...VERSION_SELECTOR_PROPS,
          note: { type: 'string' },
          steps: {
            type: 'array',
            minItems: 1,
            items: {
              type: 'object',
              required: ['action'],
              properties: {
                action: {
                  type: 'string',
                  enum: [
                    'drop_duplicates',
                    'fill_missing',
                    'handle_outliers',
                    'normalize_column',
                    'drop_columns',
                  ],
                },
                column: { type: 'string' },
                columns: { type: 'array', items: { type: 'string' } },
                strategy: { type: 'string' },
                constantValue: {},
              },
            },
          },
        },
      },
      outputSchema: SHARED_OUTPUT_ENVELOPE_SCHEMA,
    },
    {
      name: 'list_versions',
      category: 'cleaning',
      title: 'Lịch sử Phiên bản Dataset',
      description:
        'Liệt kê toàn bộ cây phiên bản Parquet bất biến của dataset kèm báo cáo thay đổi số dòng/cột ở từng bước.',
      mutatesData: false,
      executionMode: 'sync',
      requiredScope: 'tools:read',
      inputSchema: {
        type: 'object',
        required: ['datasetId'],
        properties: {
          datasetId: { type: 'string' },
        },
      },
      outputSchema: SHARED_OUTPUT_ENVELOPE_SCHEMA,
    },
    {
      name: 'rollback_version',
      category: 'cleaning',
      title: 'Khôi phục Phiên bản Dataset',
      description:
        'Chuyển con trỏ phiên bản hiện hành của dataset về một DatasetVersion trước đó.',
      mutatesData: true,
      executionMode: 'sync',
      requiredScope: 'tools:write',
      inputSchema: {
        type: 'object',
        required: ['datasetId', 'targetVersionId'],
        properties: {
          datasetId: { type: 'string' },
          targetVersionId: { type: 'string' },
        },
      },
      outputSchema: SHARED_OUTPUT_ENVELOPE_SCHEMA,
    },

    // 5. Visualization
    {
      name: 'suggest_charts',
      category: 'visualization',
      title: 'Gợi ý Biểu đồ D3 theo Kiểu Cột',
      description:
        'Gợi ý danh sách cấu hình biểu đồ D3 tối ưu dựa trên ngữ nghĩa cột của phiên bản dữ liệu.',
      mutatesData: false,
      executionMode: 'sync',
      requiredScope: 'tools:read',
      inputSchema: {
        type: 'object',
        properties: { ...VERSION_SELECTOR_PROPS },
      },
      outputSchema: SHARED_OUTPUT_ENVELOPE_SCHEMA,
    },
    {
      name: 'build_chart',
      category: 'visualization',
      title: 'Dựng Biểu đồ D3 Chuẩn hóa',
      description:
        'Tính toán và trả về ChartPayload chuẩn cho 1 trong 11 loại biểu đồ D3 (histogram, boxplot, bar, timeseries, scatter, heatmap, treemap, donut, likert, qqplot, missing_matrix).',
      mutatesData: false,
      executionMode: 'sync',
      requiredScope: 'tools:read',
      inputSchema: {
        type: 'object',
        properties: {
          ...VERSION_SELECTOR_PROPS,
          kind: {
            type: 'string',
            enum: [
              'auto',
              'histogram',
              'boxplot',
              'bar',
              'timeseries',
              'scatter',
              'heatmap',
              'treemap',
              'donut',
              'likert',
              'qqplot',
              'missing_matrix',
            ],
            default: 'auto',
          },
          columns: {
            type: 'array',
            items: { type: 'string' },
            default: [],
          },
          options: { type: 'object' },
        },
      },
      outputSchema: SHARED_OUTPUT_ENVELOPE_SCHEMA,
    },
    {
      name: 'build_board',
      category: 'visualization',
      title: 'Sinh Bảng Trực quan Tự động (Visual Board)',
      description:
        'Đọc Parquet 1 lần và sinh trọn bộ Visual Board gồm tổng quan khuyết thiếu, tương quan và phân phối của toàn bộ cột.',
      mutatesData: false,
      executionMode: 'sync',
      requiredScope: 'tools:read',
      inputSchema: {
        type: 'object',
        properties: { ...VERSION_SELECTOR_PROPS },
      },
      outputSchema: SHARED_OUTPUT_ENVELOPE_SCHEMA,
    },

    // 6. Statistical Analysis (UC5 Core)
    {
      name: 'describe_stats',
      category: 'statistics',
      title: 'Thống kê Mô tả Chuyên sâu',
      description:
        'Tính trung bình, độ lệch chuẩn, sai số chuẩn, khoảng tin cậy 95% của trung bình, phân vị, IQR, độ lệch, độ nhọn và entropy phân loại.',
      mutatesData: false,
      executionMode: 'sync',
      requiredScope: 'tools:read',
      inputSchema: {
        type: 'object',
        properties: {
          ...VERSION_SELECTOR_PROPS,
          columns: {
            type: 'array',
            items: { type: 'string' },
            description: 'Danh sách cột cần tính (bỏ trống để tính toàn bộ cột).',
          },
        },
      },
      outputSchema: SHARED_OUTPUT_ENVELOPE_SCHEMA,
    },
    {
      name: 'compare_groups',
      category: 'statistics',
      title: 'Kiểm định So sánh Giữa các Nhóm',
      description:
        'So sánh một biến định lượng giữa các nhóm của biến phân loại bằng Welch t-test, One-way ANOVA, Mann-Whitney U hoặc Kruskal-Wallis H kèm p-value, cỡ tác động (effect size) và biểu đồ BoxPlot.',
      mutatesData: false,
      executionMode: 'sync',
      requiredScope: 'tools:read',
      inputSchema: {
        type: 'object',
        required: ['valueColumn', 'groupColumn'],
        properties: {
          ...VERSION_SELECTOR_PROPS,
          valueColumn: {
            type: 'string',
            description: 'Tên cột số cần so sánh (ví dụ: revenue_vnd, grdp_per_capita_million_vnd).',
          },
          groupColumn: {
            type: 'string',
            description: 'Tên cột phân nhóm (ví dụ: channel, region, plan_tier).',
          },
          test: {
            type: 'string',
            enum: ['auto', 'ttest', 'anova', 'mannwhitney', 'kruskal'],
            default: 'auto',
          },
          alpha: {
            type: 'number',
            minimum: 0.001,
            maximum: 0.25,
            default: 0.05,
          },
        },
      },
      outputSchema: SHARED_OUTPUT_ENVELOPE_SCHEMA,
    },
    {
      name: 'correlate',
      category: 'statistics',
      title: 'Phân tích Tương quan & Kiểm định Ý nghĩa',
      description:
        'Tính tương quan đôi (Pearson r kèm khoảng tin cậy 95% Fisher-z và Spearman ρ + Scatter hồi quy) hoặc quét ma trận tương quan toàn bảng có hiệu chỉnh đa kiểm định Benjamini-Hochberg FDR + Heatmap.',
      mutatesData: false,
      executionMode: 'sync',
      requiredScope: 'tools:read',
      inputSchema: {
        type: 'object',
        properties: {
          ...VERSION_SELECTOR_PROPS,
          xColumn: { type: 'string', description: 'Cột X khi phân tích sâu một cặp biến.' },
          yColumn: { type: 'string', description: 'Cột Y khi phân tích sâu một cặp biến.' },
          columns: {
            type: 'array',
            items: { type: 'string' },
            description: 'Danh sách cột số cần quét ma trận tương quan (bỏ trống để tự chọn tất cả cột số).',
          },
          method: {
            type: 'string',
            enum: ['auto', 'pearson', 'spearman'],
            default: 'auto',
          },
          alpha: {
            type: 'number',
            minimum: 0.001,
            maximum: 0.25,
            default: 0.05,
          },
        },
      },
      outputSchema: SHARED_OUTPUT_ENVELOPE_SCHEMA,
    },
    {
      name: 'detect_anomaly',
      category: 'statistics',
      title: 'Phát hiện Điểm Bất thường (Anomaly Detection)',
      description:
        'Phát hiện các bản ghi đột biến bất thường trên cột số bằng MAD Modified Z-Score, hàng rào IQR Tukey hoặc Rolling Z-Score theo thời gian.',
      mutatesData: false,
      executionMode: 'sync',
      requiredScope: 'tools:read',
      inputSchema: {
        type: 'object',
        required: ['valueColumn'],
        properties: {
          ...VERSION_SELECTOR_PROPS,
          valueColumn: { type: 'string' },
          timeColumn: {
            type: 'string',
            description: 'Cột thời gian tùy chọn để tính cửa sổ trượt Rolling Z-Score và vẽ TimeSeries.',
          },
          labelColumns: {
            type: 'array',
            items: { type: 'string' },
          },
          method: {
            type: 'string',
            enum: ['auto', 'mad_zscore', 'iqr', 'rolling_zscore'],
            default: 'auto',
          },
          sensitivity: {
            type: 'number',
            description: 'Ngưỡng độ nhạy tùy chọn (mặc định: 3.5 cho MAD, 3.0 cho Rolling Z, 1.5 cho IQR).',
          },
          maxAnomalies: {
            type: 'integer',
            minimum: 1,
            maximum: 100,
            default: 25,
          },
        },
      },
      outputSchema: SHARED_OUTPUT_ENVELOPE_SCHEMA,
    },

    // 7. Domain Pack
    {
      name: 'retail.overview',
      category: 'domain',
      title: 'Phân tích Kinh doanh Bán lẻ Toàn diện (KPIs, Pareto 80/20, RFM)',
      description:
        'Tính chỉ số KPI doanh thu/tăng trưởng kỳ, phân tích sản phẩm chủ lực Pareto 80/20, nhịp bán hàng theo thứ/giờ và phân khúc khách hàng RFM kèm danh sách khách hàng nguy cơ rời bỏ.',
      mutatesData: false,
      executionMode: 'sync',
      requiredScope: 'tools:read',
      inputSchema: {
        type: 'object',
        properties: {
          ...VERSION_SELECTOR_PROPS,
          section: {
            type: 'string',
            enum: ['all', 'kpis', 'pareto', 'rfm'],
            default: 'all',
          },
          mapping: {
            type: 'object',
            properties: {
              revenueColumn: { type: 'string' },
              timeColumn: { type: 'string' },
              productColumn: { type: 'string' },
              customerColumn: { type: 'string' },
              quantityColumn: { type: 'string' },
            },
          },
        },
      },
      outputSchema: SHARED_OUTPUT_ENVELOPE_SCHEMA,
    },
  ];

  private readonly aliasMap: Record<string, string> = {
    retail_overview: 'retail.overview',
    'retail.kpis': 'retail.overview',
    'retail.pareto': 'retail.overview',
    'retail.rfm': 'retail.overview',
  };

  resolveCanonicalName(rawName: string): {
    canonical: string;
    implicitSection?: 'kpis' | 'pareto' | 'rfm';
  } {
    const trimmed = rawName.trim();
    if (trimmed === 'retail.kpis' || trimmed === 'retail_kpis') {
      return { canonical: 'retail.overview', implicitSection: 'kpis' };
    }
    if (trimmed === 'retail.pareto' || trimmed === 'retail_pareto') {
      return { canonical: 'retail.overview', implicitSection: 'pareto' };
    }
    if (trimmed === 'retail.rfm' || trimmed === 'retail_rfm') {
      return { canonical: 'retail.overview', implicitSection: 'rfm' };
    }
    return { canonical: this.aliasMap[trimmed] ?? trimmed };
  }

  getTool(rawName: string): ToolDescriptor | undefined {
    const { canonical } = this.resolveCanonicalName(rawName);
    return this.tools.find((t) => t.name === canonical);
  }

  listAll(): ToolDescriptor[] {
    return this.tools;
  }

  exportTools(format: ToolExportFormat = 'raw'): unknown {
    if (format === 'openai') {
      return {
        format: 'openai',
        count: this.tools.length,
        tools: this.tools.map((t) => ({
          type: 'function',
          function: {
            name: t.name.replace(/\./g, '_'),
            description: t.description,
            parameters: t.inputSchema,
          },
        })),
      };
    }

    if (format === 'mcp') {
      return {
        format: 'mcp',
        count: this.tools.length,
        tools: this.tools.map((t) => ({
          name: t.name,
          description: t.description,
          inputSchema: t.inputSchema,
          annotations: {
            title: t.title,
            readOnlyHint: !t.mutatesData,
            destructiveHint: false,
          },
        })),
      };
    }

    return {
      version: '1.0',
      format: 'raw',
      count: this.tools.length,
      tools: this.tools,
    };
  }
}
