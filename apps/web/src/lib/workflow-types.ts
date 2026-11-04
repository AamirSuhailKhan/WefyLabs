export interface WorkflowNode {
  id: string;
  type: string;
  name?: string;
  title?: string;
  description?: string;
  action_key?: string;
  parameters?: Record<string, unknown>;
}

export interface WorkflowDefinition {
  id: string;
  name: string;
  description?: string | null;
  status: string;
  is_active: boolean;
  trigger_type: string;
  active_version_number: number;
}

export interface WorkflowGraph extends WorkflowDefinition {
  version_number: number;
  nodes: WorkflowNode[];
  edges: { source: string; target: string; condition?: string; label?: string }[];
}

export interface WorkflowDraft {
  name: string;
  category: string;
  trigger_type: string;
  nodes: WorkflowNode[];
  edges: WorkflowGraph['edges'];
}

export interface WorkflowRun {
  id: string;
  entity_id: string;
  workflow_definition_id: string;
  status: string;
  current_node_id?: string | null;
  is_test_run: boolean;
  started_at: string;
  error_message?: string | null;
  node_executions?: {
    id: string;
    node_id: string;
    node_name: string;
    status: string;
    output_snapshot: Record<string, unknown>;
    error_details?: string | null;
  }[];
}
