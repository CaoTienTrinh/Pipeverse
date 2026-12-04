import type { HistogramPayload } from '@pipeverse/contracts';
import { ApiKeysService } from '../api-keys/api-keys.service';
import { ToolRegistryService } from './tool-registry.service';
import { ToolsService } from './tools.service';

describe('Unified Tool Layer & API Key Utilities', () => {
  it('exports 19 canonical tools across raw, openai, and mcp formats', () => {
    const registry = new ToolRegistryService();
    const all = registry.listAll();
    expect(all.length).toBe(19);

    const openaiExport = registry.exportTools('openai') as {
      format: string;
      count: number;
      tools: Array<{ type: string; function: { name: string } }>;
    };
    expect(openaiExport.format).toBe('openai');
    expect(openaiExport.count).toBe(19);
    // OpenAI function names must replace '.' with '_'
    const names = openaiExport.tools.map((t) => t.function.name);
    expect(names).toContain('retail_overview');
    expect(names.every((n) => /^[a-zA-Z0-9_-]+$/.test(n))).toBe(true);

    const mcpExport = registry.exportTools('mcp') as {
      format: string;
      tools: Array<{
        name: string;
        annotations: { readOnlyHint: boolean };
      }>;
    };
    expect(mcpExport.format).toBe('mcp');
    const compareGroups = mcpExport.tools.find(
      (t) => t.name === 'compare_groups',
    );
    expect(compareGroups?.annotations.readOnlyHint).toBe(true);
    const applyCleaning = mcpExport.tools.find(
      (t) => t.name === 'apply_cleaning',
    );
    expect(applyCleaning?.annotations.readOnlyHint).toBe(false);
  });

  it('resolves domain aliases like retail.pareto and retail_overview cleanly', () => {
    const registry = new ToolRegistryService();
    expect(registry.resolveCanonicalName('retail.pareto')).toEqual({
      canonical: 'retail.overview',
      implicitSection: 'pareto',
    });
    expect(registry.resolveCanonicalName('retail_overview')).toEqual({
      canonical: 'retail.overview',
    });
  });

  it('strips heavy data arrays in compact chart mode', () => {
    const mockChart: HistogramPayload = {
      type: 'histogram',
      version: 1,
      title: 'Phân phối Doanh thu',
      subtitle: 'n = 620',
      columns: [{ name: 'revenue_vnd', kind: 'numeric', unit: 'VND' }],
      data: {
        bins: [
          { x0: 0, x1: 50000, count: 200 },
          { x0: 50000, x1: 100000, count: 420 },
        ],
      },
      stats: {
        count: 620,
        missing: 0,
        min: 35000,
        max: 990000,
        mean: 68000,
        median: 58000,
        std: 41000,
        p05: 39000,
        p95: 120000,
        skew: 2.1,
      },
      meta: { rowsUsed: 620, sampled: false },
    };

    const compact = ToolsService.toCompactChart(mockChart);
    expect(compact).not.toBeNull();
    expect(compact?.type).toBe('histogram');
    expect(
      (compact as unknown as Record<string, unknown>).data,
    ).toBeUndefined();
    expect(compact?.meta.rowsUsed).toBe(620);
  });

  it('hashes raw API keys deterministically via SHA-256', () => {
    const h1 = ApiKeysService.hashRawKey('pv_live_1234567890abcdef1234567890');
    const h2 = ApiKeysService.hashRawKey('pv_live_1234567890abcdef1234567890');
    const h3 = ApiKeysService.hashRawKey('pv_live_different_key_value_0000');
    expect(h1).toHaveLength(64);
    expect(h1).toBe(h2);
    expect(h1).not.toBe(h3);
  });
});
