import { afterEach, describe, expect, it, vi } from 'vitest';
import { flowService } from '../src/services/flow-service';

describe('FlowService API error handling', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('throws backend detail when getFlows fails', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: false,
        status: 500,
        json: vi.fn().mockResolvedValue({ detail: 'Database unavailable' }),
      })
    );

    await expect(flowService.getFlows()).rejects.toThrow(
      'Failed to fetch flows (500): Database unavailable'
    );
  });

  it('falls back to status message when backend detail is missing', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: false,
        status: 404,
        json: vi.fn().mockResolvedValue({}),
      })
    );

    await expect(flowService.getFlow(1)).rejects.toThrow(
      'Failed to fetch flow (404): Request failed'
    );
  });
});
