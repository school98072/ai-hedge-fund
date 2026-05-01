/** @vitest-environment jsdom */
import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { PortfolioStartNode } from '../src/nodes/components/portfolio-start-node';
import React from 'react';

// Mock dependencies
vi.mock('@xyflow/react', () => ({
  useReactFlow: () => ({
    getNodes: () => [],
    getEdges: () => [],
  }),
  Handle: (props: any) => <div data-testid="handle" {...props} />,
  Position: { Left: 'left', Right: 'right', Top: 'top', Bottom: 'bottom' },
}));

vi.mock('@/contexts/flow-context', () => ({
  useFlowContext: () => ({ currentFlowId: '1' }),
}));

vi.mock('@/contexts/layout-context', () => ({
  useLayoutContext: () => ({ expandBottomPanel: vi.fn(), setBottomPanelTab: vi.fn() }),
}));

vi.mock('@/contexts/node-context', () => ({
  useNodeContext: () => ({ getAllAgentModels: () => ({}) }),
}));

vi.mock('@/hooks/use-flow-connection', () => ({
  useFlowConnection: () => ({
    isConnecting: false, isConnected: false, isProcessing: false, canRun: true,
    runFlow: vi.fn(), runBacktest: vi.fn(), stopFlow: vi.fn(), recoverFlowState: vi.fn(),
  }),
}));

vi.mock('@/hooks/use-keyboard-shortcuts', () => ({
  useKeyboardShortcuts: vi.fn(),
}));

const mockSetInitialCash = vi.fn();
vi.mock('@/hooks/use-node-state', () => ({
  useNodeState: (id: string, key: string, initial: any) => {
    if (key === 'positions') return [[], vi.fn()];
    if (key === 'initialCash') return ['100000', mockSetInitialCash];
    return [initial, vi.fn()];
  },
}));

describe('PortfolioStartNode Cash Validation', () => {
  it('should not allow negative cash', () => {
    render(<PortfolioStartNode id="test-node" data={{ name: 'Test' }} selected={false} isConnectable={true} />);
    const cashInput = screen.getAllByTestId('cash-input')[0];
    fireEvent.change(cashInput, { target: { value: '-100' } });
    
    // Check if setInitialCash was called with a valid value or if it was blocked
    // The implementation should ideally prevent negative values or handle them.
    // Let's assume we want it to be 0 if negative is entered.
    expect(mockSetInitialCash).toHaveBeenCalledWith('0');
  });

  it('should not allow cash over 30 trillion', () => {
    render(<PortfolioStartNode id="test-node" data={{ name: 'Test' }} selected={false} isConnectable={true} />);
    const cashInput = screen.getAllByTestId('cash-input')[0];
    const overLimit = (30 * 10 ** 12 + 1).toString();
    fireEvent.change(cashInput, { target: { value: overLimit } });
    
    expect(mockSetInitialCash).toHaveBeenCalledWith((30 * 10 ** 12).toString());
  });
});
