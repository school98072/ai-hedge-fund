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
  Position: {
    Left: 'left',
    Right: 'right',
    Top: 'top',
    Bottom: 'bottom',
  },
}));

vi.mock('@/contexts/flow-context', () => ({
  useFlowContext: () => ({ currentFlowId: '1' }),
}));

vi.mock('@/contexts/layout-context', () => ({
  useLayoutContext: () => ({
    expandBottomPanel: vi.fn(),
    setBottomPanelTab: vi.fn(),
  }),
}));

const mockResetAllNodes = vi.fn();
vi.mock('@/contexts/node-context', () => ({
  useNodeContext: () => ({
    getAllAgentModels: () => ({}),
    resetAllNodes: mockResetAllNodes,
  }),
}));

vi.mock('@/hooks/use-flow-connection', () => ({
  useFlowConnection: () => ({
    isConnecting: false,
    isConnected: false,
    isProcessing: false,
    canRun: true,
    runFlow: vi.fn(),
    runBacktest: vi.fn(),
    stopFlow: vi.fn(),
    recoverFlowState: vi.fn(),
  }),
}));

vi.mock('@/hooks/use-keyboard-shortcuts', () => ({
  useKeyboardShortcuts: vi.fn(),
}));

// Mock useNodeState to return a state we can track
const mockSetPositions = vi.fn();
vi.mock('@/hooks/use-node-state', () => ({
  useNodeState: (id: string, key: string, initial: any) => {
    if (key === 'positions') return [[{ ticker: 'AAPL', quantity: '10', tradePrice: '150' }], mockSetPositions];
    if (key === 'initialCash') return ['100000', vi.fn()];
    return [initial, vi.fn()];
  },
}));

describe('PortfolioStartNode Reset Functionality', () => {
  it('should have a Reset button', () => {
    render(<PortfolioStartNode id="test-node" data={{ name: 'Test' }} selected={false} isConnectable={true} />);
    const resetButton = screen.getAllByTestId('reset-button')[0];
    expect(resetButton).toBeDefined();
  });

  it('should clear positions when Reset button is clicked', () => {
    render(<PortfolioStartNode id="test-node" data={{ name: 'Test' }} selected={false} isConnectable={true} />);
    const resetButton = screen.getAllByTestId('reset-button')[0];
    fireEvent.click(resetButton);
    expect(mockSetPositions).toHaveBeenCalledWith([{ ticker: '', quantity: '', tradePrice: '' }]);
    expect(mockResetAllNodes).toHaveBeenCalled();
  });
});
